"""Ações programadas da Kira (2026-11-10): coisas que ela FAZ sozinha numa hora marcada.

Lembrete só fala; isto executa. Tipos:
  - casa:     comando de aparelho ("daqui a 40 min desliga a TV da sala") — avisa por voz 1 min antes;
  - celular:  notificação no celular do usuário;
  - whatsapp: mensagem para um contato ("todo dia às 8h manda bom dia pra Carla");
  - falar:    a Kira fala e avisa (remédio, compromisso) — vira um lembrete na hora.
Repetição: nao | diario | semanal | intervalo (minutos). Fica em data/acoes_programadas.json (fora do git).
Quem executa é o kira_app (callbacks), para isto não depender de TV, ponte ou celular nos testes.
"""

from __future__ import annotations

import asyncio
import json
import logging
import threading
import time
import uuid
from collections.abc import Awaitable, Callable
from datetime import datetime, timedelta
from pathlib import Path
from typing import Any

from fastapi import APIRouter, Body, HTTPException, Request

logger = logging.getLogger("kira.app.scheduled")

PATH = Path(__file__).resolve().parents[1] / "data" / "acoes_programadas.json"
KINDS = {"casa", "celular", "whatsapp", "falar"}
REPEATS = {"nao", "diario", "semanal", "intervalo"}
WARN_BEFORE_S = 60.0
MAX_ITEMS = 60
LATE_LIMIT_S = 30 * 60  # PC desligado na hora: até meia hora depois ainda faz; mais que isso pula para a próxima

Runner = Callable[[dict[str, Any]], Awaitable[str]]


def _fold(text: object) -> str:
    import unicodedata
    raw = unicodedata.normalize("NFKD", str(text or "").lower())
    return " ".join("".join(c for c in raw if not unicodedata.combining(c)).split())


def next_time(*, em_minutos: float = 0.0, horario: str = "", now: float | None = None) -> float:
    """'daqui a X min' ou 'às HH:MM' (hoje; se já passou, amanhã)."""
    base = now or time.time()
    if em_minutos and em_minutos > 0:
        return base + float(em_minutos) * 60.0
    import re
    match = re.fullmatch(r"\s*(\d{1,2})\s*(?:[:h]\s*(\d{2})?)?\s*", str(horario or ""))
    if not match:
        raise ValueError("Diga quando: daqui a quantos minutos ou a hora (ex.: 23:00).")
    hh, mm = int(match.group(1)), int(match.group(2) or 0)
    if not (0 <= hh < 24 and 0 <= mm < 60):
        raise ValueError("Hora inválida.")
    moment = datetime.fromtimestamp(base).replace(hour=hh, minute=mm, second=0, microsecond=0)
    if moment.timestamp() <= base + 5:
        moment += timedelta(days=1)
    return moment.timestamp()


