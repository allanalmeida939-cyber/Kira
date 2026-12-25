"""Humor dinâmico da personalidade (2026-12-18).

A base da personalidade é a do usuário (Configurações > Personalidade, configs/kira_settings.json) e NUNCA é alterada
aqui. Este módulo guarda só um AJUSTE TEMPORÁRIO, em data/kira_personality_mood.json:

- irritação (0..1): sobe quando ele xinga, manda calar, reclama dela; deixa a Kira mais bruta/debochada/impaciente;
- afeto (0..1): sobe com carinho e elogio; amolece (mais carinho/meiguice, menos grosseria).

Os dois voltam sozinhos ao zero (meia-vida de 40 min), então os valores efetivos voltam aos poucos para a base.
O arquivo é lido pelo agente (nota na conversa viva) e pelo servidor da interface (os controles mostram o ajuste).

Recusa por birra: muito irritada, ela PODE se negar a um pedido simples e não urgente ("faz você", "pede direito").
Nunca para segurança, emergência, alarme, lembrete, remédio, nem quando ele insiste pela segunda vez.
"""
from __future__ import annotations
from services.kira_user import kira_user_name  # instalador: nome escolhido pelo usuário

import json
import os
import random
import re
import tempfile
import time
import unicodedata
from pathlib import Path
from typing import Any

STATE_PATH = Path(__file__).resolve().parents[1] / "data" / "kira_personality_mood.json"
HALF_LIFE_S = 40 * 60.0
REFUSAL_MIN_ANGER = 0.55
REFUSAL_WINDOW_S = 120.0

# Quanto cada traço anda com irritação/afeto no máximo (1.0). Arredondado em passos de 5 como os controles.
ANGER_EFFECT: dict[str, int] = {
    "grosseria": 40, "brutalidade": 30, "impaciencia": 40, "deboche": 30, "sarcasmo": 25, "provocacoes": 25,
    "palavroes": 20, "ironia": 15, "teimosia": 20, "paciencia": -45, "carinho": -35, "meiguice": -35,
    "elogios": -30, "bajulacao": -20, "sensibilidade": 15,
}
AFFECTION_EFFECT: dict[str, int] = {
    "carinho": 30, "meiguice": 30, "sensibilidade": 20, "elogios": 20, "paciencia": 20, "intimidade": 15,
    "grosseria": -30, "brutalidade": -25, "deboche": -20, "sarcasmo": -15, "impaciencia": -20, "provocacoes": -10,
}

_RUDE = re.compile(
    r"\b(burra|idiota|imbecil|inutil|lixo|cala a boca|cala boca|calaboca|chata|otaria|retardada|estupida|"
    r"vai se f\w*|vai tomar no|desgracada|lerda|lesada|anta|jumenta|porcaria de|sua merda|que merda voce|"
    r"nao serve pra nada|nao presta|para de (falar|enrolar)|fala direito|ta surda|tá surda|presta atencao)\b",
    re.I,
)
_ANNOYED = re.compile(r"\b(de novo\??|ja falei|ja disse|quantas vezes|aff+|afe|que saco|que droga|errou de novo|errado de novo)\b", re.I)
_NICE = re.compile(
    r"\b(obrigad[oa]|valeu|brigad[oa]|perfeita|maravilh\w*|linda|lindinha|fofa|querida|incrivel|amo voce|te amo|"
    r"boa kira|muito bem|arrasou|genia|show de bola|minha princesa|meu amor|gosto de voce|desculpa|me desculpa|"
    r"perdao|voce e demais)\b",
    re.I,
)
# Pedido que NUNCA é recusado.
_NEVER_REFUSE = re.compile(
    r"\b(emergencia|urgente|socorro|ajuda|seguranca|alarme|despertador|lembrete|lembra|remedio|medico|hospital|"
    r"policia|bombeiro|samu|190|192|193|incendio|fogo|vazamento|gas|bloque\w*|tranca\w*|camera|ladrao|"
    r"cancela|para|pare|desliga o alarme|agora mesmo|rapido|importante|trabalho|reuniao|banco|pagamento)\b",
    re.I,
)
_REQUEST = re.compile(r"\b(abre|abrir|toca|tocar|coloca|poe|bota|fecha|fechar|liga|ligar|desliga|aumenta|abaixa|"
                      r"pesquisa|procura|mostra|manda|faz|faca|escreve|cria|pausa|pula|muda|troca)\b", re.I)


