"""Memória da Kira por contato do WhatsApp (2026-11-10).

Antes a conversa sumia depois de meia hora (e a cada reinício) e a Kira repetia "ele está trabalhando" a cada
mensagem. Aqui fica, por contato, em data/whatsapp_contatos.json (fora do git):
  - historico: as últimas trocas (com data), para ela lembrar como a conversa começou e o que já disse;
  - instrucoes: o que o usuário ensinou sobre o contato ("trate com mais carinho, é minha namorada") — vale sempre;
  - situacao: o último aviso sobre o usuário que ela deu a esse contato (para não repetir).
A chave é a mesma do services/contact_mood.key (últimos 8 dígitos), então jid e número salvo batem.
"""

from __future__ import annotations

import json
import re
import threading
import time
import unicodedata
from pathlib import Path
from typing import Any

PATH = Path(__file__).resolve().parents[1] / "data" / "whatsapp_contatos.json"
MAX_TURNS = 40
MAX_NOTES = 12
SITUATION_REPEAT_S = 3 * 3600  # o mesmo aviso ("está trabalhando") não é repetido ao contato por 3 h
_LOCK = threading.Lock()


def _key(contact: str) -> str:
    from services.contact_mood import key
    return key(contact)


def _fold(text: str) -> str:
    raw = unicodedata.normalize("NFKD", str(text or "").lower())
    return " ".join("".join(c for c in raw if not unicodedata.combining(c)).split())


def _load(path: Path) -> dict[str, Any]:
    try:
        data = json.loads(path.read_text(encoding="utf-8"))
        return data if isinstance(data, dict) else {}
    except (OSError, ValueError):
        return {}


def _save(path: Path, data: dict[str, Any]) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    tmp = path.with_suffix(".tmp")
    tmp.write_text(json.dumps(data, ensure_ascii=False, indent=1), encoding="utf-8")
    tmp.replace(path)


def get(contact: str, *, path: Path = PATH) -> dict[str, Any]:
    with _LOCK:
        return dict(_load(path).get(_key(contact)) or {})


def history(contact: str, *, path: Path = PATH) -> list[tuple[str, str, float]]:
    return [(str(t[0]), str(t[1]), float(t[2])) for t in get(contact, path=path).get("historico") or [] if len(t) == 3]


def add_turn(contact: str, name: str, incoming: str, reply: str, *, now: float | None = None, path: Path = PATH) -> None:
    at = now or time.time()
    with _LOCK:
        data = _load(path)
        item = data.setdefault(_key(contact), {})
        item["nome"] = name
        turns = item.setdefault("historico", [])
        turns.extend([["contato", incoming[:600], at], ["kira", reply[:700], at]])
        if not item.get("inicio"):
            item["inicio"] = turns[:2]  # como a conversa começou: fica para sempre
        del turns[:-MAX_TURNS]
        _save(path, data)


def note_situation(contact: str, situation: str, *, now: float | None = None, path: Path = PATH) -> None:
    with _LOCK:
        data = _load(path)
        data.setdefault(_key(contact), {})["situacao"] = {"texto": situation[:200], "em": now or time.time()}
        _save(path, data)


def _gist(text: object) -> str:
    """O aviso sem a hora ("agora são 13:56"): senão a cada minuto parecia um aviso novo."""
    return _fold(re.sub(r"agora s[aã]o \d{1,2}:\d{2};?", "", str(text or "")))


def situation_already_told(contact: str, situation: str, *, now: float | None = None, path: Path = PATH) -> bool:
    told = get(contact, path=path).get("situacao") or {}
    return bool(situation) and _gist(told.get("texto")) == _gist(situation) and \
        (now or time.time()) - float(told.get("em") or 0) < SITUATION_REPEAT_S


def find(name_or_number: str, *, path: Path = PATH) -> str | None:
    """Chave do contato pelo nome (como a Kira o conhece) ou número."""
    wanted = _fold(name_or_number)
    with _LOCK:
        data = _load(path)
    if _key(name_or_number) in data:
        return _key(name_or_number)
    for key, item in data.items():
        if wanted and (wanted == _fold(item.get("nome")) or wanted in _fold(item.get("nome")).split()):
            return key
    return None


def add_instruction(name_or_number: str, instruction: str, *, path: Path = PATH) -> dict[str, Any]:
    """O o usuário ensina como tratar o contato. Vale para todas as conversas com ele daqui pra frente."""
    text = " ".join(str(instruction or "").split())[:300]
    if not text:
        return {"ok": False, "error": "Diga como ela deve tratar o contato."}
    key = find(name_or_number, path=path)
    with _LOCK:
        data = _load(path)
        if key is None:  # ainda não conversou: guarda pelo nome e casa quando a pessoa escrever
            key = "nome:" + _fold(name_or_number)
            data.setdefault(key, {"nome": str(name_or_number)[:40]})
        notes = data[key].setdefault("instrucoes", [])
        if text not in notes:
            notes.append(text)
        del notes[:-MAX_NOTES]
        _save(path, data)
    return {"ok": True, "contato": data[key].get("nome") or name_or_number, "instrucoes": list(notes)}


def instructions(contact: str, name: str = "", *, path: Path = PATH) -> list[str]:
    with _LOCK:
        data = _load(path)
    notes = list((data.get(_key(contact)) or {}).get("instrucoes") or [])
    words = set(_fold(name).split())
    for k, item in data.items():  # ensinado antes da primeira conversa ("Carla" vale para "Carla Silva")
        if name and k.startswith("nome:") and (k[5:] == _fold(name) or k[5:] in words):
            notes += [n for n in item.get("instrucoes") or [] if n not in notes]
    return notes


def forget_instructions(name_or_number: str, *, path: Path = PATH) -> bool:
    key = find(name_or_number, path=path)
    with _LOCK:
        data = _load(path)
        for k in {key, "nome:" + _fold(name_or_number)} - {None}:
            if k in data:
                data[k].pop("instrucoes", None)
        _save(path, data)
    return key is not None


__all__ = ["add_instruction", "add_turn", "find", "forget_instructions", "get", "history", "instructions",
           "note_situation", "situation_already_told"]