class ScheduledActions:
    def __init__(self, run: Runner, *, path: Path = PATH, clock: Callable[[], float] = time.time,
                 warn: Callable[[dict[str, Any]], Awaitable[None]] | None = None) -> None:
        self._run, self._warn, self._path, self._clock = run, warn, path, clock
        self._lock = threading.Lock()

    # ---------- arquivo ----------
    def _load(self) -> list[dict[str, Any]]:
        try:
            data = json.loads(self._path.read_text(encoding="utf-8"))
            return data if isinstance(data, list) else []
        except (OSError, ValueError):
            return []

    def _save(self, items: list[dict[str, Any]]) -> None:
        self._path.parent.mkdir(parents=True, exist_ok=True)
        tmp = self._path.with_suffix(".tmp")
        tmp.write_text(json.dumps(items, ensure_ascii=False, indent=1), encoding="utf-8")
        tmp.replace(self._path)

    # ---------- uso ----------
    def create(self, tipo: str, *, em_minutos: float = 0.0, horario: str = "", repetir: str = "nao",
               intervalo_min: int = 0, alvo: str = "", texto: str = "", acao: str = "", valor: str = "",
               descricao: str = "") -> dict[str, Any]:
        tipo, repetir = _fold(tipo), _fold(repetir) or "nao"
        if tipo not in KINDS:
            raise ValueError("Tipo inválido: casa, celular, whatsapp ou falar.")
        if repetir not in REPEATS:
            raise ValueError("Repetição inválida: nao, diario, semanal ou intervalo.")
        if repetir == "intervalo" and not 5 <= int(intervalo_min or 0) <= 7 * 24 * 60:
            raise ValueError("O intervalo precisa ficar entre 5 minutos e 7 dias.")
        if tipo == "casa" and not acao:
            raise ValueError("Diga o que fazer no aparelho (ex.: desligar).")
        if tipo == "whatsapp" and not (alvo and texto):
            raise ValueError("Diga para quem e o que mandar.")
        if tipo in {"celular", "falar"} and not texto:
            raise ValueError("Diga o texto do aviso.")
        when = next_time(em_minutos=em_minutos, horario=horario, now=self._clock())
        item = {"id": uuid.uuid4().hex[:10], "tipo": tipo, "quando": when, "repetir": repetir,
                "intervalo_min": int(intervalo_min or 0), "alvo": str(alvo)[:60], "texto": str(texto)[:600],
                "acao": str(acao)[:40], "valor": str(valor)[:200], "avisado": False,
                "descricao": str(descricao or self.describe_plain(tipo, alvo, texto, acao))[:160], "criado": self._clock()}
        with self._lock:
            items = self._load()
            if len(items) >= MAX_ITEMS:
                raise ValueError("Limite de ações programadas atingido.")
            items.append(item)
            self._save(items)
        logger.info("SCHEDULED_CREATED id=%s tipo=%s repetir=%s em_s=%d", item["id"], tipo, repetir, int(when - self._clock()))
        return item

    @staticmethod
    def describe_plain(tipo: str, alvo: str, texto: str, acao: str) -> str:
        if tipo == "casa":
            return f"{acao} {alvo or 'a TV'}".strip()
        if tipo == "whatsapp":
            return f"mandar para {alvo}: {texto[:60]}"
        if tipo == "celular":
            return f"notificação: {texto[:60]}"
        return f"avisar: {texto[:60]}"

    def list(self) -> list[dict[str, Any]]:
        with self._lock:
            return sorted(self._load(), key=lambda i: i.get("quando") or 0)

    def cancel(self, wanted: str) -> list[dict[str, Any]]:
        """Cancela pelo id ou por palavras da descrição ('a da TV', 'remédio'); 'todas' cancela tudo."""
        key = _fold(wanted)
        with self._lock:
            items = self._load()
            gone = [i for i in items if key in {"todas", "tudo"} or i["id"] == wanted or (key and key in _fold(i.get("descricao") + " " + i.get("alvo") + " " + i.get("texto")))]
            self._save([i for i in items if i not in gone])
        for item in gone:
            logger.info("SCHEDULED_CANCELLED id=%s", item["id"])
        return gone

    def _reschedule(self, item: dict[str, Any], now: float) -> dict[str, Any] | None:
        step = {"diario": 86400.0, "semanal": 7 * 86400.0}.get(item["repetir"]) or (
            item["intervalo_min"] * 60.0 if item["repetir"] == "intervalo" else 0.0)
        if not step:
            return None
        nxt = float(item["quando"])
        while nxt <= now:
            nxt += step
        return {**item, "quando": nxt, "avisado": False}

    async def tick(self) -> int:
        now = self._clock()
        with self._lock:
            items = self._load()
        due, warn, keep = [], [], []
        for item in items:
            when = float(item.get("quando") or 0)
            if when <= now:
                due.append(item)
            else:
                if item["tipo"] == "casa" and not item.get("avisado") and when - now <= WARN_BEFORE_S:
                    item["avisado"] = True
                    warn.append(item)
                keep.append(item)
        for item in due:
            again = self._reschedule(item, now)
            if again is not None:
                keep.append(again)
        if due or warn:
            with self._lock:
                current = {i["id"] for i in self._load()}  # cancelada enquanto isto rodava não volta
                self._save([i for i in keep if i["id"] in current])
        for item in warn:
            if self._warn is not None:
                try:
                    await self._warn(item)
                except Exception:  # noqa: BLE001
                    pass
        done = 0
        for item in due:
            if now - float(item["quando"]) > LATE_LIMIT_S:
                logger.info("SCHEDULED_SKIPPED_LATE id=%s", item["id"])
                continue
            try:
                result = await asyncio.wait_for(self._run(item), 120)
                logger.info("SCHEDULED_DONE id=%s tipo=%s result=%s", item["id"], item["tipo"], str(result)[:120])
                done += 1
            except Exception as exc:  # noqa: BLE001 - uma ação com problema não trava as outras
                logger.warning("SCHEDULED_FAILED id=%s reason=%s", item["id"], type(exc).__name__)
        return done

    async def run_forever(self, every: float = 10.0) -> None:
        while True:
            try:
                await self.tick()
            except Exception as exc:  # noqa: BLE001
                logger.warning("SCHEDULED_TICK_FAILED reason=%s", type(exc).__name__)
            await asyncio.sleep(every)


def human_when(ts: float) -> str:
    moment = datetime.fromtimestamp(ts)
    day = "hoje" if moment.date() == datetime.now().date() else "amanhã" if moment.date() == (datetime.now() + timedelta(days=1)).date() else moment.strftime("%d/%m")
    return f"{day} às {moment.strftime('%H:%M')}"


def create_scheduled_router(service: ScheduledActions, is_internal: Callable[[Request], bool]) -> APIRouter:
    router = APIRouter()

    @router.post("/api/acoes-programadas")
    async def handle(request: Request, payload: Any = Body(default=None)) -> dict[str, Any]:
        if not is_internal(request):
            raise HTTPException(status_code=403, detail="so a Kira")
        body = payload if isinstance(payload, dict) else {}
        verb = _fold(body.get("acao_lista") or "criar")
        if verb.startswith("list"):
            items = service.list()
            return {"ok": True, "itens": [{**i, "quando_texto": human_when(i["quando"])} for i in items]}
        if verb.startswith("cancel") or verb.startswith("apag"):
            gone = service.cancel(str(body.get("qual") or ""))
            return {"ok": bool(gone), "canceladas": [i["descricao"] for i in gone]}
        try:
            item = service.create(
                str(body.get("tipo") or ""), em_minutos=float(body.get("em_minutos") or 0), horario=str(body.get("horario") or ""),
                repetir=str(body.get("repetir") or "nao"), intervalo_min=int(body.get("intervalo_min") or 0),
                alvo=str(body.get("alvo") or ""), texto=str(body.get("texto") or ""), acao=str(body.get("acao") or ""),
                valor=str(body.get("valor") or ""))
        except ValueError as exc:
            return {"ok": False, "erro": str(exc)}
        return {"ok": True, "id": item["id"], "quando_texto": human_when(item["quando"]), "repetir": item["repetir"],
                "descricao": item["descricao"]}

    return router


__all__ = ["ScheduledActions", "create_scheduled_router", "human_when", "next_time"]
