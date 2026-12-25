"""Ferramenta da forma da Kira na interface WPF (orbe de plasma <-> humanoide). 2026-12-22.

Não há temporizador nem sorteio: a troca acontece quando a Kira decide (pela conversa, pelo clima, pela vontade dela)
ou quando o usuário pede. O backend guarda a forma (services/kira_form.py) e a WPF transforma a cena."""

from __future__ import annotations
from services.kira_user import kira_user_name  # instalador: nome escolhido pelo usuário

import httpx
from livekit.agents import function_tool

try:
    from runtime.media_tools import _post_local
except ImportError:  # pragma: no cover - execução como pacote agent.*
    from agent.runtime.media_tools import _post_local


class FormToolsMixin:
    @function_tool(
        name="mudar_forma",
        description=(
            "Troca a SUA forma na tela do PC: 'humanoide' (seu corpo de luz, de mulher) ou 'orb' (o orbe de plasma). "
            f"Use quando o {kira_user_name()} pedir ('fica humana', 'vira orb', 'volta pro orbe', 'mostra seu corpo') E TAMBÉM por "
            f"vontade própria, quando fizer sentido para você: se empolgar, querer encarar o {kira_user_name()}, explicar algo com "
            "presença, provocar, ou querer ficar quieta e discreta como orb. Você escolhe o momento; não troque a toda "
            "hora nem em intervalos certos, e não anuncie a ferramenta: no máximo um comentário curto do seu jeito. "
            "forma: 'humanoide' ou 'orb'. motivo: poucas palavras sobre por que trocou."
        ),
    )
    async def mudar_forma(self, forma: str, motivo: str = "") -> str:
        try:
            result = await _post_local("/api/kira/forma", {"forma": str(forma or ""), "motivo": str(motivo or "")[:120]}, read_timeout=3.0)
        except (httpx.HTTPError, TimeoutError):
            return "A tela não respondeu agora; a forma não mudou."
        if not result.get("ok"):
            return "Forma inválida: use 'humanoide' ou 'orb'."
        if not result.get("mudou"):
            return f"Você já está como {result.get('forma')}."
        return f"Pronto: agora você está como {result.get('forma')} na tela do PC."


__all__ = ["FormToolsMixin"]
