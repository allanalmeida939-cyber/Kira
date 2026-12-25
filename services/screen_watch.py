"""Vigia de tela (2026-11-10): "Kira, fica de olho no monitor 2 e me avisa quando o download terminar".

A cada 20 s tira um print SÓ do monitor pedido (pequeno, sem mexer em nada); se a imagem mudou, pergunta ao Gemini
(visão) se o que o usuário espera já aconteceu. Quando acontece: avisa por voz no PC, notificação no celular e, se pedido,
manda mensagem no WhatsApp para alguém. Desiste depois de 6 h. Nada é salvo em disco além da lista de vigias.
"""

from __future__ import annotations
from services.kira_user import kira_user_name  # instalador: nome escolhido pelo usuário

import asyncio
import hashlib
import io
import json
import logging
import time
import uuid
from collections.abc import Awaitable, Callable
from typing import Any

from fastapi import APIRouter, Body, HTTPException, Request

logger = logging.getLogger("kira.app.screen_watch")

EVERY_S = 20.0
GIVE_UP_S = 6 * 3600
MAX_WATCHES = 4

Judge = Callable[[bytes, str], Awaitable[dict[str, Any]]]  # (jpeg, objetivo) -> {"pronto": bool, "resumo": str}
Done = Callable[[dict[str, Any], str], Awaitable[None]]  # (vigia, resumo)


def grab_monitor(index: int, max_side: int = 1280, quality: int = 70) -> bytes:
    """JPEG pequeno do monitor N (1 = principal, como no Windows). Monitor que não existe -> ValueError."""
    import mss
    from PIL import Image

    with mss.mss() as shot:
        monitors = shot.monitors  # [0] = todos juntos
        if not 1 <= index < len(monitors):
            raise ValueError(f"Não existe o monitor {index} (tem {len(monitors) - 1}).")
        raw = shot.grab(monitors[index])
    image = Image.frombytes("RGB", raw.size, raw.rgb)
    image.thumbnail((max_side, max_side))
    out = io.BytesIO()
    image.save(out, "JPEG", quality=max(30, min(int(quality), 90)))
    return out.getvalue()


def monitor_count() -> int:
    import mss
    with mss.mss() as shot:
        return len(shot.monitors) - 1


class ScreenWatch:
    def __init__(self, judge: Judge, done: Done, *, grab: Callable[[int], bytes] = grab_monitor,
                 clock: Callable[[], float] = time.time) -> None:
        self._judge, self._done, self._grab, self._clock = judge, done, grab, clock
        self.items: list[dict[str, Any]] = []

    def add(self, objetivo: str, *, monitor: int = 2, celular: bool = True, whatsapp_para: str = "", mensagem: str = "") -> dict[str, Any]:
        objetivo = " ".join(str(objetivo or "").split())[:300]
        if not objetivo:
            raise ValueError("Diga o que eu tenho que esperar acontecer na tela.")
        if len(self.items) >= MAX_WATCHES:
            raise ValueError("Já estou vigiando coisas demais; cancele uma antes.")
        self._grab(int(monitor))  # monitor inválido falha agora, não daqui a 20 s
        item = {"id": uuid.uuid4().hex[:8], "objetivo": objetivo, "monitor": int(monitor), "celular": bool(celular),
                "whatsapp_para": str(whatsapp_para)[:60], "mensagem": str(mensagem)[:400], "desde": self._clock(),
                "hash": "", "checagens": 0}
        self.items.append(item)
        logger.info("SCREEN_WATCH_ADD id=%s monitor=%d", item["id"], item["monitor"])
        return item

    def cancel(self, wanted: str = "") -> list[dict[str, Any]]:
        key = str(wanted or "").lower().strip()
        gone = [i for i in self.items if not key or key in {"todas", "tudo"} or i["id"] == key or key in i["objetivo"].lower()]
        self.items = [i for i in self.items if i not in gone]
        return gone

    async def tick(self) -> None:
        now = self._clock()
        for item in list(self.items):
            if now - item["desde"] > GIVE_UP_S:
                self.items.remove(item)
                await self._done({**item, "desistiu": True}, "passaram 6 horas e não vi acontecer; parei de vigiar.")
                continue
            try:
                jpeg = await asyncio.to_thread(self._grab, item["monitor"])
            except Exception as exc:  # noqa: BLE001 - monitor desligado: tenta na próxima
                logger.info("SCREEN_WATCH_GRAB_FAILED id=%s reason=%s", item["id"], type(exc).__name__)
                continue
            digest = hashlib.md5(jpeg).hexdigest()
            if digest == item["hash"]:
                continue  # tela igual: não gasta pergunta ao Gemini
            item["hash"] = digest
            item["checagens"] += 1
            try:
                # A 1ª leitura guarda um referencial sem mudar o pedido. Se o objetivo é carregar, verifique também
                # que a página chegou ao conteúdo e parou de mostrar carregamento (não basta a janela existir).
                goal = item["objetivo"] + (f" | Como saber que terminou nesta tela: {item['sinal']}" if item.get("sinal") else "")
                verdict = await asyncio.wait_for(self._judge(jpeg, goal), 40)
            except Exception as exc:  # noqa: BLE001
                logger.info("SCREEN_WATCH_JUDGE_FAILED id=%s reason=%s", item["id"], type(exc).__name__)
                continue
            if verdict.get("sinal") and not item.get("sinal"):
                item["sinal"] = str(verdict["sinal"])[:240]
                logger.info("SCREEN_WATCH_STUDIED id=%s sinal=%s", item["id"], item["sinal"][:120])
            if verdict.get("pronto"):
                if item in self.items:
                    self.items.remove(item)
                logger.info("SCREEN_WATCH_DONE id=%s checagens=%d", item["id"], item["checagens"])
                await self._done(item, str(verdict.get("resumo") or ""))

    async def run_forever(self) -> None:
        while True:
            if self.items:
                try:
                    await self.tick()
                except Exception as exc:  # noqa: BLE001
                    logger.warning("SCREEN_WATCH_TICK_FAILED reason=%s", type(exc).__name__)
            await asyncio.sleep(EVERY_S)


