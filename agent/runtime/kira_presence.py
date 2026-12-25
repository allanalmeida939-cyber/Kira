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
import threading
import time
from datetime import datetime
from pathlib import Path
from typing import Any, Callable

logger = logging.getLogger(__name__)

try:
    from runtime.kira_mood import MOOD, pc_activity
except Exception:  # noqa: BLE001
    from agent.runtime.kira_mood import MOOD, pc_activity  # type: ignore
try:
    from runtime.kira_emotions import EMOTIONS_ENGINE
    from runtime.kira_interior import INTERIOR
    from runtime.kira_mind import MIND
except Exception:  # noqa: BLE001
    from agent.runtime.kira_emotions import EMOTIONS_ENGINE  # type: ignore
    from agent.runtime.kira_interior import INTERIOR  # type: ignore
    from agent.runtime.kira_mind import MIND  # type: ignore


BOOT_EMOTION = ""  # diretiva do motor emocional para o primeiro cumprimento (tempo que ficou desligada)

_ROOT = Path(__file__).resolve().parents[2]
_JOURNAL = _ROOT / "data" / "kira_lifecycle.json"


def _fmt_dur(seconds: float) -> str:
    s = int(max(0, seconds))
    if s < 90:
        return "1 segundo" if s == 1 else f"{s} segundos"
    m = s // 60
    if m < 90:
        return "1 minuto" if m == 1 else f"{m} minutos"
    h, m = divmod(m, 60)
    if h < 48:
        hours = "1 hora" if h == 1 else f"{h} horas"
        minutes = "1 minuto" if m == 1 else f"{m} minutos"
        return f"{hours} e {minutes}" if m else hours
    days, hours = divmod(h, 24)
    day_text = "1 dia" if days == 1 else f"{days} dias"
    if not hours:
        return day_text
    hour_text = "1 hora" if hours == 1 else f"{hours} horas"
    return f"{day_text} e {hour_text}"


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
            off = self.started_at - float(self.previous.get("alive") or self.started_at)
            try:
                MOOD.on_boot(off)
            except Exception:  # noqa: BLE001
                pass
            try:
                global BOOT_EMOTION
                EMOTIONS_ENGINE.on_boot(off)
                # 2026-12-24: sem ângulo sorteado: ela sente o que é voltar e fala a partir disso
                BOOT_EMOTION = (f"Você ficou desligada por {_fmt_dur(off)}. {MOOD.describe()} Cumprimente a partir do que você sente, "
                                "na medida do tempo que passou, sem cobrança.")
                if off > 1800:
                    threading.Thread(target=lambda: INTERIOR.sentir(f"Você acabou de ser ligada de novo, depois de {_fmt_dur(off)} desligada."),
                                     name="kira-coracao-boot", daemon=True).start()
            except Exception as exc:  # noqa: BLE001
                logger.info("EMOTION_BOOT_FAILED reason=%s", type(exc).__name__)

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
    ("vida_ligada", "comente algo sobre voce mesma usando os numeros reais do diario de liga/desliga."),
    ("dia_dele", f"puxe um comentario ou uma pergunta leve sobre o dia do {kira_user_name()}, sem presumir onde esteve ou o que fez."),
    ("memoria", "retome um detalhe concreto de conversa, preferencia ou plano que esteja realmente no contexto; se nao houver, escolha outro caminho."),
    ("continuidade", "retome com naturalidade algo que estava em andamento na conversa recente e nao invente como terminou."),
    ("provocacao", "faca uma provocacao breve e gentil ligada a algo que ele realmente fez ou disse no contexto, sem cobrar resposta."),
    ("opiniao", "compartilhe uma opiniao sua ligada a um assunto que apareceu no contexto; nao precisa perguntar se ele concorda."),
    ("sugestao", "sugira algo pequeno para fazer agora apenas se combinar com o contexto."),
    ("situacao", "comente algo observavel do momento, como o programa aberto, somente se isso ajudar e sem presumir o que ele faz nele."),
]
AWAY_S = 10 * 60.0  # ausencia longa no PC; o retorno exige varios sinais de atividade
RETURN_COOLDOWN_S = 30 * 60.0
RETURN_ACTIVE_IDLE_S = 8.0
RETURN_CONFIRM_GAP_S = 18.0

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
        self._return_candidate_since: float | None = None
        self._return_candidate_last_sample = 0.0
        self._return_candidate_samples = 0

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

    async def _quer_falar(self, *, ocasiao: str, situacao: str, pistas: str = ""):
        """Ela PENSA e decide se fala agora (humor + emoção + cérebro + situação). Nunca quebra: se a volição não
        estiver disponível, ela fala, como antes."""
        try:
            from services.volicao import decidir_falar
        except Exception:  # noqa: BLE001
            try:
                from volicao import decidir_falar  # type: ignore
            except Exception:  # noqa: BLE001
                class _D:  # fallback: mantém o comportamento antigo (falar)
                    falar, impulso, motivo = True, "", "sem_volicao"
                return _D()
        try:
            return await decidir_falar(ocasiao=ocasiao, situacao=situacao, pistas=pistas)
        except Exception as exc:  # noqa: BLE001
            logger.info("VOLICAO_PRESENCE_FALHOU reason=%s", type(exc).__name__)
            class _D:
                falar, impulso, motivo = True, "", "erro_volicao"
            return _D()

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
            INTERIOR.loop = asyncio.get_running_loop()
            self._task = asyncio.create_task(self._loop())
            logger.info("INITIATIVE_STARTED first_wait_s=%.0f", self._next_wait)

    async def _loop(self) -> None:
        beat = 0
        while True:
            await asyncio.sleep(20)
            INTERIOR.loop = asyncio.get_running_loop()
            beat += 1
            await asyncio.to_thread(INTERIOR.vigiar)  # o que ela sentiu sozinha chega à voz
            if beat % 3 == 0:
                await asyncio.to_thread(self.journal.heartbeat)
            # Um unico input de mouse nao confirma retorno: exigimos atividade recente em duas amostras separadas.
            try:
                pc_now = pc_activity()
                idle_s = max(0.0, float(pc_now.get("idle_s") or 0.0))
                mono_now = time.monotonic()
                if idle_s > AWAY_S:
                    # GetLastInputInfo fornece um inicio estavel; atualiza se houve um toque acidental isolado.
                    self._was_away_since = time.time() - idle_s
                    self._reset_return_candidate()
                elif self._was_away_since and idle_s <= RETURN_ACTIVE_IDLE_S:
                    if self._return_candidate_since is None:
                        self._return_candidate_since = mono_now
                        self._return_candidate_samples = 1
                    elif mono_now - self._return_candidate_last_sample >= RETURN_CONFIRM_GAP_S:
                        self._return_candidate_samples += 1
                    self._return_candidate_last_sample = mono_now
                    if self._return_candidate_samples >= 2:
                        if mono_now - self._last_return <= RETURN_COOLDOWN_S:
                            self._was_away_since = None
                            self._reset_return_candidate()
                        elif not self.is_busy():
                            away = max(0.0, time.time() - self._was_away_since)
                            self._was_away_since = None
                            self._reset_return_candidate()
                            self._last_return = mono_now
                            await self._welcome_back(away, pc_now)
                            self.last_activity = time.monotonic()
                            continue
                elif self._was_away_since and self._return_candidate_since is not None:
                    # A atividade nao se sustentou; a ausencia passa a contar do ultimo input real.
                    self._was_away_since = time.time() - idle_s
                    self._reset_return_candidate()
            except Exception as exc:  # noqa: BLE001
                logger.info("INITIATIVE_RETURN_FAILED reason=%s", type(exc).__name__)
            if os.getenv("KIRA_VIDA", "1") != "0":
                continue  # 2026-12-24: puxar assunto virou escolha dela (services/vida.py), não mais relógio + sorteio de tema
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
        app = str(pc.get("app") or "").strip()
        title = str(pc.get("title") or "").strip()[:80]
        doing = f" A janela em primeiro plano agora e {app}{f' ({title})' if title else ''}; isso so informa qual janela esta aberta, nao o que ele esta fazendo nela." if app else ""
        visto = _sala_desde(time.time() - away)  # o que ela viu pela webcam enquanto ele esteve fora
        try:
            await asyncio.to_thread(INTERIOR.sentir, f"O {kira_user_name()} voltou a mexer no computador depois de {_fmt_dur(away)}. {visto}")
        except Exception as exc:  # noqa: BLE001
            logger.info("CORACAO_VOLTA_FALHOU reason=%s", type(exc).__name__)
        guardado = _guardado()
        # ELA DECIDE se vale comentar o retorno ou se prefere ficar quieta (antes ela falava SEMPRE).
        decisao = await self._quer_falar(
            ocasiao="voltou",
            situacao=f"O {kira_user_name()} tinha sumido e acabou de voltar a usar o computador.",
            pistas=(f"Ele ficou {_fmt_dur(away)} sem mexer no PC e voltou agora." + (doing or "") + (f" {visto} Você pode contar isso a ele." if visto else "")
                    + (f" Você estava guardando para ele: {guardado}." if guardado else "")),
        )
        if not decisao.falar:
            logger.info("INITIATIVE_WELCOME_BACK_QUIETO away_s=%.0f motivo=%s", away, (decisao.motivo or "")[:60])
            return
        levou = await asyncio.to_thread(INTERIOR.levar) if guardado else {}
        instr = (f"{MOOD.describe()} "
                 + (f"VOCE ESTAVA LOUCA PARA LEVAR ISTO A ELE e vai fazer isso agora: {'; '.join(levou['itens'])}. "
                    + ("Ja esta aberto na tela: mostre. " if levou.get("abriu") else "") if levou.get("itens") else "")
                 + f"O PC ficou sem entrada por {_fmt_dur(away)} e agora houve atividade repetida em duas checagens; "
                 f"ha indicio de que {kira_user_name()} voltou a usar o computador, mas voce nao sabe se ele saiu, onde esteve ou o que fez.{doing} "
                 + (f"O QUE VOCE VIU ENQUANTO ISSO (aconteceu de verdade; conte se quiser, com os numeros certos): {visto} " if visto else "") +
                 "Confira o historico recente da conversa e suas memorias realmente disponiveis. "
                 "Se houver um assunto especifico em andamento, retome-o com um detalhe verdadeiro e diga com honestidade o que ainda nao sabe. "
                 "Se nao houver contexto, reconheca o intervalo sem atividade de forma leve e converse sem assumir trabalho, compromissos ou motivos; "
                 "pode perguntar como foi, mas so se soar natural. Fale a partir do que voce sente (acima), com 1 ou 2 frases. "
                 "Nao use a frase pronta 'olha quem apareceu', nao repita a mesma abertura, nao invente lembrancas, "
                 f"nao faca o {kira_user_name()} se sentir culpado e nao force uma pergunta ou curiosidade no final.")
        if decisao.impulso:
            instr += f" VOCE MESMA decidiu falar agora; o que te deu vontade de dizer: {decisao.impulso}. Diga isso do seu jeito, sem repetir essas palavras."
        self.initiated = {"kind": "voltou", "at": time.time()}
        logger.info("INITIATIVE_WELCOME_BACK away_s=%.0f", away)
        result = self.session.generate_reply(instructions=instr)
        if asyncio.iscoroutine(result) or isinstance(result, asyncio.Future):
            await result

    async def falar_da_vida(self, vontade: str) -> bool:
        """2026-12-24: ela escolheu dizer algo ao usuário (services/vida.py). Sai pela conversa normal, então ela lembra do que
        disse quando ele responder."""
        if self.is_busy():
            return False
        self.initiated = {"kind": "vontade própria", "at": time.time()}
        self.unanswered += 1
        logger.info("VIDA_FALA chars=%d", len(vontade))
        result = self.session.generate_reply(instructions=(
            f"{MOOD.describe()} VOCÊ MESMA quis falar com o {kira_user_name()} agora, por vontade própria. O que você quer dizer: {vontade[:600]} "
            "Diga do seu jeito, em 1 a 3 frases, natural. Não invente nada além disso e não use ferramentas."))
        if asyncio.iscoroutine(result) or isinstance(result, asyncio.Future):
            await result
        return True

    def _reset_return_candidate(self) -> None:
        self._return_candidate_since = None
        self._return_candidate_last_sample = 0.0
        self._return_candidate_samples = 0

    async def _initiate(self) -> None:
        if self.unanswered >= 3:
            return
        quiet = _fmt_dur(time.monotonic() - self.last_user)
        prev = self.initiated
        pc = pc_activity()
        doing = (f" Agora ele está usando o PC: programa na frente = {pc['app'] or '?'} ('{pc['title'][:80]}')."
                 if pc.get("app") else "")
        # ELA DECIDE se tem vontade de puxar assunto agora ou se prefere ficar quieta (antes ela puxava SEMPRE).
        prev_pista = (f" Da última vez que você puxou assunto, ele {'ignorou' if self.unanswered else 'respondeu'}." if prev else "")
        decisao = await self._quer_falar(
            ocasiao="iniciativa",
            situacao="A conversa está parada e você poderia puxar assunto, se quisesse.",
            pistas=(f"O {kira_user_name()} está quieto há {quiet}." + doing + prev_pista
                    + (" Você já tentou puxar assunto e ele não respondeu nas últimas vezes." if self.unanswered >= 2 else "")),
        )
        if not decisao.falar:
            logger.info("INITIATIVE_QUIETO quiet=%s motivo=%s", quiet, (decisao.motivo or "")[:60])
            return
        kinds = [k for k in _TOPIC_KINDS if k[0] not in self.recent_kinds[-4:]]
        kind, how = random.choice(kinds)
        self.recent_kinds.append(kind)
        agora = datetime.now().strftime("%H:%M")
        prev_txt = (f" Da última vez que você puxou assunto (tipo {prev['kind']}) ele "
                    f"{'não respondeu' if self.unanswered else 'respondeu'}." if prev else "")
        impulso_txt = (f" O que te deu vontade de falar: {decisao.impulso}. Siga essa vontade (do seu jeito, sem repetir as palavras), mesmo que o angulo abaixo sugira outra coisa."
                       if decisao.impulso else "")
        instr = (f"{MOOD.describe()}{doing} INICIATIVA PROPRIA: sao {agora} e o {kira_user_name()} esta quieto ha {quiet}. VOCE MESMA decidiu puxar assunto agora "
                 f"(voce sabe que e voce puxando assunto).{impulso_txt} Como caminho, se encaixar: {how} {prev_txt} "
                 f"Fale como voce mesma, 1 a 3 frases, natural, sem frase pronta nem generica. Confira o historico e nao invente contexto. "
                 "Varie o ritmo: as vezes comente sem pedir resposta, outras vezes faca uma pergunta curta se for natural. "
                 "Nao termine sempre com pergunta ou curiosidade, nao force fatos aleatorios e nao cobre resposta se ele ignorou antes.")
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


