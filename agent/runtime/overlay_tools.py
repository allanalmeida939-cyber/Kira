"""Mostrar por cima de tudo e apontar na tela (2026-11-22).

- mostrar_na_tela: com a janela da Kira escondida/minimizada, os painéis (imagens, história, briefing...) aparecem por cima
  de qualquer programa, no meio da tela, num painel no estilo "Painel 3D" do Radial do usuário.
- apontar_na_tela: a Kira acha uma coisa na tela dele (palavra, botão, rua no mapa) e desenha um contorno, círculo ou
  linha em cima, que some quando ele agradece (limpar_tela) ou sozinho depois de um tempo.
"""

from __future__ import annotations

import json

import httpx
from livekit.agents import function_tool

try:
    from runtime.media_tools import _post_local
except ImportError:  # pragma: no cover - execução como pacote agent.*
    from agent.runtime.media_tools import _post_local


class OverlayToolsMixin:
    @function_tool(
        name="avisar_whatsapp",
        description=(
            "Fica de olho no WhatsApp por ele: 'tô sem celular, me avisa se alguém mandar mensagem' (acao='ligar'); 'pode parar "
            "de avisar' (acao='desligar'); 'quem mandou mensagem?', 'o que fulano mandou?' (acao='ver': devolve as últimas que "
            "chegaram). Ligado, você avisa sozinha por voz, no sininho e no celular QUEM mandou (não leia a mensagem sem ele "
            "pedir). Quando ele perguntar o que foi: texto = leia; áudio = pergunte se pode ouvir e, se sim, use a ferramenta de "
            "ouvir áudio do WhatsApp; foto = descreva com a ferramenta de ver foto do WhatsApp; visualização única você não vê."
        ),
    )
    async def avisar_whatsapp(self, acao: str = "ligar") -> str:
        try:
            result = await _post_local("/api/whatsapp/avisar", {"acao": acao}, read_timeout=6.0)
        except (httpx.HTTPError, TimeoutError, ValueError):
            return "Não consegui falar com o WhatsApp agora."
        return json.dumps(result, ensure_ascii=False)[:1500]


    @function_tool(
        name="memoria",
        description=(
            "Memória de longo prazo de verdade. acao='guardar' quando ele pedir para lembrar/guardar algo ('lembra que meu "
            "carro é X', 'guarda que o nome do projeto é Y'): texto = a frase completa do que guardar. acao='consultar' "
            "('qual o nome que eu te falei?', 'o que você sabe sobre X?'): texto = a pergunta. Só diga que guardou se o "
            "retorno disser que salvou; para lembrar, use SEMPRE esta ferramenta antes de dizer que não sabe."
        ),
    )
    async def memoria(self, acao: str = "guardar", texto: str = "") -> str:
        import asyncio as _asyncio

        try:
            from core.memory_commands import handle_memory_command
        except ImportError:  # pragma: no cover
            from agent.core.memory_commands import handle_memory_command
        frase = " ".join(str(texto or "").split())
        if not frase:
            return "Diga o que guardar ou o que consultar."
        if acao.startswith("guard") and not frase.lower().startswith(("lembra", "guarda", "anota", "memoriza")):
            frase = "lembra que " + frase
        if acao.startswith("consult"):
            frase = "o que você lembra sobre " + frase.rstrip("?")
        try:
            result = await _asyncio.to_thread(handle_memory_command, frase, "voice")
        except Exception as exc:  # noqa: BLE001
            return f"Falhou ao acessar a memória: {type(exc).__name__}"
        if not getattr(result, "handled", False):
            return "Não consegui interpretar como memória; reformule com 'lembra que ...'."
        return f"{'SALVO' if getattr(result, 'action', '') in ('save', 'update', 'saved') or getattr(result, 'memory_id', None) else 'RESULTADO'}: {getattr(result, 'reply', '')}"[:600]


__all__ = ["OverlayToolsMixin"]
