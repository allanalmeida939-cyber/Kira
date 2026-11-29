"""Rotinas da Kira (2026-11-16): "entre 20h e 23h, se o PC estiver parado e sem música, toca X e manda Y".

Rotina = janela de horário (inicio/fim, pode virar a meia-noite) + condições + sequência de passos.
Confere de tempos em tempos; quando TODAS as condições batem dentro da janela, executa os passos em ordem,
UMA vez por janela. Fica em data/rotinas.json (fora do git).

Condições (texto separado por vírgula, "nao_"/"sem_" invertem):
  pc_parado[:min]  - ninguém mexe no teclado/mouse há N minutos (padrão 10)
  musica           - tem música tocando (player da Kira)
  chamada          - microfone em uso por outro programa (Discord, Teams, Zoom, WhatsApp...)
  celular          - a Kira está sendo usada pelo celular
Passos: casa (acao, alvo, valor) | celular (texto) | whatsapp (alvo, texto) | falar (texto) |
        musica (texto = o que tocar) | programa (alvo = programa/caminho) | esperar (valor = segundos).
Quem verifica e executa de verdade é o kira_app (probes/runner), para os testes não dependerem do PC.
"""

from __future__ import annotations

import asyncio
import json
import logging
import re
import threading
import time
import unicodedata
import uuid
from collections.abc import Awaitable, Callable
from datetime import datetime, timedelta
from pathlib import Path
from typing import Any

from fastapi import APIRouter, Body, HTTPException, Request

logger = logging.getLogger("kira.app.routines")

PATH = Path(__file__).resolve().parents[1] / "data" / "rotinas.json"
CONDITIONS = {"pc_parado", "musica", "chamada", "celular"}
STEPS = {"casa", "celular", "whatsapp", "falar", "musica", "programa", "esperar"}
MAX_ITEMS = 40
MAX_STEPS = 10

StepRunner = Callable[[dict[str, Any]], Awaitable[str]]
Probe = Callable[[dict[str, Any]], Any]  # recebe a condição; devolve bool (ou awaitable de bool)


def _fold(text: object) -> str:
    raw = unicodedata.normalize("NFKD", str(text or "").lower())
    return " ".join("".join(c for c in raw if not unicodedata.combining(c)).split())


def parse_hhmm(text: str) -> str:
    m = re.fullmatch(r"\s*(\d{1,2})\s*(?:[:h]\s*(\d{2})?)?\s*", str(text or ""))
    if not m:
        raise ValueError("Diga os horários da rotina (ex.: 20:00 e 23:00).")
    hh, mm = int(m.group(1)), int(m.group(2) or 0)
    if not (0 <= hh < 24 and 0 <= mm < 60):
        raise ValueError("Hora inválida.")
    return f"{hh:02d}:{mm:02d}"


_ALIASES = {
    "pc_parado": "pc_parado", "parado": "pc_parado", "pc_ocioso": "pc_parado", "ocioso": "pc_parado", "ausente": "pc_parado",
    "musica": "musica", "musica_tocando": "musica", "tocando": "musica",
    "chamada": "chamada", "em_chamada": "chamada", "ligacao": "chamada", "call": "chamada", "reuniao": "chamada",
    "celular": "celular", "no_celular": "celular", "usando_celular": "celular",
}