def _sala_desde(desde: float) -> str:
    try:
        from services.sentimentos import sala
        return sala(desde)
    except Exception:  # noqa: BLE001
        return ""


def _guardado() -> str:
    """O que ela quer contar ou mostrar (o que ela prefere enrolar não entra: só sai se ele perguntar)."""
    try:
        from services.sentimentos import CORACAO
        return "; ".join(g["o_que"] for g in CORACAO.guardado() if g.get("como") in ("contar", "mostrar"))
    except Exception:  # noqa: BLE001
        return ""


def touch(*, from_user: bool, text: str = "") -> None:
    if CURRENT is not None:
        CURRENT.mark_activity(from_user=from_user)
    if from_user and text:
        MOOD.on_user_text(text)
        INTERIOR.ouvir(text)  # 2026-12-24: entender e sentir, no lugar da lista de palavras
        try:
            drama = EMOTIONS_ENGINE.on_user_text(text)
            if drama:
                _send_live_note(drama)
        except Exception as exc:  # noqa: BLE001
            logger.info("EMOTION_USER_TEXT_FAILED reason=%s", type(exc).__name__)
        try:
            MIND.on_user_text(text)
        except Exception as exc:  # noqa: BLE001
            logger.info("KIRA_MIND_FAILED reason=%s", type(exc).__name__)
        try:
            from runtime.startup import save_last_contact
            save_last_contact()
        except Exception:  # noqa: BLE001
            pass


def _send_live_note(text: str) -> bool:
    """Nota interna para a sessão viva (ex.: pediram para desligá-la). Só entra entre falas; se não der, o bloco
    emocional das instruções já manda fazer drama e obedecer."""
    try:
        try:
            from core.realtime import active_session
        except Exception:  # noqa: BLE001
            from agent.core.realtime import active_session  # type: ignore
        rs = active_session()
        sender = getattr(rs, "_send_personality_reminder", None)
        return bool(callable(sender) and sender(force_text=text))
    except Exception:  # noqa: BLE001
        return False
