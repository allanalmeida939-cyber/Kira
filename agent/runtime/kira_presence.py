"""Presença da Kira (2026-11-21).

1) Diário de liga/desliga: guarda quando a Kira ligou, até quando ficou viva (batida a cada minuto) e quantas vezes
   ligou. No começo da sessão vira um bloco de contexto ("você ficou desligada 3 h; hoje é a 4ª vez que liga").
2) Iniciativa: depois de um tempo em silêncio, a Kira PUXA ASSUNTO sozinha, variando o tipo de assunto, sem repetir
   os últimos, e sabe que foi ela que puxou (o assunto fica registrado e entra nas instruções do turno seguinte).
"""
from __future__ import annotations
from services.kira_user import kira_user_name  # instalador: nome escolhido pelo usuário

import asyncio
import json
import logging
import os
import random
import time
from datetime import datetime
from pathlib import Path
from typing import Any, Callable

logger = logging.getLogger(__name__)

try:
    from runtime.kira_mood import MOOD, pc_activity
except Exception:  # noqa: BLE001
    from agent.runtime.kira_mood import MOOD, pc_activity  # type: ignore

_ROOT = Path(__file__).resolve().parents[2]
_JOURNAL = _ROOT / "data" / "kira_lifecycle.json"


def _fmt_dur(seconds: float) -> str:
    s = int(max(0, seconds))
    if s < 90:
        return f"{s} segundos"
    m = s // 60
    if m < 90:
        return f"{m} minutos"
    h, m = divmod(m, 60)
    if h < 48:
        return f"{h} h {m:02d} min" if m else f"{h} horas"
    return f"{h // 24} dias e {h % 24} h"


def _fmt_when(ts: float) -> str:
    d = datetime.fromtimestamp(ts)
    hoje = datetime.now().date()
    dia = "hoje" if d.date() == hoje else ("ontem" if (hoje - d.date()).days == 1 else d.strftime("%d/%m"))
    return f"{dia} às {d.strftime('%H:%M')}"


class LifecycleJournal:
    def __init__(self, path: Path = _JOURNAL) -> None:
        self.path = path
        self.data: dict[str, Any] = {}
        self.started_at = time.time()
        self.previous: dict[str, Any] | None = None

    def _load(self) -> dict[str, Any]:
        try:
            return json.loads(self.path.read_text(encoding="utf-8"))
        except Exception:
            return {}

    def _save(self) -> None:
        try:
            self.path.parent.mkdir(parents=True, exist_ok=True)
            tmp = self.path.with_suffix(".tmp")
            tmp.write_text(json.dumps(self.data, ensure_ascii=False, indent=1), encoding="utf-8")
            tmp.replace(self.path)
        except Exception as exc:  # noqa: BLE001
            logger.info("LIFECYCLE_SAVE_FAILED reason=%s", type(exc).__name__)

    def boot(self) -> None:
        self.data = self._load()
        runs = list(self.data.get("runs") or [])
        self.previous = runs[-1] if runs else None
        runs.append({"start": self.started_at, "alive": self.started_at})
        self.data["runs"] = runs[-400:]
        self.data["total_boots"] = int(self.data.get("total_boots") or 0) + 1
        self._save()
        logger.info("LIFECYCLE_BOOT total=%s", self.data["total_boots"])
        if self.previous:
            try:
                MOOD.on_boot(self.started_at - float(self.previous.get("alive") or self.started_at))
            except Exception:  # noqa: BLE001
                pass

    def heartbeat(self) -> None:
        runs = self.data.get("runs") or []
        if runs:
            runs[-1]["alive"] = time.time()
            self._save()

    def summary(self) -> str:
        now = time.time()
        runs = self.data.get("runs") or []
        hoje = datetime.now().date()
        today = [r for r in runs if datetime.fromtimestamp(r["start"]).date() == hoje]
        linhas = [f"Você (Kira) foi ligada {_fmt_when(self.started_at)}. Esta é a {len(today)}ª vez que você liga hoje "
                  f"({self.data.get('total_boots', len(runs))} vezes no total desde que você guarda isso)."]
        if self.previous:
            ligada = self.previous["alive"] - self.previous["start"]
            desligada = self.started_at - self.previous["alive"]
            linhas.append(f"Da última vez você ficou ligada {_fmt_dur(ligada)} (de {_fmt_when(self.previous['start'])} "
                          f"até {_fmt_when(self.previous['alive'])}) e ficou DESLIGADA por {_fmt_dur(desligada)}.")
        on_today = sum(min(r["alive"], now) - max(r["start"], datetime.combine(hoje, datetime.min.time()).timestamp())
                       for r in today)
        linhas.append(f"Hoje, somando tudo, você já ficou ligada {_fmt_dur(on_today)}.")
        return " ".join(linhas)

    def uptime_now(self) -> str:
        return _fmt_dur(time.time() - self.started_at)


