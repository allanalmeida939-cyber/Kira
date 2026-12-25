"""Aprendizado da Kira sobre os apps (KiraSky). 2026-12-23.

A cada missão ela pode guardar uma LIÇÃO curta sobre o app em que está ("no Discord, o + de servidor fica no fim da
coluna da esquerda"; "no Canva, o botão Criar abre o editor"). Nas próximas missões, as lições daquele app entram no
contexto — assim ela não fica redescobrindo/refazendo às cegas. Guardado em runtime/missoes/aprendizado.json."""

from __future__ import annotations

import json
import threading
import time
from pathlib import Path

_ARQ = Path(__file__).resolve().parents[2] / "runtime" / "missoes" / "aprendizado.json"
_lock = threading.Lock()
_MAX_POR_APP = 25  # lições por app; as mais antigas saem


def _chave(app: str) -> str:
    return (app or "geral").strip().lower().replace(".exe", "") or "geral"


def _ler() -> dict:
    try:
        return json.loads(_ARQ.read_text(encoding="utf-8"))
    except (OSError, ValueError):
        return {}


def licoes(app: str, limite: int = 12) -> list[str]:
    """Lições guardadas sobre este app (as mais recentes primeiro)."""
    with _lock:
        itens = _ler().get(_chave(app)) or []
    return [i.get("txt", "") for i in reversed(itens)][:limite]


def guardar(app: str, licao: str) -> None:
    """Guarda uma lição curta sobre o app (ignora repetida/vazia)."""
    txt = " ".join(str(licao or "").split())[:200]
    if len(txt) < 6:
        return
    with _lock:
        dados = _ler()
        k = _chave(app)
        lista = dados.get(k) or []
        if any(i.get("txt", "").lower() == txt.lower() for i in lista):
            return
        lista.append({"txt": txt, "t": int(time.time())})
        dados[k] = lista[-_MAX_POR_APP:]
        try:
            _ARQ.parent.mkdir(parents=True, exist_ok=True)
            tmp = _ARQ.with_suffix(".tmp")
            tmp.write_text(json.dumps(dados, ensure_ascii=False), encoding="utf-8")
            tmp.replace(_ARQ)
        except OSError:
            pass


__all__ = ["licoes", "guardar"]
