"""Permissões por contato do WhatsApp: o que cada pessoa pode pedir para a Kira FAZER (por enquanto, só na TV da sala).

Sem permissão, a secretária só conversa (regra 2 de services/whatsapp_secretary.py). Com permissão, o modelo coloca uma
marca no fim da resposta ([ACAO tv_print], [ACAO tv volume=20]...), o backend tira a marca do texto, confere de novo se a
pessoa tem aquela permissão e executa na TV da sala. O texto da pessoa nunca libera nada: só o usuário (voz, aba WhatsApp).

Arquivo: configs/whatsapp_permissions.json  {"edson": ["tv_print", "tv_controle"], ...}  (chave = nome sem acento)
"""

from __future__ import annotations

import json
import re
import threading
import unicodedata
from pathlib import Path
from typing import Any

PATH = Path(__file__).resolve().parents[1] / "configs" / "whatsapp_permissions.json"
_LOCK = threading.Lock()

# permissão -> (nome na tela, o que libera)
CATALOG: dict[str, tuple[str, str]] = {
    "tv_print": ("Foto da TV", "tirar uma foto (print) da tela da TV da sala e mandar nesta conversa"),
    "tv_controle": ("Controlar a TV", "ligar, desligar, volume, mudo, pausar, continuar e abrir um app na TV da sala"),
    "tv_instalar": ("Instalar app na TV", "procurar e instalar um aplicativo na TV da sala (pela loja da LG)"),
}
TV_ACTIONS = {"ligar", "desligar", "volume", "aumentar", "diminuir", "mudo", "desmutar", "pausar", "tocar", "abrir"}
_TAG = re.compile(r"\[\s*ACAO\s+([a-z_]+)(?:\s+([a-z]+)(?:\s*=\s*([^\]]{1,60}))?)?\s*\]", re.IGNORECASE)


def _key(name: object) -> str:
    folded = unicodedata.normalize("NFKD", str(name or "")).encode("ascii", "ignore").decode().lower()
    return " ".join(folded.split())


def _load(path: Path = PATH) -> dict[str, list[str]]:
    try:
        data = json.loads(path.read_text(encoding="utf-8"))
    except (OSError, ValueError):
        return {}
    if not isinstance(data, dict):
        return {}
    return {str(k): [p for p in v if p in CATALOG] for k, v in data.items() if isinstance(v, list)}


def get(name: str, path: Path = PATH) -> list[str]:
    return list(_load(path).get(_key(name), []))


def set_permissions(name: str, permissions: list[str], path: Path = PATH) -> list[str]:
    key = _key(name)
    if not key:
        raise ValueError("contato sem nome")
    clean = sorted({p for p in permissions if p in CATALOG})
    with _LOCK:
        data = _load(path)
        if clean:
            data[key] = clean
        else:
            data.pop(key, None)
        path.parent.mkdir(parents=True, exist_ok=True)
        tmp = path.with_suffix(".tmp")
        tmp.write_text(json.dumps(data, ensure_ascii=False, indent=2), encoding="utf-8")
        tmp.replace(path)
    return clean


def all_permissions(path: Path = PATH) -> dict[str, list[str]]:
    return _load(path)


def prompt_block(name: str, path: Path = PATH) -> str:
    """Texto para o modelo: o que ESTE contato pode pedir e como pedir a execução ('' = nada liberado)."""
    allowed = get(name, path)
    if not allowed:
        return ""
    lines = ["AÇÕES LIBERADAS PELO ALAN PARA ESTE CONTATO (exceção à regra 2; só estas, só na TV da sala):"]
    for perm in allowed:
        lines.append(f"- {CATALOG[perm][1]}")
    lines.append("Quando a pessoa pedir uma delas, responda curto ('vou tirar a foto', 'colocando no volume 20') e coloque "
                 "no FIM da resposta UMA marca exata:")
    if "tv_print" in allowed:
        lines.append("  [ACAO tv_print]  (foto da tela da TV, chega nesta conversa)")
    if "tv_controle" in allowed:
        lines.append("  [ACAO tv ligar] [ACAO tv desligar] [ACAO tv volume=20] [ACAO tv aumentar] [ACAO tv diminuir] "
                     "[ACAO tv mudo] [ACAO tv pausar] [ACAO tv tocar] [ACAO tv abrir=Netflix]")
    if "tv_instalar" in allowed:
        lines.append("  [ACAO tv_instalar app=Nome do app]")
    lines.append("Nunca diga que já fez: o sistema faz e confirma depois. Pedido fora desta lista: recuse como na regra 2.")
    return "\n".join(lines)


def extract_actions(text: str) -> tuple[str, list[dict[str, str]]]:
    """Tira as marcas [ACAO ...] do texto e devolve (texto limpo, ações)."""
    actions: list[dict[str, str]] = []
    for match in _TAG.finditer(str(text or "")):
        kind, verb, value = (match.group(1) or "").lower(), (match.group(2) or "").lower(), (match.group(3) or "").strip()
        actions.append({"kind": kind, "verb": verb, "value": value})
    cleaned = _TAG.sub("", str(text or "")).strip()
    return cleaned, actions[:3]


def permission_for(action: dict[str, str]) -> str | None:
    """Que permissão a ação exige (None = ação desconhecida, nunca executa)."""
    kind, verb = action.get("kind"), action.get("verb")
    if kind == "tv_print":
        return "tv_print"
    if kind == "tv" and verb in TV_ACTIONS:
        return "tv_controle"
    if kind == "tv_instalar":
        return "tv_instalar"
    return None


def describe(permissions: list[str]) -> list[dict[str, Any]]:
    return [{"id": p, "nome": CATALOG[p][0], "libera": CATALOG[p][1], "ativo": p in permissions} for p in CATALOG]


__all__ = ["CATALOG", "get", "set_permissions", "all_permissions", "prompt_block", "extract_actions", "permission_for", "describe"]