def parse_conditions(raw: Any) -> list[dict[str, Any]]:
    """'pc_parado:15, sem_musica, nao_chamada' -> [{tipo, negar, minutos}]."""
    if isinstance(raw, list):
        parts = raw
    else:
        parts = [p for p in re.split(r"[,;\n]| e ", str(raw or "")) if p.strip()]
    out: list[dict[str, Any]] = []
    for part in parts:
        if isinstance(part, dict):
            tipo = _ALIASES.get(_fold(part.get("tipo")).replace(" ", "_"), "")
            if not tipo:
                raise ValueError(f"Condição desconhecida: {part.get('tipo')}")
            out.append({"tipo": tipo, "negar": bool(part.get("negar")), "minutos": int(part.get("minutos") or 10)})
            continue
        token = _fold(part).replace(" ", "_").replace("-", "_")
        minutes = 10
        m = re.search(r"[:=](\d+)$|_(\d+)_?min\w*$", token)
        if m:
            minutes = int(m.group(1) or m.group(2))
            token = token[: m.start()]
        neg = False
        for prefix in ("nao_", "sem_", "not_", "!"):
            if token.startswith(prefix):
                neg, token = True, token[len(prefix):]
                break
        if token.startswith("estiver_"):
            token = token[len("estiver_"):]
        tipo = _ALIASES.get(token, "")
        if not tipo:
            raise ValueError(f"Condição desconhecida: {part}. Use pc_parado, musica, chamada ou celular.")
        out.append({"tipo": tipo, "negar": neg, "minutos": max(1, min(minutes, 600))})
    return out


def parse_steps(raw: Any) -> list[dict[str, Any]]:
    data = raw
    if isinstance(raw, str):
        try:
            data = json.loads(raw) if raw.strip() else []
        except ValueError as exc:
            raise ValueError("Passos precisam ser uma lista JSON.") from exc
    if isinstance(data, dict):
        data = [data]
    if not isinstance(data, list) or not data:
        raise ValueError("Diga o que a rotina deve fazer.")
    if len(data) > MAX_STEPS:
        raise ValueError(f"No máximo {MAX_STEPS} passos por rotina.")
    steps = []
    for s in data:
        if not isinstance(s, dict):
            raise ValueError("Cada passo precisa ter tipo.")
        tipo = _fold(s.get("tipo"))
        step = {"tipo": tipo, "alvo": str(s.get("alvo") or "")[:120], "texto": str(s.get("texto") or "")[:600],
                "acao": str(s.get("acao") or "")[:40], "valor": str(s.get("valor") or "")[:200]}
        if tipo not in STEPS:
            raise ValueError(f"Passo inválido: {s.get('tipo')}. Use casa, celular, whatsapp, falar, musica, programa ou esperar.")
        if tipo == "casa" and not step["acao"]:
            raise ValueError("Passo casa precisa da ação (ex.: ligar).")
        if tipo == "whatsapp" and not (step["alvo"] and step["texto"]):
            raise ValueError("Passo whatsapp precisa de contato e texto.")
        if tipo in {"celular", "falar"} and not step["texto"]:
            raise ValueError(f"Passo {tipo} precisa de texto.")
        if tipo == "programa" and not step["alvo"]:
            raise ValueError("Passo programa precisa do programa.")
        if tipo == "esperar":
            try:
                secs = float(step["valor"] or 0)
            except ValueError:
                secs = 0
            if not 1 <= secs <= 600:
                raise ValueError("Esperar precisa ficar entre 1 e 600 segundos.")
        steps.append(step)
    return steps


def window_key(inicio: str, fim: str, now: datetime) -> str | None:
    """Data de início da janela em que 'now' está, ou None se fora (janela pode virar a meia-noite)."""
    start = datetime.strptime(inicio, "%H:%M").time()
    end = datetime.strptime(fim, "%H:%M").time()
    t = now.time().replace(second=0, microsecond=0)
    if start < end:
        return now.date().isoformat() if start <= t < end else None
    if start == end:  # dia todo
        return now.date().isoformat()
    if t >= start:
        return now.date().isoformat()
    if t < end:
        return (now.date() - timedelta(days=1)).isoformat()
    return None


def describe_condition(c: dict[str, Any]) -> str:
    base = {"pc_parado": f"PC parado há {c.get('minutos', 10)} min", "musica": "música tocando",
            "chamada": "em chamada", "celular": "usando pelo celular"}[c["tipo"]]
    return ("não " + base) if c.get("negar") else base