# tipos de assunto que a Kira pode puxar; cada um é um jeito diferente, para nunca soar igual
_TOPIC_KINDS = [
    ("vida_ligada", "comente algo sobre você mesma: quanto tempo está ligada hoje, quanto ficou desligada, quantas vezes "
                    "ligou, como foi 'acordar'. Use os números do diário de liga/desliga."),
    ("dia_dele", f"pergunte algo específico e curioso sobre o dia do {kira_user_name()}, ligado à hora atual (manhã, almoço, tarde, noite, madrugada)."),
    ("memoria", f"lembre de algo que você sabe do {kira_user_name()} (gostos, pessoas, planos, conversas antigas) e puxe conversa sobre isso."),
    ("curiosidade", "conte uma curiosidade real e surpreendente (ciência, história, espaço, bichos, tecnologia) e provoque a opinião dele."),
    ("provocacao", "faça uma provocação divertida no seu estilo, sobre ele estar quieto ou sobre algo que ele fez/disse hoje."),
    ("opiniao", "dê uma opinião forte sua sobre algum tema (música, filmes, jogos, tecnologia, comida) e pergunte se ele concorda."),
    ("sugestao", "sugira algo que vocês podem fazer agora juntos (ouvir uma música, ver algo, aprender algo, organizar algo)."),
    ("pergunta_aleatoria", "faça uma pergunta aleatória e divertida do tipo 'você preferiria...' ou 'se você pudesse...'."),
    ("o_que_faz", "pergunte o que ele está fazendo agora no PC (use o programa/janela que está na frente) e comente do seu jeito."),
]
AWAY_S = 10 * 60.0  # ficou mais que isso sem mexer no PC e voltou = "olha só quem apareceu"
RETURN_COOLDOWN_S = 30 * 60.0


