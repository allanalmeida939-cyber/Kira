"""Cancela das imagens (2026-11-22, pedido do usuário): antes de a Kira mostrar fotos, um "robô" olha cada miniatura e tira
as que não têm nada a ver com o assunto (ex.: "gatos fofos" trazia Animal Planet; "Torre Eiffel" trazia uma flor).

Rápido para não atrasar a fala: miniaturas pequenas baixadas em paralelo (3 s), UMA pergunta ao Gemini com todas juntas
(sem "pensar", 8 s). Se algo falhar, mostra as imagens como vieram (nunca trava a história).
"""

from __future__ import annotations

import asyncio
import json
import logging
import re
from typing import Any

import httpx

logger = logging.getLogger("kira.app.image_gate")

MODEL = "gemini-2.5-flash-lite"
THUMB_TIMEOUT_S = 3.0
LAST_EN: dict[str, str] = {}  # assunto -> busca em inglês sugerida pela cancela (para tentar de novo quando sobra pouco)


def english_query(topic: str) -> str:
    return LAST_EN.get(" ".join(str(topic or "").split())[:160].lower(), "")
JUDGE_TIMEOUT_S = 10.0  # o Gemini não aceita menos de 10 s


def _small(url: str) -> str:
    """Miniatura de 330 px no Commons (só tamanhos padrão como 250/330/500 são aceitos; 240 dava erro 400)."""
    return re.sub(r"/(\d{2,4})px-", "/330px-", url) if "/thumb/" in url else url


async def _fetch(client: httpx.AsyncClient, url: str) -> bytes | None:
    try:
        r = await client.get(_small(url))
        if r.status_code == 200 and r.headers.get("content-type", "").startswith("image/") and len(r.content) < 2_500_000:
            return r.content
    except Exception:  # noqa: BLE001
        return None
    return None


def _judge_sync(topic: str, thumbs: list[tuple[int, bytes, str]]) -> list[int] | None:
    from google import genai
    from google.genai import types

    try:
        from agent.gemini_key_manager import activate_current_gemini_api_key
    except ImportError:  # rodando com agent/ no caminho (o processo da voz)
        from gemini_key_manager import activate_current_gemini_api_key

    key, _ = activate_current_gemini_api_key(logger_override=logger, reason="image_gate", key_type="text", update_env=False)
    client = genai.Client(api_key=key, http_options=types.HttpOptions(timeout=int(JUDGE_TIMEOUT_S * 1000)))
    parts: list[Any] = []
    for index, data, title in thumbs:
        mime = "image/png" if data[:4] == b"\x89PNG" else "image/jpeg"
        parts.append(f"Imagem {index} (arquivo: {title[:80]}):")
        parts.append(types.Part.from_bytes(data=data, mime_type=mime))
    parts.append(
        f"O assunto é: \"{topic}\". Para cada imagem acima, diga se ela mostra DE VERDADE o assunto (ou algo diretamente "
        "ligado a ele, que ajude quem ouve a história). Logotipo, flor/animal aleatório, outro lugar ou coisa sem relação = não. "
        "Responda SÓ JSON: {\"boas\": [números das imagens que servem], \"busca_en\": \"2 a 4 palavras em inglês para "
        "achar fotos boas desse assunto no Wikimedia Commons\"}"
    )
    response = client.models.generate_content(
        model=MODEL, contents=parts, config=types.GenerateContentConfig(thinking_config=types.ThinkingConfig(thinking_budget=0))
    )
    text = (getattr(response, "text", "") or "").strip().strip("`")
    if text.lower().startswith("json"):
        text = text[4:]
    data = json.loads(text[text.find("{"): text.rfind("}") + 1])
    en = " ".join(str(data.get("busca_en") or "").split())[:60]
    if en:
        LAST_EN[topic.lower()] = en
    return [int(i) for i in data.get("boas", []) if str(i).lstrip("-").isdigit()]


async def filter_images(topic: str, images: list[dict[str, object]], *, transport: Any = None) -> list[dict[str, object]]:
    """Devolve só as imagens que têm a ver com o assunto (mantém a ordem). Falhou = devolve todas."""
    topic = " ".join(str(topic or "").split())[:160]
    if not topic or len(images) < 1:
        return images
    try:
        async with httpx.AsyncClient(timeout=THUMB_TIMEOUT_S, transport=transport, headers={"User-Agent": "Mozilla/5.0 KiraBot/1.0 (assistente pessoal; https://example.org)"}, follow_redirects=True) as client:
            raw = await asyncio.gather(*(_fetch(client, str(img.get("_raw") or "")) for img in images))
        thumbs = [(i, data, str(images[i].get("title") or "")) for i, data in enumerate(raw) if data]
        if not thumbs:
            logger.info("IMAGE_GATE_NO_THUMBS total=%d", len(images))
            return images
        good = await asyncio.wait_for(asyncio.to_thread(_judge_sync, topic, thumbs), JUDGE_TIMEOUT_S + 2)
    except Exception as exc:  # noqa: BLE001 - a cancela nunca trava a história
        logger.info("IMAGE_GATE_SKIPPED reason=%s", type(exc).__name__)
        return images
    if good is None:
        return images
    checked = {i for i, _, _ in thumbs}
    kept = [img for i, img in enumerate(images) if i in good or i not in checked]
    logger.info("IMAGE_GATE topic=%s total=%d boas=%d tiradas=%d", topic[:60], len(images), len(kept), len(images) - len(kept))
    return kept
