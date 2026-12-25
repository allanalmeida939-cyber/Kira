"""Falas dos trabalhos de código da Kira (2026-11-16): "terminei o jogo", "vou mandar o APK", "vou reiniciar".

O servidor (services/coder_jobs.py) põe as falas em /api/coder/voice-pending; aqui a Kira fala cada uma quando a conversa
está livre e confirma em /api/coder/voice-ack/<id> (a confirmação dispara a ação: mandar o APK ou reiniciar).
"""

from __future__ import annotations

import asyncio
import logging
import os
from collections.abc import Awaitable, Callable
from typing import Any

log = logging.getLogger(__name__)


async def coder_voice_loop(*, speak: Callable[[str], Awaitable[Any]], is_idle: Callable[[], bool], base_url: str,
                           poll_seconds: float = 2.5, logger: logging.Logger | None = None,
                           pending_path: str = "/api/coder/voice-pending", ack_path: str = "/api/coder/voice-ack",
                           label: str = "CODER") -> None:
    """Também serve às missões no PC (2026-12-22): mesmos caminhos com /api/missao/..."""
    import httpx

    output = logger or log
    headers = {"X-Kira-Internal": str(os.getenv("KIRA_INTERNAL_TOKEN") or "")}
    async with httpx.AsyncClient(base_url=str(base_url).rstrip("/"), headers=headers, verify=False,
                                 timeout=httpx.Timeout(connect=0.5, read=3.0, write=1.0, pool=0.5)) as client:
        output.info("%s_VOICE_LOOP_STARTED", label)
        while True:
            await asyncio.sleep(poll_seconds)
            if not is_idle():
                continue
            try:
                response = await client.get(pending_path)
                items = response.json().get("items") or [] if response.status_code == 200 else []
            except (httpx.HTTPError, ValueError):
                continue
            for item in items:
                text = str(item.get("texto") or "").strip()
                if not text or not is_idle():
                    break
                try:  # 2026-12-22: o aviso conta trabalho JÁ confirmado: a trava "disse que fez sem ferramenta" não vale
                    try:
                        from core.realtime import mark_trusted_speech
                    except ImportError:
                        from agent.core.realtime import mark_trusted_speech
                    mark_trusted_speech(60.0)
                except Exception:  # noqa: BLE001
                    pass
                try:
                    # a trava de ferramentas depois do aviso (agent/core/realtime.py) impede "refazer"; o texto vai limpo
                    delivered = await asyncio.wait_for(speak(text), timeout=40.0)
                except Exception as exc:  # noqa: BLE001
                    output.warning("%s_VOICE_SPEAK_FAILED reason=%s", label, type(exc).__name__)
                    delivered = False
                if delivered is False:  # horário de silêncio ou ocupada: tenta de novo em 1 min (não a cada 2,5 s)
                    await asyncio.sleep(60)
                    break
                try:
                    await client.post(f"{ack_path}/{item.get('id')}", json={})
                except httpx.HTTPError:
                    pass
                output.info("%s_VOICE_SPOKEN acao=%s", label, item.get("acao") or "-")
