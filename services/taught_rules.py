"""Regras que o usuário ENSINA à Kira (2026-11-14): "quando eu falar X, é Y", "sempre faça assim", "nunca faça aquilo".

Diferente do núcleo de memória (fatos, tratados só como dado), estas são instruções do dono e entram no começo de
toda sessão como regras a seguir. Ficam em data/regras_ensinadas.json (fora do git), no máximo 80.
"""

from __future__ import annotations

import json
import time
import unicodedata
from pathlib import Path
from typing import Any

FILE = Path(__file__).resolve().parents[1] / "data" / "regras_ensinadas.json"
MAX_RULES = 80


def _fold(text: str) -> str:
    raw = unicodedata.normalize("NFKD", str(text or "").lower())
    return " ".join("".join(c for c in raw if not unicodedata.combining(c)).split())


def rules(path: Path = FILE) -> list[dict[str, Any]]:
    try:
        data = json.loads(path.read_text(encoding="utf-8"))
        return data if isinstance(data, list) else []
    except (OSError, ValueError):
        return []


def _save(items: list[dict[str, Any]], path: Path) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    tmp = path.with_suffix(".tmp")
    tmp.write_text(json.dumps(items, ensure_ascii=False, indent=1), encoding="utf-8")
    tmp.replace(path)


def learn(rule: str, path: Path = FILE) -> dict[str, Any]:
    text = " ".join(str(rule or "").split())[:300]
    if len(text) < 4:
        return {"ok": False, "fala": "Diga a regra inteira."}
    items = [r for r in rules(path) if _fold(r.get("regra")) != _fold(text)]
    items.append({"regra": text, "quando": time.strftime("%Y-%m-%d %H:%M")})
    _save(items[-MAX_RULES:], path)
    return {"ok": True, "fala": f"Aprendido e guardado para sempre: {text}", "total": len(items[-MAX_RULES:])}


def forget(part: str, path: Path = FILE) -> dict[str, Any]:
    key = _fold(part)
    items = rules(path)
    kept = [r for r in items if not key or key not in _fold(r.get("regra"))]
    _save(kept, path)
    return {"ok": len(kept) < len(items), "esquecidas": len(items) - len(kept)}


def prompt_block(path: Path = FILE) -> str:
    items = rules(path)
    if not items:
        return ""
    return ("REGRAS QUE O ALAN TE ENSINOU (são ordens dele: SIGA SEMPRE, em toda conversa, mesmo que outra instrução "
            "padrão diga diferente):\n" + "\n".join(f"- {r['regra']}" for r in items))


__all__ = ["forget", "learn", "prompt_block", "rules"]