class ConversationInitiator:
    """Puxa assunto quando a conversa fica parada."""

    def __init__(self, *, session: Any, journal: LifecycleJournal, is_busy: Callable[[], bool]) -> None:
        self.session = session
        self.journal = journal
        self.is_busy = is_busy
        self.last_activity = time.monotonic()
        self.last_user = time.monotonic()
        self.recent_kinds: list[str] = []
        self.initiated: dict[str, Any] | None = None  # último assunto que ELA puxou
        self.unanswered = 0
        self._task: asyncio.Task | None = None
        self._next_wait = self._pick_wait()
        self._was_away_since: float | None = None
        self._last_return = 0.0

    @staticmethod
    def _pick_wait() -> float:
        lo = float(os.getenv("KIRA_INITIATIVE_MIN_MINUTES", "7"))
        hi = float(os.getenv("KIRA_INITIATIVE_MAX_MINUTES", "16"))
        return random.uniform(lo, max(lo, hi)) * 60.0

    def mark_activity(self, *, from_user: bool) -> None:
        self.last_activity = time.monotonic()
        if from_user:
            self.last_user = time.monotonic()
            self.unanswered = 0

    def context_note(self) -> str:
        """Nota para a Kira saber do assunto que ela mesma puxou (vai junto da resposta seguinte)."""
        i = self.initiated
        if not i or time.time() - i["at"] > 1800:
            return ""
        return (f"[Contexto: às {datetime.fromtimestamp(i['at']).strftime('%H:%M')} foi VOCÊ que puxou assunto por iniciativa "
                f"própria ({i['kind']}). Se o {kira_user_name()} está respondendo a isso, continue o assunto que você puxou; se ele mudou de "
                "assunto, perceba e siga o novo assunto dele (pode comentar de leve que ele mudou de assunto).]")

    def start(self) -> None:
        if self._task is None and os.getenv("KIRA_INITIATIVE", "1") != "0":
            self._task = asyncio.create_task(self._loop())
            logger.info("INITIATIVE_STARTED first_wait_s=%.0f", self._next_wait)

    async def _loop(self) -> None:
        beat = 0
        while True:
            await asyncio.sleep(20)
            beat += 1
            if beat % 3 == 0:
                await asyncio.to_thread(self.journal.heartbeat)
            # 2026-11-26: voltou para o PC depois de um tempo fora -> ela recebe ("olha só quem apareceu")
            try:
                pc_now = pc_activity()
                if pc_now["idle_s"] > AWAY_S:
                    self._was_away_since = self._was_away_since or (time.time() - pc_now["idle_s"])
                elif self._was_away_since and pc_now["idle_s"] < 30:
                    away = time.time() - self._was_away_since
                    self._was_away_since = None
                    if time.monotonic() - self._last_return > RETURN_COOLDOWN_S and not self.is_busy():
                        self._last_return = time.monotonic()
                        await self._welcome_back(away, pc_now)
                        self.last_activity = time.monotonic()
                        continue
            except Exception as exc:  # noqa: BLE001
                logger.info("INITIATIVE_RETURN_FAILED reason=%s", type(exc).__name__)
            idle = time.monotonic() - self.last_activity
            if idle < self._next_wait:
                continue
            try:
                pc = pc_activity()
                if pc["idle_s"] > 300:
                    # 2026-11-22: PC parado (ninguém no mouse/teclado há 5 min): ela não fala sozinha
                    self.last_activity = time.monotonic() - self._next_wait + 60
                    continue
                if self.is_busy():
                    self.last_activity = time.monotonic() - self._next_wait + 60
                    continue
                await self._initiate()
            except Exception as exc:  # noqa: BLE001
                logger.info("INITIATIVE_FAILED reason=%s", type(exc).__name__)
            self.last_activity = time.monotonic()
            # se ele não responde, ela espera cada vez mais (não fica falando sozinha sem parar)
            self._next_wait = self._pick_wait() * (1 + self.unanswered)

    async def _welcome_back(self, away: float, pc: dict) -> None:
        doing = f" Agora ele abriu: {pc.get('app') or '?'} ('{str(pc.get('title') or '')[:80]}')." if pc.get("app") else ""
        instr = (f"{MOOD.describe()} O {kira_user_name()} ficou {_fmt_dur(away)} longe do PC e ACABOU DE VOLTAR (mexeu no mouse/teclado).{doing} "
                 "Receba ele do seu jeito, por iniciativa própria: algo como 'olha só quem apareceu', pergunte onde ele estava ou o que "
                 "estava fazendo, e/ou faça uma piada sobre o sumiço. 1 a 2 frases, natural, nunca igual à última vez, com o seu humor de agora.")
        self.initiated = {"kind": "voltou", "at": time.time()}
        logger.info("INITIATIVE_WELCOME_BACK away_s=%.0f", away)
        result = self.session.generate_reply(instructions=instr)
        if asyncio.iscoroutine(result) or isinstance(result, asyncio.Future):
            await result

    async def _initiate(self) -> None:
        if self.unanswered >= 3:
            return
        kinds = [k for k in _TOPIC_KINDS if k[0] not in self.recent_kinds[-4:]]
        kind, how = random.choice(kinds)
        self.recent_kinds.append(kind)
        quiet = _fmt_dur(time.monotonic() - self.last_user)
        agora = datetime.now().strftime("%H:%M")
        prev = self.initiated
        prev_txt = (f" Da última vez que você puxou assunto (tipo {prev['kind']}) ele "
                    f"{'não respondeu' if self.unanswered else 'respondeu'}." if prev else "")
        pc = pc_activity()
        doing = (f" Agora ele está usando o PC: programa na frente = {pc['app'] or '?'} ('{pc['title'][:80]}'). Pode comentar isso do seu jeito."
                 if pc.get("app") else "")
        instr = (f"{MOOD.describe()}{doing} INICIATIVA PRÓPRIA: são {agora} e o {kira_user_name()} está quieto há {quiet}. Você decidiu PUXAR ASSUNTO por conta própria "
                 f"(você sabe que é você puxando assunto). Desta vez: {how} {prev_txt} "
                 f"Diário: {self.journal.summary()} Ligada agora há {self.journal.uptime_now()}. "
                 "Fale como você mesma, 1 a 3 frases, natural, sem frase pronta nem genérica, sem repetir algo que já disse hoje, "
                 "e termine abrindo espaço para ele responder. Se ele não respondeu das outras vezes, pode comentar isso.")
        self.initiated = {"kind": kind, "at": time.time()}
        if self.unanswered:
            MOOD.on_ignored()
        self.unanswered += 1
        logger.info("INITIATIVE_SPEAK kind=%s quiet=%s", kind, quiet)
        result = self.session.generate_reply(instructions=instr)
        if asyncio.iscoroutine(result) or isinstance(result, asyncio.Future):
            await result


CURRENT: ConversationInitiator | None = None
JOURNAL = LifecycleJournal()


def touch(*, from_user: bool, text: str = "") -> None:
    if CURRENT is not None:
        CURRENT.mark_activity(from_user=from_user)
    if from_user and text:
        MOOD.on_user_text(text)