def describe_step(s: dict[str, Any]) -> str:
    t = s["tipo"]
    if t == "casa":
        return f"{s['acao']} {s['alvo'] or 'a TV'}".strip()
    if t == "whatsapp":
        return f"mandar para {s['alvo']}: {s['texto'][:50]}"
    if t == "celular":
        return f"notificar no celular: {s['texto'][:50]}"
    if t == "musica":
        return f"tocar {s['texto'] or s['alvo'] or 'música'}"
    if t == "programa":
        return f"abrir {s['alvo']}"
    if t == "esperar":
        return f"esperar {s['valor']} s"
    return f"falar: {s['texto'][:50]}"


class Routines:
    def __init__(self, run_step: StepRunner, probe: Probe, *, path: Path = PATH,
                 clock: Callable[[], datetime] = datetime.now, sleep: Callable[[float], Awaitable[None]] = asyncio.sleep) -> None:
        self._run, self._probe, self._path, self._clock, self._sleep = run_step, probe, path, clock, sleep
        self._lock = threading.Lock()
        self._running: set[str] = set()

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

    def create(self, nome: str, inicio: str, fim: str, condicoes: Any = "", passos: Any = None) -> dict[str, Any]:
        item = {"id": uuid.uuid4().hex[:8], "nome": str(nome or "").strip()[:60] or "rotina",
                "inicio": parse_hhmm(inicio), "fim": parse_hhmm(fim), "condicoes": parse_conditions(condicoes),
                "passos": parse_steps(passos), "ativa": True, "ultima_janela": "", "ultima_execucao": "",
                "criado": self._clock().isoformat(timespec="seconds")}
        with self._lock:
            items = self._load()
            if len(items) >= MAX_ITEMS:
                raise ValueError("Limite de rotinas atingido.")
            items.append(item)
            self._save(items)
        logger.info("ROUTINE_CREATED id=%s nome=%s janela=%s-%s passos=%d", item["id"], item["nome"], item["inicio"], item["fim"], len(item["passos"]))
        return item

    def list(self) -> list[dict[str, Any]]:
        with self._lock:
            return self._load()

    def _match(self, items: list[dict[str, Any]], wanted: str) -> list[dict[str, Any]]:
        key = _fold(wanted)
        if key in {"todas", "tudo"}:
            return items
        return [i for i in items if i["id"] == wanted or (key and (key in _fold(i["nome"]) or _fold(i["nome"]) in key))]

    def delete(self, wanted: str) -> list[dict[str, Any]]:
        with self._lock:
            items = self._load()
            gone = self._match(items, wanted)
            self._save([i for i in items if i not in gone])
        for i in gone:
            logger.info("ROUTINE_DELETED id=%s", i["id"])
        return gone

    def set_active(self, wanted: str, active: bool) -> list[dict[str, Any]]:
        with self._lock:
            items = self._load()
            hit = self._match(items, wanted)
            for i in hit:
                i["ativa"] = bool(active)
            self._save(items)
        return hit

    async def _conditions_ok(self, item: dict[str, Any]) -> bool:
        for cond in item.get("condicoes") or []:
            try:
                value = self._probe(cond)
                if hasattr(value, "__await__"):
                    value = await value
            except Exception as exc:  # noqa: BLE001 - sem saber, não arrisca executar
                logger.info("ROUTINE_PROBE_FAILED tipo=%s reason=%s", cond.get("tipo"), type(exc).__name__)
                return False
            if bool(value) == bool(cond.get("negar")):
                return False
        return True

    async def run_steps(self, item: dict[str, Any]) -> list[str]:
        results = []
        for step in item.get("passos") or []:
            if step["tipo"] == "esperar":
                await self._sleep(float(step["valor"]))
                results.append("esperou")
                continue
            try:
                results.append(str(await asyncio.wait_for(self._run(step), 120))[:160])
            except Exception as exc:  # noqa: BLE001 - um passo com problema não trava os outros
                logger.warning("ROUTINE_STEP_FAILED id=%s tipo=%s reason=%s", item["id"], step["tipo"], type(exc).__name__)
                results.append(f"falhou: {type(exc).__name__}")
        return results

    async def tick(self) -> int:
        now = self._clock()
        with self._lock:
            items = self._load()
        fired = 0
        for item in items:
            if not item.get("ativa") or item["id"] in self._running:
                continue
            key = window_key(item["inicio"], item["fim"], now)
            if key is None or item.get("ultima_janela") == key:
                continue
            if not await self._conditions_ok(item):
                continue
            with self._lock:  # marca antes de executar: uma vez por janela, mesmo se algo travar
                current = self._load()
                live = next((i for i in current if i["id"] == item["id"]), None)
                if live is None or not live.get("ativa") or live.get("ultima_janela") == key:
                    continue
                live["ultima_janela"], live["ultima_execucao"] = key, now.isoformat(timespec="seconds")
                self._save(current)
            logger.info("ROUTINE_FIRED id=%s nome=%s janela=%s", item["id"], item["nome"], key)
            self._running.add(item["id"])
            try:
                results = await self.run_steps(item)
                logger.info("ROUTINE_DONE id=%s results=%s", item["id"], str(results)[:200])
            finally:
                self._running.discard(item["id"])
            fired += 1
        return fired

    async def run_forever(self, every: float = 30.0) -> None:
        while True:
            try:
                await self.tick()
            except Exception as exc:  # noqa: BLE001
                logger.warning("ROUTINE_TICK_FAILED reason=%s", type(exc).__name__)
            await asyncio.sleep(every)