def fold(text: object) -> str:
    raw = unicodedata.normalize("NFKD", str(text or "")).encode("ascii", "ignore").decode("ascii")
    return " ".join(raw.lower().split())


def _step5(value: float) -> int:
    return int(round(value / 5.0) * 5)


class PersonalityMood:
    def __init__(self, path: Path = STATE_PATH, *, rng: random.Random | None = None, clock=time.time) -> None:
        self.path = path
        self.rng = rng or random.Random()
        self.clock = clock
        self.anger = 0.0
        self.affection = 0.0
        self.t = clock()
        self.refusal_until = 0.0  # janela em que ela pode recusar o próximo pedido simples
        self.last_refused = ""  # pedido recusado (se ele repetir, ela faz)
        self._mtime = -1.0
        self.reload()

    # ---------- estado ----------
    def reload(self) -> None:
        try:
            mtime = self.path.stat().st_mtime
        except OSError:
            return
        if mtime == self._mtime:
            return
        try:
            data = json.loads(self.path.read_text(encoding="utf-8"))
            self.anger = float(data.get("anger", 0.0))
            self.affection = float(data.get("affection", 0.0))
            self.t = float(data.get("t", self.clock()))
            self.refusal_until = float(data.get("refusal_until", 0.0))
            self.last_refused = str(data.get("last_refused", ""))
            self._mtime = mtime
        except (OSError, ValueError, TypeError):
            pass

    def save(self) -> None:
        payload = {
            "anger": round(self.anger, 4), "affection": round(self.affection, 4), "t": self.t,
            "refusal_until": self.refusal_until, "last_refused": self.last_refused,
            "offsets": self.offsets(decay=False),
        }
        try:
            self.path.parent.mkdir(parents=True, exist_ok=True)
            fd, tmp = tempfile.mkstemp(dir=self.path.parent, suffix=".tmp")
            with os.fdopen(fd, "w", encoding="utf-8") as fh:
                json.dump(payload, fh, ensure_ascii=False)
            os.replace(tmp, self.path)
            self._mtime = self.path.stat().st_mtime
        except OSError:
            pass

    def decay(self, now: float | None = None) -> None:
        now = self.clock() if now is None else now
        k = 0.5 ** max(0.0, (now - self.t) / HALF_LIFE_S)
        self.anger *= k
        self.affection *= k
        if self.anger < 0.02:
            self.anger = 0.0
        if self.affection < 0.02:
            self.affection = 0.0
        self.t = now

    def _clamp(self) -> None:
        self.anger = max(0.0, min(1.0, self.anger))
        self.affection = max(0.0, min(1.0, self.affection))

    # ---------- eventos ----------
    def on_user_text(self, text: str, now: float | None = None) -> str:
        """Atualiza o humor pela fala dele. Devolve 'rude' / 'annoyed' / 'nice' / ''."""
        self.reload()
        now = self.clock() if now is None else now
        self.decay(now)
        t = fold(text)
        kind = ""
        if _RUDE.search(t):
            self.anger += 0.3
            self.affection -= 0.25
            kind = "rude"
        elif _ANNOYED.search(t):
            self.anger += 0.15
            self.affection -= 0.1
            kind = "annoyed"
        elif _NICE.search(t):
            self.affection += 0.25
            self.anger -= 0.2
            kind = "nice"
        self._clamp()
        self._update_refusal(t, now)
        self.save()
        return kind

    def _update_refusal(self, t: str, now: float) -> None:
        if self.last_refused and _similar(t, self.last_refused):
            # Insistiu: agora ela faz (e a birra acaba por enquanto).
            self.refusal_until = 0.0
            self.last_refused = ""
            return
        if self.refusal_until > now and is_refusable_request(t):
            # Esta fala é o pedido que ela pode recusar: guarda para reconhecer a insistência.
            self.last_refused = t
            self.refusal_until = 0.0
            return
        if self.anger >= REFUSAL_MIN_ANGER and self.refusal_until <= now:
            if self.rng.random() < refusal_probability(self.anger):
                self.refusal_until = now + REFUSAL_WINDOW_S
                self.last_refused = ""

    # ---------- leitura ----------
    def offsets(self, *, decay: bool = True) -> dict[str, int]:
        if decay:
            self.reload()
            self.decay()
        out: dict[str, int] = {}
        for trait in set(ANGER_EFFECT) | set(AFFECTION_EFFECT):
            delta = _step5(ANGER_EFFECT.get(trait, 0) * self.anger + AFFECTION_EFFECT.get(trait, 0) * self.affection)
            if delta:
                out[trait] = delta
        return dict(sorted(out.items()))

    def refusal_armed(self, now: float | None = None) -> bool:
        now = self.clock() if now is None else now
        return self.refusal_until > now

    def snapshot(self) -> dict[str, Any]:
        offsets = self.offsets()
        return {"anger": round(self.anger, 2), "affection": round(self.affection, 2), "offsets": offsets,
                "refusal_armed": self.refusal_armed()}


