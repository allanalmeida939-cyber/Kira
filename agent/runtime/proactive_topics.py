"""Kira puxa assunto sozinha (2026-12-18), sem ser chata.

A antiga fala de ausência ("Tem alguém aí?", core/social_proactivity_engine.py) só olhava o silêncio. Aqui ela olha o
que está acontecendo — lembrete chegando, trabalho de código parado esperando resposta, missão em andamento, madrugada
com o usuário ainda no PC, horas seguidas no mesmo programa — e só fala quando:

* o usuário está no PC (mexeu no mouse/teclado há pouco) mas NÃO está conversando com ela agora;
* não está em reunião/chamada, jogo ou tela cheia (vídeo, apresentação);
* passou o intervalo mínimo desde a última fala dela por conta própria (e o assunto não foi falado há pouco);
* não estourou o limite de falas por conta própria em 3 horas.

A decisão (``pick_topic``) é pura e testada; ``proactive_topics_loop`` junta os dados e chama a fala.
A fala é um DADO para a Kira dizer do jeito dela (o Gemini monta a frase com a personalidade).
"""

from __future__ import annotations

import asyncio
import ctypes
import logging
import os
import re
import time
from collections.abc import Awaitable, Callable
from dataclasses import dataclass, field
from datetime import datetime
from typing import Any

log = logging.getLogger("kira.proactive_topics")

MIN_USER_SILENCE_S = 240.0       # não puxa assunto no meio da conversa
MAX_PC_IDLE_S = 600.0            # longe do PC há mais de 10 min = ninguém para ouvir
GLOBAL_COOLDOWN_S = 25 * 60.0    # entre duas falas por conta própria
MAX_PER_3H = 4
TOPIC_COOLDOWN_S = {"lembrete": 0.0, "pergunta_codigo": 15 * 60.0, "madrugada": 3 * 3600.0, "pausa": 2 * 3600.0,
                    "missao": 10 * 60.0, "codigo_longo": 30 * 60.0, "diario": 45 * 60.0}
AWAY_FOR_RETURN_S = 600.0        # longe do PC por 10 min e voltou = "chegou"

_MEETING = re.compile(r"\b(meet|zoom|teams|webex|skype|reuni[aã]o|chamada|call|videoconfer\w*|jitsi|whereby)\b", re.I)
_GAME = re.compile(r"\b(steam|epic games|riot|valorant|league of legends|minecraft|roblox|fortnite|counter-strike|cs2|"
                   r"gta|fivem|battle\.net|xbox|playnite|retroarch|dota)\b", re.I)


@dataclass
class ProactiveContext:
    now: datetime
    user_silence_s: float              # desde a última fala dele para a Kira
    pc_idle_s: float                   # desde o último mouse/teclado no PC
    foreground_title: str = ""
    fullscreen: bool = False
    kira_idle: bool = True             # ela não está falando/pensando e ele não está falando
    reminders: list[dict[str, Any]] = field(default_factory=list)  # {"id","text","minutes"} próximos
    coder: dict[str, Any] = field(default_factory=dict)            # /api/coder/current (estado, titulo, pergunta, inicio)
    mission: dict[str, Any] = field(default_factory=dict)          # runtime/mission_executor.status()
    same_app_minutes: float = 0.0      # minutos seguidos com o mesmo programa em primeiro plano
    journal: dict[str, Any] = field(default_factory=dict)          # /api/day-journal/topic {"ids", "texto"}
    returned_to_pc: bool = False       # acabou de voltar ao PC depois de um tempo longe


@dataclass
class ProactiveMemory:
    last_spoken: float = 0.0
    spoken_times: list[float] = field(default_factory=list)
    topic_last: dict[str, float] = field(default_factory=dict)
    said_keys: set[str] = field(default_factory=set)  # assunto único (lembrete X, pergunta Y) já falado

    def record(self, topic: str, key: str, now: float) -> None:
        self.last_spoken = now
        self.spoken_times = [t for t in self.spoken_times if now - t < 3 * 3600] + [now]
        self.topic_last[topic] = now
        self.said_keys.add(key)


def busy_reason(ctx: ProactiveContext) -> str:
    """Motivo para ficar quieta ('' = pode falar)."""
    if not ctx.kira_idle:
        return "conversa_em_andamento"
    if ctx.user_silence_s < MIN_USER_SILENCE_S:
        return "falou_ha_pouco"
    if ctx.pc_idle_s > MAX_PC_IDLE_S:
        return "longe_do_pc"
    title = ctx.foreground_title or ""
    if _MEETING.search(title):
        return "reuniao"
    if _GAME.search(title):
        return "jogo"
    if ctx.fullscreen:
        return "tela_cheia"
    return ""


def _quiet_hours(now: datetime) -> bool:
    return now.hour >= 23 or now.hour < 7


