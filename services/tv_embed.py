"""Música na TV: só vídeo que o YouTube deixa tocar fora do site (2026-11-16, teste simulado).

Clipe oficial (VEVO e afins) costuma proibir tocar embutido: na TV aparecia "Este vídeo não está disponível". Antes de
mandar para a TV, confere pelo oEmbed (401/403/404 = não deixa) e, se não deixar, procura outra versão da mesma música
que deixe (busca com videoEmbeddable=true).
"""

from __future__ import annotations

import logging
from collections.abc import Callable
from typing import Any

import httpx

logger = logging.getLogger("kira.app.tv_embed")


def embeddable(video_id: str, get: Callable[..., Any] | None = None) -> bool:
    url = "https://www.youtube.com/oembed"
    try:
        resp = (get or httpx.get)(url, params={"url": f"https://www.youtube.com/watch?v={video_id}", "format": "json"}, timeout=4.0)
    except httpx.HTTPError:
        return True  # sem internet para conferir: tenta assim mesmo
    return resp.status_code == 200


def pick(item: dict[str, Any], search: Callable[[str], list[dict[str, Any]]], check: Callable[[str], bool] = embeddable) -> dict[str, Any]:
    """Devolve o próprio item se tocar na TV; senão a primeira versão parecida que toque."""
    vid = str(item.get("videoId") or "")
    if not vid or check(vid):
        return item
    title = str(item.get("title") or "").strip()
    for query in (title, f"{title} letra", f"{title} áudio"):
        try:
            results = search(query) if query.strip() else []
        except Exception as exc:  # noqa: BLE001
            logger.info("TV_EMBED_SEARCH_FAILED reason=%s", type(exc).__name__)
            results = []
        for found in results[:5]:
            other = str(found.get("videoId") or found.get("id") or "")
            if other and other != vid and check(other):
                logger.info("TV_EMBED_TROCOU de=%s para=%s", vid, other)
                return {**item, **found, "videoId": other}
    logger.info("TV_EMBED_SEM_ALTERNATIVA video=%s", vid)
    return item
