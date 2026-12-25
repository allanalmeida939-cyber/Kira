"""Ferramentas de voz: objetos 3D no lugar do orbe (services/modelo3d.py) e jogos com o usuário (services/jogos.py). 2026-12-24."""

from __future__ import annotations
from services.kira_user import kira_user_name  # instalador: nome escolhido pelo usuário

import httpx
from livekit.agents import function_tool

try:
    from runtime.media_tools import _post_local
except ImportError:  # pragma: no cover - execução como pacote agent.*
    from agent.runtime.media_tools import _post_local


class JogosToolsMixin:
    @function_tool(
        name="objeto_3d",
        description=(
            f"Constrói e mostra um OBJETO 3D na tela, no lugar do seu orbe (casa, prédio, praça, móvel, carro, qualquer coisa que o {kira_user_name()} descreva). "
            "acao: 'criar' (texto = a descrição COMPLETA, com tudo que ele falou: medidas, cômodos, paredes, janelas, portas, cores, estilo; nome = SÓ se for algo que existe de verdade, o nome para eu achar uma foto de "
            "referência: 'Glock 17', 'Fusca', 'Torre Eiffel'); "
            "'criar_da_tela' (recria em 3D o que está na tela do PC agora, ex. uma foto ou o Google Maps; texto = o que é para recriar); "
            "'alterar' (muda o que já existe: texto = a mudança, ex. 'põe uma janela na parede da esquerda'; nome vazio = o que está na tela); "
            "'mostrar' (nome; vazio = o último), 'esconder' (volta o orbe), 'desfazer' (volta a versão anterior), 'aproximar', 'afastar', "
            "'separar' (afasta as peças para ver uma por uma), 'juntar', 'girar' (liga/desliga o giro; ele também pode virar e dar zoom com o mouse), 'lista', 'parar'. Se ele só disser 'quero projetar uma casa', pergunte antes o essencial (tamanho, "
            "cômodos, estilo), uma ou duas perguntas. Construir leva de 5 a 40 segundos e a tela mostra as etapas: diga curto que começou e NÃO "
            "diga que ficou pronto; o fim chega sozinho como aviso. Para imagem/desenho 2D use as outras ferramentas."
        ),
    )
    async def objeto_3d(self, acao: str, texto: str = "", nome: str = "") -> str:
        try:
            r = await _post_local("/api/3d/acao", {"acao": acao, "texto": texto, "nome": nome}, read_timeout=15.0)
        except (httpx.HTTPError, TimeoutError):
            return "A parte 3D não respondeu agora."
        if not r.get("ok"):
            if r.get("erro") == "acabou_de_fazer":
                return f"Esse já está pronto na tela ({r.get('nome')}). Não construa de novo; só fale dele. Para mudar algo, use 'alterar'."
            return ("Ainda estou construindo o anterior; espere terminar ou use 'parar'." if r.get("erro") == "ja_criando" else f"Não deu: {r.get('erro')}.")
        a = str(acao).strip().lower()
        if a in ("criar", "criar_da_tela", "alterar"):
            return "Começou agora; as etapas aparecem na tela. Diga curto que está construindo; o fim chega sozinho."
        if a == "lista":
            return "Seus objetos 3D: " + (", ".join(r.get("modelos") or []) or "nenhum ainda") + "."
        return f"Pronto{': ' + str(r['nome']) if r.get('nome') else ''}."

    @function_tool(
        name="desenhar_olhando",
        description=(
            f"Você DESENHA À MÃO no Paint, na tela, copiando uma imagem de verdade: um rosto, uma foto, um bicho, um lugar, outro desenho. Use quando o {kira_user_name()} pedir para você desenhar/reproduzir algo. "
            "o_que = o que é ('Frida Kahlo', 'meu cachorro'); origem: 'internet' (você acha uma foto boa), 'tela' (copia o que está na tela do PC agora) ou 'arquivo' (foto dele; "
            "arquivo = nome ou caminho). Você estuda as partes, ensaia, pinta, compara com a original e aprende com o que errou. Leva vários minutos e usa o mouse do PC: "
            "avise isso curto ao começar e NÃO diga que ficou pronto; o fim chega sozinho como aviso. Para gerar imagem pronta por IA ou objeto 3D use as outras ferramentas."
        ),
    )
    async def desenhar_olhando(self, o_que: str, origem: str = "internet", arquivo: str = "") -> str:
        try:
            r = await _post_local("/api/vida/desenhar", {"o_que": o_que, "origem": origem, "arquivo": arquivo}, read_timeout=15.0)
        except (httpx.HTTPError, TimeoutError):
            return "A parte de desenho não respondeu agora."
        if r.get("ok"):
            return "Começou agora. Diga curto que vai estudar a imagem e pintar no Paint, que leva alguns minutos e que é melhor ele não mexer no mouse; o fim chega sozinho."
        if r.get("erro") == "acabou_de_fazer":
            return "Esse desenho acabou de ficar pronto. Não desenhe de novo; só fale dele."
        return f"Não deu: {r.get('erro')}."

    @function_tool(
        name="mostrar_desenho",
        description=(
            "Abre na tela um desenho que VOCÊ fez (gato siamês, gato persa, Frida...). Use sempre que pedirem para ver um desenho seu ou quando você quiser exibir um. "
            "qual = o que é ('gato siamês'); vazio só se não disseram qual (abre o mais novo). recall_image e show_images NÃO acham os seus desenhos."
        ),
    )
    async def mostrar_desenho(self, qual: str = "") -> str:
        try:
            r = await _post_local("/api/brain/ask", {"action": "mostrar", "text": str(qual or "")[:120]}, read_timeout=15.0)
        except (httpx.HTTPError, TimeoutError):
            return "A tela não respondeu agora."
        return str(r.get("summary") or "Não consegui abrir agora.")

    @function_tool(
        name="jogar_com_o_dono",
        description=(
            f"Joga COM o {kira_user_name()} num painel da tela: damas, xadrez, velha, stop (adedonha) ou erros (jogo dos 7 erros). acao: 'abrir' (jogo; nivel 1 fácil, "
            "2 médio, 3 difícil, 0 = como estava), 'revanche', 'dica' (marca um bom lance para ele e explica), 'estado' (placar e como está a partida; "
            "use antes de comentar), 'fechar'. Ele joga clicando; seus lances saem sozinhos, você não precisa mandar lance. Você tem gosto próprio: pode "
            "propor outro jogo, provocar, comemorar, pedir revanche, reclamar de perder. Se ele quiser APRENDER, explique as regras aos poucos, comece no "
            "nível 1 e use 'dica'. Damas aqui: comer é obrigatório, vale comer o maior número, e a dama anda quantas casas quiser."
        ),
    )
    async def jogar_com_o_dono(self, acao: str, jogo: str = "", nivel: int = 0) -> str:
        try:
            r = await _post_local("/api/jogos/acao", {"acao": str(acao).strip().lower(), "jogo": jogo, "nivel": int(nivel or 0)}, read_timeout=12.0)
        except (httpx.HTTPError, TimeoutError):
            return "Os jogos não responderam agora."
        if not r.get("ok"):
            return f"Não deu: {r.get('erro')}."
        if r.get("texto"):
            return str(r["texto"])
        if r.get("jogo"):
            return f"Abriu {r['jogo']} na tela. Quem começa: {r['quem_comeca']}. Placar: {r['placar']}. Nível {r['nivel']} de 3."
        return "Pronto."


__all__ = ["JogosToolsMixin"]
