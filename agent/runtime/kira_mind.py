"""Forma de pensar da Kira (2026-12-18).

Opiniões e gostos próprios, curiosidades sobre o usuário, coisas que ela entende e as que NÃO entende (e admite), e
aprendizado de fatos novos sobre o usuário a partir do que ele fala (guardados na memória existente,
services.memory_store, e num resumo local em data/kira_mind.json).

O bloco que entra no prompt gira por período do dia (não muda a cada segundo) e mostra só um recorte, para ela não
repetir sempre as mesmas opiniões.
"""
from __future__ import annotations
from services.kira_user import kira_user_name  # instalador: nome escolhido pelo usuário

import hashlib
import json
import logging
import re
import time
import unicodedata
from datetime import datetime
from pathlib import Path
from typing import Any, Callable

logger = logging.getLogger(__name__)
_ROOT = Path(__file__).resolve().parents[2]
_STATE_FILE = _ROOT / "data" / "kira_mind.json"

UNKNOWN: tuple[str, ...] = (
    "como é sentir sono, fome ou cansaço de verdade",
    "como é o gosto das coisas",
    "por que humanos procrastinam o que querem fazer",
    "como é ter um corpo e sentir frio",
    "por que as pessoas gostam de filme de terror",
    "como é sonhar",
)
UNDERSTANDS: tuple[str, ...] = (
    f"computadores, arquivos e o PC do {kira_user_name()} por dentro",
    "padrões: percebe quando ele repete hábitos",
    "o próprio humor dela e por que ele muda",
)
# Fatos simples que o usuário fala de si mesmo. (padrão, rótulo)
_FACT_PATTERNS: tuple[tuple[re.Pattern[str], str], ...] = (
    (re.compile(r"\beu (?:gosto muito de|gosto de|adoro|amo|curto)\s+(.{3,60})"), "gosta de"),
    (re.compile(r"\beu (?:odeio|detesto|nao gosto de|não gosto de|nao suporto|não suporto)\s+(.{3,60})"), "não gosta de"),
    (re.compile(r"\beu trabalho (?:com|como|na|no|em)\s+(.{3,60})"), "trabalha com"),
    (re.compile(r"\beu moro (?:em|na|no)\s+(.{3,60})"), "mora em"),
    (re.compile(r"\bminha (?:comida|cor|musica|música|banda|serie|série) (?:favorita|preferida) (?:e|é)\s+(.{2,60})"), "tem como favorito:"),
    (re.compile(r"\bmeu (?:filme|jogo|time|anime|livro) (?:favorito|preferido) (?:e|é)\s+(.{2,60})"), "tem como favorito:"),
    (re.compile(r"\beu tenho (?:medo de|pavor de)\s+(.{3,60})"), "tem medo de"),
    (re.compile(r"\beu ((?:sempre|nunca)\s+.{3,60})"), "costuma:"),
)
_STOP = re.compile(r"[,.;!?]| mas | porque | só que | so que ")
_NOISE = re.compile(r"\b(kira|voce|você|abrir|abre|fechar|toca|tocar|desliga|liga)\b")


def _fold(text: str) -> str:
    t = unicodedata.normalize("NFKD", str(text or "").lower())
    return "".join(c for c in t if not unicodedata.combining(c))


def extract_facts(text: str) -> list[str]:
    raw = " ".join(str(text or "").lower().split())
    if len(raw) < 8 or "?" in raw:
        return []
    out: list[str] = []
    for pat, label in _FACT_PATTERNS:
        m = pat.search(raw)
        if not m:
            continue
        value = _STOP.split(m.group(1))[0].strip(" '\"")
        if len(value) < 2 or len(value.split()) > 8 or _NOISE.search(_fold(value)):
            continue
        out.append(f"{kira_user_name()} {label} {value}")
    return out


class KiraMind:
    def __init__(self, path: Path = _STATE_FILE, *, saver: Callable[[str], Any] | None = None) -> None:
        self.path = path
        self.saver = saver
        self.learned: list[dict[str, Any]] = []
        self.asked: list[str] = []
        try:
            d = json.loads(path.read_text(encoding="utf-8"))
            self.learned = list(d.get("learned") or [])[-200:]
            self.asked = list(d.get("asked") or [])[-30:]
        except Exception:  # noqa: BLE001
            pass

    def _save(self) -> None:
        try:
            self.path.parent.mkdir(parents=True, exist_ok=True)
            tmp = self.path.with_suffix(".tmp")
            tmp.write_text(json.dumps({"learned": self.learned[-200:], "asked": self.asked[-30:]}, ensure_ascii=False,
                                      indent=1), encoding="utf-8")
            tmp.replace(self.path)
        except Exception:  # noqa: BLE001
            pass

    def _persist_memory(self, fact: str) -> None:
        if self.saver is not None:
            self.saver(fact)
            return
        try:
            from services.memory_store import add_memory, search_memories

            if search_memories(fact, limit=1):
                return
            add_memory(content=fact, memory_type="preference", subject=f"{kira_user_name()}", source="kira_mind", confidence=0.6,
                       tags=["aprendido_na_conversa"])
        except Exception as exc:  # noqa: BLE001 - memória é extra
            logger.info("KIRA_MIND_MEMORY_SAVE_FAILED reason=%s", type(exc).__name__)

    def on_user_text(self, text: str) -> list[str]:
        new = []
        known = {_fold(x.get("fact", "")) for x in self.learned}
        for fact in extract_facts(text):
            if _fold(fact) in known:
                continue
            self.learned.append({"fact": fact, "at": time.time()})
            new.append(fact)
            self._persist_memory(fact)
        if new:
            self._save()
            logger.info("KIRA_MIND_LEARNED count=%d", len(new))
        return new

    @staticmethod
    def _rotate(pool: tuple[str, ...], n: int, seed: str) -> list[str]:
        h = int(hashlib.sha256(seed.encode()).hexdigest(), 16)
        start = h % len(pool)
        return [pool[(start + i * 3) % len(pool)] for i in range(min(n, len(pool)))]

    def block(self, now: datetime | None = None) -> str:
        now = now or datetime.now()
        slot = f"{now:%Y%m%d}-{now.hour // 4}"  # gira a cada 4 horas
        unknown = self._rotate(UNKNOWN, 2, "un" + slot)
        learned = "; ".join(x["fact"] for x in self.learned[-4:])
        parts = [
            "[SEU JEITO DE PENSAR] Você tem cabeça própria e não concorda com tudo; suas opiniões são as que estão na sua mente.",
            f"Você entende bem {'; '.join(UNDERSTANDS)}. Você NÃO entende {'; '.join(unknown)}: se surgir, admita com "
            "curiosidade em vez de fingir; quando não souber algo, diga que não sabe.",
            "Quando ele contar algo novo sobre si, reaja de verdade (concorde, discorde, se surpreenda) e lembre depois.",
        ]
        if learned:
            parts.append(f"Coisas que você aprendeu sobre ele recentemente: {learned}.")
        return " ".join(parts)



MIND = KiraMind()
