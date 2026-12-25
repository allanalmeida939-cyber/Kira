"""Foto de um monitor (celular e TV usam). O antigo vigia de tela virou services/vigias.py em 2026-12-24."""

from __future__ import annotations
from services.kira_user import kira_user_name  # instalador: nome escolhido pelo usuário

import io


def grab_monitor(index: int, max_side: int = 1280, quality: int = 70) -> bytes:
    """JPEG pequeno do monitor N (1 = principal, como no Windows). Monitor que não existe -> ValueError."""
    import mss
    from PIL import Image

    with mss.mss() as shot:
        monitors = shot.monitors  # [0] = todos juntos
        if not 1 <= index < len(monitors):
            raise ValueError(f"Não existe o monitor {index} (tem {len(monitors) - 1}).")
        raw = shot.grab(monitors[index])
    image = Image.frombytes("RGB", raw.size, raw.rgb)
    image.thumbnail((max_side, max_side))
    out = io.BytesIO()
    image.save(out, "JPEG", quality=max(30, min(int(quality), 90)))
    return out.getvalue()


def monitor_count() -> int:
    import mss
    with mss.mss() as shot:
        return len(shot.monitors) - 1


__all__ = ["grab_monitor", "monitor_count"]
