"""Nome do usuário da Kira (instalador, passo 5).

Antes o nome do dono estava escrito direto em ~400 textos (prompts, frases, WhatsApp). Agora todos chamam
kira_user_name(), que lê o perfil do usuário (agent/data/user_profile.json, campo "nome_preferido", gravado pela tela
de primeira abertura da WPF). Textos montados na hora pegam o nome novo na hora; constantes de módulo pegam na abertura.
"""
from __future__ import annotations

import json
import os
import time
from pathlib import Path

PROFILE_PATH = Path(__file__).resolve().parents[1] / "agent" / "data" / "user_profile.json"
DEFAULT_NAME = "Usuário"
_cache: tuple[float, str] = (0.0, "")


def kira_user_name() -> str:
    """Como a Kira chama o usuário. Relê o perfil no máximo a cada 5 s (é chamado em muitos textos)."""
    global _cache
    now = time.monotonic()
    if _cache[1] and now - _cache[0] < 5.0:
        return _cache[1]
    name = os.getenv("KIRA_USER_NAME", "").strip()
    if not name:
        try:
            data = json.loads(PROFILE_PATH.read_text(encoding="utf-8"))
            name = str(data.get("nome_preferido") or data.get("nome_completo") or "").strip().split("\n")[0][:40]
        except (OSError, ValueError, AttributeError):
            name = ""
    _cache = (now, name or DEFAULT_NAME)
    return _cache[1]


__all__ = ["DEFAULT_NAME", "kira_user_name"]