def _candidates(ctx: ProactiveContext) -> list[tuple[str, str, str]]:
    """(tópico, chave única, dado para a fala) em ordem de prioridade."""
    found: list[tuple[str, str, str]] = []
    for item in ctx.reminders:
        minutes = float(item.get("minutes") or 0)
        if 3 <= minutes <= 20 and item.get("text"):
            found.append(("lembrete", f"lembrete:{item.get('id') or item.get('text')}",
                          f"Daqui a uns {int(round(minutes))} minutos tem: {item['text']}."))
    coder = ctx.coder or {}
    if coder.get("estado") == "esperando" and coder.get("pergunta"):
        found.append(("pergunta_codigo", f"pergunta:{coder.get('id')}",
                      f"O trabalho de código '{coder.get('titulo')}' continua parado esperando a sua resposta: "
                      f"{coder['pergunta']}"))
    if coder.get("estado") == "rodando" and coder.get("inicio"):
        minutes = (time.time() - float(coder["inicio"])) / 60.0
        if minutes >= 20:
            found.append(("codigo_longo", f"codigo_longo:{coder.get('id')}:{int(minutes // 20)}",
                          f"O trabalho '{coder.get('titulo')}' ainda está rodando, já faz {int(minutes)} minutos; "
                          "aviso quando acabar."))
    mission = ctx.mission or {}
    if mission.get("estado") == "aguardando_confirmacao" and mission.get("pergunta"):
        found.append(("missao", f"missao:{mission.get('id')}:{mission.get('passo')}",
                      f"A missão '{mission.get('objetivo')}' continua parada esperando o seu ok: {mission['pergunta']} Posso?"))
    journal = ctx.journal or {}
    # diário do dia (2026-12-18): "chefe, vi que fulano mandou mensagem falando..." quando ele chega/volta ao PC
    # ou depois de um bom tempo calado; nunca conteúdo sensível (o backend já filtra)
    if journal.get("texto") and journal.get("ids") and (ctx.returned_to_pc or ctx.user_silence_s >= 20 * 60):
        found.append(("diario", "diario:" + ",".join(str(i) for i in journal["ids"]), str(journal["texto"])))
    if 0 <= ctx.now.hour < 4 and ctx.now.hour * 60 + ctx.now.minute >= 30:
        found.append(("madrugada", f"madrugada:{ctx.now.date()}",
                      "Já passou da meia-noite e você continua no PC. Vai dormir logo?"))
    if ctx.same_app_minutes >= 120 and ctx.foreground_title:
        app = ctx.foreground_title.split(" - ")[-1][:40]
        found.append(("pausa", f"pausa:{app}:{int(ctx.same_app_minutes // 120)}",
                      f"Você está há {int(ctx.same_app_minutes)} minutos seguidos em {app}. Que tal uma pausa rápida "
                      "para água e esticar?"))
    return found


def pick_topic(ctx: ProactiveContext, mem: ProactiveMemory, *, mono_now: float | None = None) -> tuple[str, str, str] | None:
    now = time.monotonic() if mono_now is None else mono_now
    if busy_reason(ctx):
        return None
    if mem.last_spoken and now - mem.last_spoken < GLOBAL_COOLDOWN_S:
        urgent_only = True
    else:
        urgent_only = False
    if len([t for t in mem.spoken_times if now - t < 3 * 3600]) >= MAX_PER_3H:
        urgent_only = True
    for topic, key, text in _candidates(ctx):
        if key in mem.said_keys:
            continue
        if urgent_only and topic != "lembrete":  # lembrete perto da hora vale mesmo com outra fala há pouco
            continue
        last = mem.topic_last.get(topic)
        if last is not None and now - last < TOPIC_COOLDOWN_S.get(topic, GLOBAL_COOLDOWN_S):
            continue
        if _quiet_hours(ctx.now) and topic not in ("lembrete", "madrugada", "pergunta_codigo"):
            continue
        return topic, key, text
    return None


# ---------- dados do Windows ----------
def pc_idle_seconds() -> float:
    class LASTINPUTINFO(ctypes.Structure):
        _fields_ = [("cbSize", ctypes.c_uint), ("dwTime", ctypes.c_uint)]

    try:
        info = LASTINPUTINFO()
        info.cbSize = ctypes.sizeof(info)
        if not ctypes.windll.user32.GetLastInputInfo(ctypes.byref(info)):
            return 0.0
        return max(0.0, (ctypes.windll.kernel32.GetTickCount() - info.dwTime) / 1000.0)
    except Exception:  # noqa: BLE001
        return 0.0


def foreground_window() -> tuple[str, bool]:
    """Título da janela da frente e se ela cobre o monitor inteiro (jogo, vídeo, apresentação)."""
    try:
        user32 = ctypes.windll.user32
        hwnd = user32.GetForegroundWindow()
        if not hwnd:
            return "", False
        length = user32.GetWindowTextLengthW(hwnd)
        buf = ctypes.create_unicode_buffer(length + 1)
        user32.GetWindowTextW(hwnd, buf, length + 1)
        title = buf.value or ""

        class RECT(ctypes.Structure):
            _fields_ = [("left", ctypes.c_long), ("top", ctypes.c_long), ("right", ctypes.c_long), ("bottom", ctypes.c_long)]

        class MONITORINFO(ctypes.Structure):
            _fields_ = [("cbSize", ctypes.c_ulong), ("rcMonitor", RECT), ("rcWork", RECT), ("dwFlags", ctypes.c_ulong)]

        rect = RECT()
        user32.GetWindowRect(hwnd, ctypes.byref(rect))
        mon = user32.MonitorFromWindow(hwnd, 2)
        info = MONITORINFO()
        info.cbSize = ctypes.sizeof(info)
        user32.GetMonitorInfoW(mon, ctypes.byref(info))
        m = info.rcMonitor
        shell = title in ("", "Program Manager")
        full = (not shell and rect.left <= m.left and rect.top <= m.top and rect.right >= m.right and rect.bottom >= m.bottom)
        return title, full
    except Exception:  # noqa: BLE001
        return "", False


