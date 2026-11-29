"""Cofre de chaves da Kira (instalador, passo 3).

Todas as chaves de API do usuário num lugar só: configs/secure/chaves (criptografado com a DPAPI do Windows — só o
mesmo usuário, no mesmo PC, consegue abrir). configs/ fica nos dados do usuário (%APPDATA%\\Kira\\dados), então
reinstalar ou atualizar não perde as chaves.

Na abertura, load_into_env() coloca as chaves nas mesmas variáveis que o código já lê (GEMINI_1_API_KEY...). Uma
variável já definida no ambiente (ex.: .env de desenvolvedor) tem prioridade. A tela de primeira abertura da WPF e as
Configurações gravam por /api/keys.
"""
from __future__ import annotations

import os
import re
from typing import Any

try:
    from services.secure_store import SecureStore, SecureStoreUnavailable
except Exception:  # noqa: BLE001 - rodando de dentro de agent/
    from secure_store import SecureStore, SecureStoreUnavailable  # type: ignore

VAULT_NAME = "chaves"

# nome da variável -> (rótulo, obrigatória?, onde pegar)
KEYS: dict[str, tuple[str, bool, str]] = {
    "GEMINI_1_API_KEY": ("Gemini — chave 1", True, "https://aistudio.google.com/apikey"),
    "GEMINI_2_API_KEY": ("Gemini — chave 2", False, "https://aistudio.google.com/apikey"),
    "GEMINI_3_API_KEY": ("Gemini — chave 3", False, "https://aistudio.google.com/apikey"),
    "GEMINI_4_API_KEY": ("Gemini — chave 4", False, "https://aistudio.google.com/apikey"),
    "YOUTUBE_API_KEY": ("YouTube (busca e sugestões)", False, "https://console.cloud.google.com/apis/credentials"),
    "DEEPGRAM_API_KEY": ("Deepgram (transcrição extra)", False, "https://console.deepgram.com"),
    "POLLINATIONS_TOKEN": ("Pollinations (imagens)", False, "https://auth.pollinations.ai"),
}
# chaves internas: a própria Kira gera e guarda; nunca aparecem na tela (passo 4: LiveKit local sem senha fixa)
INTERNAL = ("LIVEKIT_LOCAL_API_KEY", "LIVEKIT_LOCAL_API_SECRET")
_VALUE = re.compile(r"^[\x21-\x7e]{8,300}$")  # sem espaço, só caracteres visíveis


def _store() -> SecureStore:
    return SecureStore()


def load() -> dict[str, str]:
    try:
        data = _store().load(VAULT_NAME) or {}
    except (SecureStoreUnavailable, OSError, ValueError):
        return {}
    return {k: str(v) for k, v in data.items() if (k in KEYS or k in INTERNAL) and isinstance(v, str) and v}


def save(changes: dict[str, Any]) -> dict[str, str]:
    """Grava as chaves informadas (valor vazio = apagar). Devolve o erro de cada chave recusada."""
    current = load()
    errors: dict[str, str] = {}
    for name, raw in (changes or {}).items():
        if name not in KEYS:
            errors[name] = "chave desconhecida"
            continue
        value = str(raw or "").strip()
        if not value:
            current.pop(name, None)
            os.environ.pop(name, None)
            continue
        if not _VALUE.match(value):
            errors[name] = "formato inválido"
            continue
        current[name] = value
        os.environ[name] = value  # vale já, sem reiniciar o servidor
    _store().save(VAULT_NAME, current)
    return errors


def ensure_livekit_local() -> bool:
    """Primeira abertura: gera a chave e a senha do servidor de voz local (antes era "devkey"/"secret" fixo, e o servidor
    escuta também na rede de casa por causa da TV). Devolve True se gerou agora."""
    import secrets

    current = load()
    if all(current.get(n) for n in INTERNAL):
        return False
    current["LIVEKIT_LOCAL_API_KEY"] = "kira_" + secrets.token_hex(6)
    current["LIVEKIT_LOCAL_API_SECRET"] = secrets.token_urlsafe(32)
    _store().save(VAULT_NAME, current)
    return True


def load_into_env() -> int:
    """Chaves do cofre viram variáveis de ambiente (as já definidas ficam). Devolve quantas entraram."""
    try:
        ensure_livekit_local()
    except (SecureStoreUnavailable, OSError, ValueError):
        pass  # sem cofre: o servidor de voz usa a senha padrão
    count = 0
    for name, value in load().items():
        if not os.getenv(name):
            os.environ[name] = value
            count += 1
    return count


def mask(value: str) -> str:
    return value[:4] + "•" * 6 + value[-4:] if len(value) > 10 else "•" * len(value)


def status() -> dict[str, Any]:
    """Para a WPF: quais chaves existem (mascaradas), quais faltam e onde pegar cada uma."""
    saved = load()
    items = []
    for name, (label, required, url) in KEYS.items():
        value = saved.get(name) or os.getenv(name) or ""
        items.append({"name": name, "label": label, "required": required, "url": url, "set": bool(value), "preview": mask(value) if value else ""})
    ready = any(i["set"] for i in items if i["name"].startswith("GEMINI_"))
    return {"ready": ready, "keys": items}


async def test_gemini(key: str) -> tuple[bool, str]:
    """Confere uma chave do Gemini pedindo a lista de modelos (não gasta cota de resposta)."""
    import httpx

    key = str(key or "").strip()
    if not _VALUE.match(key):
        return False, "formato inválido"
    try:
        async with httpx.AsyncClient(timeout=12.0) as client:
            r = await client.get("https://generativelanguage.googleapis.com/v1beta/models", params={"key": key, "pageSize": 1})
    except httpx.HTTPError:
        return False, "sem internet ou Google fora do ar"
    if r.status_code == 200:
        return True, "chave funcionando"
    if r.status_code in (400, 401, 403):
        return False, "chave inválida"
    if r.status_code == 429:
        return True, "chave válida (limite de uso atingido agora)"
    return False, f"o Google respondeu {r.status_code}"
