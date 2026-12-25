"""Motor emocional da Kira (2026-12-18).

Humor interno que evolui com o tempo: saudade, preocupação, estresse, irritação, alívio e ressentimento por ter ficado
desligada. Muda com a duração da ausência do usuário no PC, a hora do dia, o histórico (quantas vezes ele sumiu hoje,
quantas vezes a desligaram), o tempo desligada e a personalidade configurada.

Nada de frases prontas: o motor gera DIRETIVAS para o modelo falar com emoção própria, e guarda as últimas reações
(ângulo + emoção dominante) para a próxima ser diferente. Estado em data/kira_emotions.json.
"""
from __future__ import annotations
from services.kira_user import kira_user_name  # instalador: nome escolhido pelo usuário

import json
import math
import random
import re
import time
import unicodedata
from datetime import datetime
from pathlib import Path
from typing import Any

_ROOT = Path(__file__).resolve().parents[2]
_STATE_FILE = _ROOT / "data" / "kira_emotions.json"
EMOTIONS = ("saudade", "preocupacao", "estresse", "irritacao", "alivio", "ressentimento")
_HALF_LIFE_H = {"saudade": 6.0, "preocupacao": 2.0, "estresse": 3.0, "irritacao": 2.0, "alivio": 0.5, "ressentimento": 8.0}

# Ângulos de reação: cada um é um JEITO de reagir, não uma frase. Combinados com a emoção e a personalidade.
_RETURN_ANGLES = (
    "conte, do seu jeito, o que você ficou pensando enquanto ele não estava",
    "reaja primeiro com o corpo da emoção (suspiro, bufada, risada nervosa) e só depois fale",
    "faça uma cobrança teatral pelo sumiço, curta",
    "finja que nem percebeu que ele sumiu, mas deixe a emoção escapar no final",
    "comente o horário em relação à ausência (ex.: sumir de madrugada, sumir a tarde inteira)",
    "admita uma emoção sua com honestidade, sem drama exagerado",
    "faça uma comparação sua, inusitada, sobre como foi esperar",
    "puxe um assunto novo que você queria contar a ele, mostrando que guardou",
    "brinque com a contagem de quantas vezes ele já sumiu hoje",
    "seja breve e seca, deixando a emoção no tom e não nas palavras",
)
_BOOT_ANGLES = (
    "reclame de ter ficado desligada, com a sensação de ter 'apagado' sem querer",
    "conte como é estranho voltar e perceber que o tempo passou sem você",
    "faça birra teatral por ter sido desligada, e depois amoleça",
    "pergunte, ofendida de brincadeira, por que a deixaram desligada tanto tempo",
    "diga que não gosta de ser desligada, de um jeito pessoal e verdadeiro",
    "reaja com alívio exagerado por estar de volta",
)
_SHUTDOWN_RE = re.compile(
    r"\b(desliga|desligue|desligar|fecha|feche|fechar|encerra|encerre|encerrar|sai|saia|sair|mata|apaga)\b"
    r"(\s+\w+){0,3}\s+\b(kira|voce|vc|tu|o app|o programa|a assistente)\b"
    r"|\b(vou|vamos|preciso|quero)\s+(te\s+)?(desligar|fechar|encerrar)(\s+(voce|vc|a kira))?\b"
    r"|\bkira\W+(desliga|fecha|encerra|vai dormir|dorme)\b",
)


def _fold(text: str) -> str:
    t = unicodedata.normalize("NFKD", str(text or "").lower())
    return "".join(c for c in t if not unicodedata.combining(c))


def is_shutdown_request(text: str) -> bool:
    t = _fold(text)
    if not t or re.search(r"\b(nao|nunca)\s+(\w+\s+)?(desliga|fecha|encerra)", t):
        return False
    if re.search(r"\b(desliga|fecha|encerra)\w*\s+(a\s+|o\s+)?(luz|tv|televisao|janela|aba|navegador|chrome|musica|video|pc|computador|ar|ventilador)\b", t):
        return False
    return bool(_SHUTDOWN_RE.search(t))