def public(item: dict[str, Any]) -> dict[str, Any]:
    return {"id": item["id"], "nome": item["nome"], "ativa": item["ativa"], "janela": f"{item['inicio']} às {item['fim']}",
            "condicoes": [describe_condition(c) for c in item.get("condicoes") or []] or ["sem condição"],
            "passos": [describe_step(s) for s in item.get("passos") or []], "ultima_execucao": item.get("ultima_execucao") or ""}


def create_routines_router(service: Routines, is_internal: Callable[[Request], bool]) -> APIRouter:
    router = APIRouter()

    @router.post("/api/rotinas")
    async def handle(request: Request, payload: Any = Body(default=None)) -> dict[str, Any]:
        if not is_internal(request):
            raise HTTPException(status_code=403, detail="so a Kira")
        body = payload if isinstance(payload, dict) else {}
        verb = _fold(body.get("acao") or "criar")
        qual = str(body.get("qual") or body.get("nome") or "")
        if verb.startswith("list"):
            return {"ok": True, "rotinas": [public(i) for i in service.list()]}
        if verb.startswith(("apag", "exclu", "remov", "delet")):
            gone = service.delete(qual)
            return {"ok": bool(gone), "apagadas": [i["nome"] for i in gone]}
        if verb.startswith(("lig", "ativ", "deslig", "desativ", "paus")):
            on = verb.startswith(("lig", "ativ"))
            hit = service.set_active(qual, on)
            return {"ok": bool(hit), ("ligadas" if on else "desligadas"): [i["nome"] for i in hit]}
        if verb.startswith(("test", "execut", "rodar")):
            hit = service._match(service.list(), qual)
            if not hit:
                return {"ok": False, "erro": "Rotina não encontrada."}
            return {"ok": True, "nome": hit[0]["nome"], "resultados": await service.run_steps(hit[0])}
        try:
            item = service.create(str(body.get("nome") or ""), str(body.get("inicio") or ""), str(body.get("fim") or ""),
                                  body.get("condicoes") or "", body.get("passos"))
        except ValueError as exc:
            return {"ok": False, "erro": str(exc)}
        return {"ok": True, **public(item)}

    return router


__all__ = ["Routines", "create_routines_router", "parse_conditions", "parse_steps", "window_key"]
