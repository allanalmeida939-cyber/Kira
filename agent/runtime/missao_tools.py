"""Ferramentas das missões no PC (2026-12-22): a Kira vê a tela e age com mouse e teclado até terminar.

O trabalho pesado roda num processo próprio aberto pelo servidor (services/missao_api.py); daqui só se manda
começar, orientar, responder, parar e perguntar o estado. As falas de progresso chegam pelo missao_voice_loop."""

from __future__ import annotations
from services.kira_user import kira_user_name  # instalador: nome escolhido pelo usuário

import httpx
from livekit.agents import function_tool

try:
    from runtime.media_tools import _post_local
except ImportError:  # pragma: no cover - execução como pacote agent.*
    from agent.runtime.media_tools import _post_local

INDISPONIVEL = "O servidor não respondeu agora; tente de novo."


class MissaoToolsMixin:
    @function_tool(
        name="fazer_missao",
        description=(
            f"Faz uma TAREFA NO PC sozinha, controlando a tela, o mouse e o teclado do começo ao fim, enquanto o {kira_user_name()} "
            "assiste: abrir programas e sites, clicar, preencher, configurar, criar coisas. Ex.: 'cria um servidor no "
            "Discord sobre games', 'organiza minha área de trabalho', 'abre o Opera e acha o preço da RTX 4060', "
            "'escreve um texto no Word e salva na pasta Documentos', 'muda o papel de parede'. Use quando a tarefa "
            "precisa de várias etapas na tela e não há ferramenta própria (WhatsApp, música, lembretes etc. têm as "
            f"suas). objetivo: a missão COMPLETA em português, com tudo que o {kira_user_name()} pediu e o que ele espera no fim "
            "(você pode completar com ideias boas). Ela roda em segundo plano: confirme curto ('vou fazer, pode "
            "assistir; Esc duas vezes para') e continue conversando; o progresso e o fim chegam sozinhos."
        ),
    )
    async def fazer_missao(self, objetivo: str) -> str:
        try:
            r = await _post_local("/api/missao/iniciar", {"objetivo": str(objetivo or "")[:1500]}, read_timeout=8.0)
        except (httpx.HTTPError, TimeoutError):
            return INDISPONIVEL
        if r.get("ok"):
            return ("Missão começou no PC (processo próprio). Diga curto que já está fazendo e que Esc duas vezes para. "
                    "NÃO diga que terminou: o fim chega sozinho como aviso.")
        if r.get("erro") == "ja_tem_missao":
            return f"Já tem uma missão rodando: '{r.get('objetivo')}'. Ofereça orientar essa ou parar antes."
        return "Não consegui começar a missão (objetivo vazio?)."

    @function_tool(
        name="orientar_missao",
        description=(
            f"Manda uma ordem/ajuste do {kira_user_name()} para a MISSÃO que está rodando no PC, ou a resposta a uma pergunta/"
            "confirmação que a missão fez. Ex.: 'coloca também um canal de memes', 'usa o nome Galera do GTA', "
            f"'pode confirmar', 'não, cancela essa parte'. texto: a fala do {kira_user_name()}, clara e completa."
        ),
    )
    async def orientar_missao(self, texto: str) -> str:
        try:
            r = await _post_local("/api/missao/orientar", {"texto": str(texto or "")[:500]}, read_timeout=5.0)
        except (httpx.HTTPError, TimeoutError):
            return INDISPONIVEL
        if not r.get("ok"):
            return "Não tem missão rodando agora."
        return "Recado entregue à missão; ela segue com isso." if r.get("como") == "orientacoes" else "Resposta entregue; a missão continua."

    @function_tool(
        name="parar_missao",
        description="Para a missão no PC agora ('para', 'cancela a missão', 'chega', 'deixa que eu faço').",
    )
    async def parar_missao(self) -> str:
        try:
            r = await _post_local("/api/missao/parar", {}, read_timeout=5.0)
        except (httpx.HTTPError, TimeoutError):
            return INDISPONIVEL
        return "Mandei parar a missão." if r.get("ok") else "Não tem missão rodando."

    @function_tool(
        name="estado_missao",
        description="Diz como está a missão no PC (o que está fazendo, quantos passos, se terminou). Use para 'como tá?', 'já terminou?'.",
    )
    async def estado_missao(self) -> str:
        try:
            async with httpx.AsyncClient(timeout=4.0) as client:  # GET simples no servidor local
                import os
                port = os.getenv("KIRA_BACKEND_PORT") or "3000"
                resp = await client.get(f"http://127.0.0.1:{port}/api/missao/estado",
                                        headers={"X-Kira-Internal": str(os.getenv("KIRA_INTERNAL_TOKEN") or "")})
                r = resp.json()
        except (httpx.HTTPError, ValueError):
            return INDISPONIVEL
        m = r.get("missao")
        if not m:
            return "Nenhuma missão foi feita nesta sessão."
        if m.get("rodando"):
            extra = f" Esperando resposta: {m['pergunta']}" if m.get("pergunta") else ""
            return f"Rodando há {m.get('minutos')} min, passo {m.get('passos')}: {m.get('ultimo')}.{extra}"
        return f"Última missão terminou ({m.get('status')}): {m.get('resumo')}"


__all__ = ["MissaoToolsMixin"]