def upcoming_reminders(items: list[dict[str, Any]], now: datetime) -> list[dict[str, Any]]:
    out = []
    for item in items or []:
        if str(item.get("status") or "pending") not in ("pending", "scheduled", "snoozed", ""):
            continue
        raw = item.get("snooze_until") or item.get("due_at")
        try:
            due = datetime.fromisoformat(str(raw))
        except (TypeError, ValueError):
            continue
        if due.tzinfo is None:
            due = due.astimezone()
        minutes = (due - now.astimezone(due.tzinfo)).total_seconds() / 60.0
        if 0 < minutes <= 30:
            out.append({"id": item.get("id"), "text": str(item.get("text") or "")[:120], "minutes": minutes})
    return out


def enabled() -> bool:
    return str(os.getenv("KIRA_PROACTIVE_TOPICS", "1")).strip().lower() not in ("0", "false", "nao", "off")


async def proactive_topics_loop(*, speak: Callable[[str], Awaitable[Any]], is_idle: Callable[[], bool],
                                user_silence: Callable[[], float], base_url: str, poll_seconds: float = 30.0,
                                mission_status: Callable[[], dict[str, Any]] | None = None,
                                logger: logging.Logger | None = None) -> None:
    import httpx

    output = logger or log
    mem = ProactiveMemory()
    app_since: dict[str, Any] = {"title": "", "t": time.monotonic()}
    away = {"idle": 0.0}
    headers = {"X-Kira-Internal": str(os.getenv("KIRA_INTERNAL_TOKEN") or "")}
    async with httpx.AsyncClient(base_url=str(base_url).rstrip("/"), headers=headers, verify=False,
                                 timeout=httpx.Timeout(connect=0.5, read=3.0, write=1.0, pool=0.5)) as client:
        output.info("PROACTIVE_TOPICS_LOOP_STARTED")
        while True:
            await asyncio.sleep(poll_seconds)
            if not enabled():
                continue
            title, full = await asyncio.to_thread(foreground_window)
            app = title.split(" - ")[-1].strip().lower()
            if app != app_since["title"]:
                app_since.update(title=app, t=time.monotonic())
            now = datetime.now().astimezone()
            ctx = ProactiveContext(now=now, user_silence_s=float(user_silence()), pc_idle_s=await asyncio.to_thread(pc_idle_seconds),
                                   foreground_title=title, fullscreen=full, kira_idle=bool(is_idle()),
                                   same_app_minutes=(time.monotonic() - app_since["t"]) / 60.0,
                                   mission=(mission_status() if mission_status else {}) or {})
            ctx.returned_to_pc = away["idle"] >= AWAY_FOR_RETURN_S and ctx.pc_idle_s < 60
            away["idle"] = ctx.pc_idle_s
            if busy_reason(ctx):
                continue
            try:
                r = await client.get("/api/day-journal/topic")
                ctx.journal = (r.json() or {}) if r.status_code == 200 else {}
            except (httpx.HTTPError, ValueError):
                pass
            try:
                r = await client.get("/api/reminders")
                ctx.reminders = upcoming_reminders((r.json() or {}).get("items") or [], now) if r.status_code == 200 else []
            except (httpx.HTTPError, ValueError):
                pass
            try:
                r = await client.get("/api/coder/current")
                body = r.json() if r.status_code == 200 else {}
                ctx.coder = (body.get("job") if isinstance(body, dict) and isinstance(body.get("job"), dict) else body) or {}
            except (httpx.HTTPError, ValueError):
                pass
            choice = pick_topic(ctx, mem)
            if not choice:
                continue
            topic, key, text = choice
            try:
                delivered = await asyncio.wait_for(speak(text), timeout=40.0)
            except Exception as exc:  # noqa: BLE001
                output.warning("PROACTIVE_TOPIC_SPEAK_FAILED reason=%s", type(exc).__name__)
                delivered = False
            if delivered is not False:
                mem.record(topic, key, time.monotonic())
                if topic == "diario":
                    try:
                        await client.post("/api/day-journal/mentioned", json={"ids": list((ctx.journal or {}).get("ids") or [])})
                    except httpx.HTTPError:
                        pass
                output.info("PROACTIVE_TOPIC_SPOKEN topic=%s", topic)


__all__ = ["ProactiveContext", "ProactiveMemory", "busy_reason", "pick_topic", "proactive_topics_loop", "upcoming_reminders"]