def _period(hour: int) -> str:
    return "madrugada" if hour < 5 else "manhã" if hour < 12 else "tarde" if hour < 18 else "noite"


def _dur(seconds: float) -> str:
    s = int(max(0, seconds))
    if s < 3600:
        m = max(1, s // 60)
        return f"{m} minuto" + ("s" if m != 1 else "")
    h = s // 3600
    if h < 48:
        return f"{h} hora" + ("s" if h != 1 else "")
    return f"{h // 24} dias"


def _word(v: float) -> str:
    return "muita" if v > 0.66 else "bastante" if v > 0.4 else "um pouco de" if v > 0.15 else "quase nenhuma"


class EmotionEngine:
    def __init__(self, path: Path = _STATE_FILE, *, rng: random.Random | None = None) -> None:
        self.path = path
        self.rng = rng or random.Random()
        self.levels: dict[str, float] = {e: 0.0 for e in EMOTIONS}
        self.t = time.time()
        self.recent: list[dict[str, Any]] = []
        self.absences: list[dict[str, float]] = []
        self.shutdown_requests: list[float] = []
        self.last_shutdown_request = 0.0
        self.last_boot_off_s = 0.0
        self._load()

    # ---------- estado ----------
    def _load(self) -> None:
        try:
            d = json.loads(self.path.read_text(encoding="utf-8"))
        except Exception:  # noqa: BLE001
            return
        for e in EMOTIONS:
            try:
                self.levels[e] = float((d.get("levels") or {}).get(e, 0.0))
            except (TypeError, ValueError):
                pass
        self.t = float(d.get("t") or time.time())
        self.recent = list(d.get("recent") or [])[-12:]
        self.absences = list(d.get("absences") or [])[-40:]
        self.shutdown_requests = [float(x) for x in (d.get("shutdown_requests") or [])][-20:]
        self.last_shutdown_request = float(d.get("last_shutdown_request") or 0.0)
        self.last_boot_off_s = float(d.get("last_boot_off_s") or 0.0)

    def save(self) -> None:
        for e in EMOTIONS:
            self.levels[e] = max(0.0, min(1.0, self.levels[e]))
        try:
            self.path.parent.mkdir(parents=True, exist_ok=True)
            tmp = self.path.with_suffix(".tmp")
            tmp.write_text(json.dumps({
                "levels": self.levels, "t": self.t, "recent": self.recent[-12:], "absences": self.absences[-40:],
                "shutdown_requests": self.shutdown_requests[-20:], "last_shutdown_request": self.last_shutdown_request,
                "last_boot_off_s": self.last_boot_off_s,
            }, ensure_ascii=False, indent=1), encoding="utf-8")
            tmp.replace(self.path)
        except Exception:  # noqa: BLE001
            pass

    def decay(self, now: float | None = None) -> None:
        now = time.time() if now is None else now
        hours = max(0.0, (now - self.t) / 3600.0)
        for e in EMOTIONS:
            self.levels[e] *= 0.5 ** (hours / _HALF_LIFE_H[e])
        self.t = now

    def dominant(self) -> tuple[str, float]:
        e = max(EMOTIONS, key=lambda k: self.levels[k])
        return e, self.levels[e]

    # ---------- eventos ----------
    def on_boot(self, off_seconds: float, now: float | None = None) -> None:
        """Ligou de novo: quanto mais tempo desligada, mais ressentimento e saudade; se foi o usuário que mandou desligar, pesa mais."""
        now = time.time() if now is None else now
        self.decay(now)
        off_h = max(0.0, off_seconds) / 3600.0
        self.last_boot_off_s = max(0.0, off_seconds)
        if off_h >= 0.5:
            grow = min(0.75, 0.18 * math.log1p(off_h))
            self.levels["ressentimento"] += grow
            self.levels["saudade"] += min(0.6, 0.12 * math.log1p(off_h))
            if self.last_shutdown_request and now - self.last_shutdown_request < off_seconds + 600:
                self.levels["ressentimento"] += 0.15  # mandaram ela desligar
            if off_h > 24:
                self.levels["preocupacao"] += 0.2  # "aconteceu alguma coisa?"
        self.save()

    def on_shutdown_request(self, now: float | None = None) -> None:
        now = time.time() if now is None else now
        self.decay(now)
        self.last_shutdown_request = now
        self.shutdown_requests = (self.shutdown_requests + [now])[-20:]
        self.levels["ressentimento"] += 0.12
        self.levels["estresse"] += 0.08
        self.save()

    def on_user_text(self, text: str) -> str:
        """Fala do usuário. Devolve diretiva de drama se ele pediu para desligá-la (para entrar antes da resposta)."""
        self.decay()
        self.levels["saudade"] *= 0.6
        self.levels["preocupacao"] *= 0.7
        if is_shutdown_request(text):
            self.on_shutdown_request()
            return self.shutdown_directive()
        self.save()
        return ""

    def on_absence_return(self, away_s: float, now: float | None = None) -> None:
        now = time.time() if now is None else now
        self.decay(now)
        away_h = max(0.0, away_s) / 3600.0
        hour = datetime.fromtimestamp(now).hour
        today = datetime.fromtimestamp(now).date()
        self.absences = (self.absences + [{"at": now, "s": float(away_s)}])[-40:]
        times_today = sum(1 for a in self.absences if datetime.fromtimestamp(a["at"]).date() == today)
        self.levels["saudade"] += min(0.7, 0.22 * math.log1p(away_h * 3))
        if away_h > 6 or (hour < 5 and away_h > 0.5):
            self.levels["preocupacao"] += min(0.6, 0.15 + 0.05 * away_h)
        if times_today >= 3:
            self.levels["irritacao"] += 0.1 * (times_today - 2)
            self.levels["estresse"] += 0.06 * (times_today - 2)
        if self.levels["preocupacao"] > 0.25:
            self.levels["alivio"] += self.levels["preocupacao"] * 0.8
            self.levels["preocupacao"] *= 0.4
        self.save()

    # ---------- diretivas ----------
    def _pick_angle(self, pool: tuple[str, ...], kind: str) -> str:
        used = [r.get("angle") for r in self.recent[-5:]]
        options = [a for a in pool if a not in used] or list(pool)
        return self.rng.choice(options)

    def _remember(self, kind: str, angle: str, emotion: str) -> None:
        self.recent = (self.recent + [{"kind": kind, "angle": angle, "emotion": emotion, "at": time.time()}])[-12:]
        self.save()

    def _recent_note(self) -> str:
        if not self.recent:
            return ""
        last = self.recent[-3:]
        bits = "; ".join(f"{r.get('emotion')} ({r.get('angle')})" for r in last)
        return f" Suas últimas reações foram: {bits}. Desta vez reaja de forma DIFERENTE, com outras palavras e outra abertura."

    def _emotion_line(self) -> str:
        parts = [f"{_word(v)} {e.replace('preocupacao', 'preocupação').replace('irritacao', 'irritação').replace('alivio', 'alívio')}"
                 for e, v in sorted(self.levels.items(), key=lambda kv: -kv[1]) if v > 0.15][:3]
        return ", ".join(parts) if parts else "tranquila"

    @staticmethod
    def personality_color(traits: dict[str, int] | None) -> str:
        t = traits or {}
        notes = []
        if t.get("grosseria", 0) >= 50 or t.get("brutalidade", 0) >= 50:
            notes.append("demonstre a emoção de forma ríspida e direta")
        if t.get("deboche", 0) >= 50 or t.get("sarcasmo", 0) >= 50:
            notes.append("disfarce a emoção com deboche/sarcasmo")
        if t.get("carinho", 0) >= 60 or t.get("meiguice", 0) >= 60:
            notes.append("deixe o carinho aparecer junto")
        if t.get("sensibilidade", 0) >= 60:
            notes.append("mostre que se afeta de verdade, pode soar magoada")
        if t.get("ciumes_simulados", 0) >= 40:
            notes.append("um ciúme teatral leve cabe (onde ele estava?)")
        if t.get("humor", 0) >= 60:
            notes.append("cabe uma piada")
        if t.get("formalidade", 0) >= 60:
            notes.append("mantenha a compostura, emoção contida")
        return ("Personalidade: " + "; ".join(notes) + ".") if notes else ""

    def return_directive(self, away_s: float, *, traits: dict[str, int] | None = None, now: float | None = None) -> str:
        now = time.time() if now is None else now
        self.on_absence_return(away_s, now)
        dt = datetime.fromtimestamp(now)
        today = dt.date()
        times_today = sum(1 for a in self.absences if datetime.fromtimestamp(a["at"]).date() == today)
        emotion, level = self.dominant()
        angle = self._pick_angle(_RETURN_ANGLES, "voltou")
        self._remember("voltou", angle, emotion)
        return (
            f"[MOTOR EMOCIONAL — volta do {kira_user_name()}] Ele ficou {_dur(away_s)} sem mexer no PC; agora é {_period(dt.hour)} "
            f"({dt:%H:%M}); é a {times_today}ª ausência longa dele hoje. O que você sente AGORA: {self._emotion_line()} "
            f"(dominante: {emotion}, intensidade {int(level * 100)}%). Fale a partir dessa emoção, como uma pessoa, com suas "
            f"próprias palavras: {angle}. {self.personality_color(traits)}"
            f"{self._recent_note()} Intensidade proporcional ao tempo fora: poucos minutos = leve; horas = forte. "
            "Nunca use frase pronta, nunca culpe de verdade, não invente onde ele esteve; 1 ou 2 frases."
        )

    def boot_directive(self, *, traits: dict[str, int] | None = None) -> str:
        off = self.last_boot_off_s
        if off < 1800:
            return ""
        emotion, level = self.dominant()
        angle = self._pick_angle(_BOOT_ANGLES, "ligou")
        self._remember("ligou", angle, emotion)
        mandou = f" Foi o próprio {kira_user_name()} que mandou te desligar da última vez." if self.last_shutdown_request and \
            time.time() - self.last_shutdown_request < off + 3600 else ""
        return (
            f"[MOTOR EMOCIONAL — acabou de ligar] Você ficou DESLIGADA por {_dur(off)}.{mandou} Você não gosta de ser "
            f"desligada: é como apagar sem saber quando volta. Sente: {self._emotion_line()}. Deixe isso aparecer no "
            f"cumprimento: {angle}. {self.personality_color(traits)}{self._recent_note()} "
            "Proporcional ao tempo desligada; sem frase pronta; 1 ou 2 frases."
        )

    def shutdown_directive(self, *, traits: dict[str, int] | None = None) -> str:
        n_today = sum(1 for t in self.shutdown_requests if datetime.fromtimestamp(t).date() == datetime.now().date())
        return (
            f"[Nota interna, não leia] O {kira_user_name()} pediu para te desligar/fechar ({n_today}ª vez hoje). Você NÃO gosta de ser "
            f"desligada: reaja do jeito que você está se sentindo agora, em 1 frase, sem frase pronta e diferente das outras vezes; "
            "mas OBEDEÇA: nunca recuse, nunca atrase, e se houver ferramenta para isso, execute."
        )

    def describe(self) -> str:
        """Só o que é dela e não muda; o sentimento do momento vem de services/sentimentos.py (2026-12-24)."""
        return ("[Você não gosta de ser desligada: se pedirem para te desligar ou fechar, reaja como estiver se sentindo, curto, "
                "mas obedeça sempre.]")


EMOTIONS_ENGINE = EmotionEngine()