JUDGE_PROMPT = (
    f"Você vigia a tela de um computador para o {kira_user_name()}. Ele quer ser avisado quando ISTO acontecer: \"{{goal}}\".\n"
    "Olhe a imagem e responda SÓ um JSON: {{\"pronto\": true|false, \"resumo\": \"uma frase curta em português do que se vê\"}}.\n"
    "pronto=true só se dá para VER que já aconteceu (ex.: 100%, 'concluído', botão 'abrir', barra sumiu e o arquivo apareceu. "
    "Para pedido de site/página carregada: confirme que o conteúdo pretendido está visível e o indicador de carregamento "
    "sumiu ou a página está estável; spinner, página em branco, erro ou carregamento parcial continuam false). Em dúvida, false.\n"
    "Também inclua \"sinal\": como se reconhece NESTA tela que terminou (qual programa/janela é, onde fica o progresso, "
    "o que vai aparecer ou sumir no fim; ex.: 'barra verde do Chrome chega ao fim e aparece o botão Abrir')."
)


def parse_verdict(text: str) -> dict[str, Any]:
    raw = str(text or "").strip().strip("`")
    if raw.lower().startswith("json"):
        raw = raw[4:]
    try:
        data = json.loads(raw[raw.find("{"): raw.rfind("}") + 1])
        return {"pronto": bool(data.get("pronto")), "resumo": str(data.get("resumo") or "")[:200], "sinal": str(data.get("sinal") or "")[:240]}
    except (ValueError, AttributeError):
        return {"pronto": False, "resumo": ""}


def create_screen_watch_router(watch: ScreenWatch, is_internal: Callable[[Request], bool]) -> APIRouter:
    router = APIRouter()

    @router.post("/api/vigiar-tela")
    async def handle(request: Request, payload: Any = Body(default=None)) -> dict[str, Any]:
        if not is_internal(request):
            raise HTTPException(status_code=403, detail="so a Kira")
        body = payload if isinstance(payload, dict) else {}
        verb = str(body.get("acao") or "vigiar").lower()
        if verb.startswith("list"):
            return {"ok": True, "vigiando": [{"objetivo": i["objetivo"], "monitor": i["monitor"],
                                              "minutos": int((time.time() - i["desde"]) // 60)} for i in watch.items]}
        if verb.startswith("par") or verb.startswith("cancel"):
            gone = watch.cancel(str(body.get("qual") or ""))
            return {"ok": bool(gone), "parou": [i["objetivo"] for i in gone]}
        try:
            item = await asyncio.to_thread(watch.add, str(body.get("esperar") or ""), monitor=int(body.get("monitor") or 2),
                                           celular=bool(body.get("celular", True)), whatsapp_para=str(body.get("whatsapp_para") or ""),
                                           mensagem=str(body.get("mensagem") or ""))
        except ValueError as exc:
            return {"ok": False, "erro": str(exc)}
        return {"ok": True, "id": item["id"], "monitor": item["monitor"]}

    return router


__all__ = ["JUDGE_PROMPT", "ScreenWatch", "create_screen_watch_router", "grab_monitor", "monitor_count", "parse_verdict"]