def refusal_probability(anger: float) -> float:
    """0 abaixo do limite; até ~35% com irritação máxima."""
    if anger < REFUSAL_MIN_ANGER:
        return 0.0
    return min(0.35, 0.1 + (anger - REFUSAL_MIN_ANGER) * 0.6)


def is_refusable_request(text: str) -> bool:
    t = fold(text)
    return bool(_REQUEST.search(t)) and not _NEVER_REFUSE.search(t)


def _similar(a: str, b: str) -> bool:
    wa, wb = set(fold(a).split()), set(fold(b).split())
    if not wa or not wb:
        return False
    return len(wa & wb) / max(1, min(len(wa), len(wb))) >= 0.5


def effective_traits(base: dict[str, Any], offsets: dict[str, int]) -> dict[str, int]:
    out: dict[str, int] = {}
    for key, value in (base or {}).items():
        if isinstance(value, (int, float)) and not isinstance(value, bool):
            out[key] = max(0, min(100, int(value) + int(offsets.get(key, 0))))
    return out


def mood_note(snapshot: dict[str, Any], base: dict[str, Any]) -> str:
    """Nota curta para a conversa viva (contexto da próxima resposta, nunca fala própria)."""
    offsets = snapshot.get("offsets") or {}
    if not offsets and not snapshot.get("refusal_armed"):
        return ("[Nota interna, não responda nem leia] Seu humor voltou ao normal: siga o seu jeito de "
                "sempre, sem o ajuste de humor de antes.")
    shown = ", ".join(f"{'mais' if v > 0 else 'menos'} {k.replace('_', ' ')}"
                      for k, v in sorted(offsets.items(), key=lambda kv: -abs(kv[1]))[:7])
    if snapshot.get("anger", 0) >= 0.5:
        why = f"você está bem irritada com o jeito que o {kira_user_name()} te tratou"
    elif snapshot.get("anger", 0) > 0.15:
        why = "você ficou meio irritada com ele"
    elif snapshot.get("affection", 0) > 0.15:
        why = "ele foi carinhoso e você amoleceu"
    else:
        why = "seu humor mudou um pouco"
    text = (f"[Nota interna, não responda, não leia e não comente] Humor do momento: {why}. Por enquanto "
            f"(volta sozinho ao normal): {shown or 'leve'}. Deixe isso aparecer no tom das próximas "
            "respostas, sem anunciar.")
    if snapshot.get("refusal_armed"):
        text += (" Você está de saco cheio: se o PRÓXIMO pedido dele for simples e não urgente, pode se negar uma vez, "
                 "curto e atrevido ('faz você', 'pede direito', 'agora não'). Se ele insistir ou repetir, faça na hora. "
                 "Segurança, emergência, alarme, lembrete, remédio, trabalho ou algo importante: faça SEMPRE.")
    return text


MOOD_STATE = PersonalityMood()


def current_offsets() -> dict[str, int]:
    try:
        return MOOD_STATE.offsets()
    except Exception:  # noqa: BLE001 - humor é extra
        return {}
