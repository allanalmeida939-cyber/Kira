"""Tool do Cérebro (services/brain_api.py): perguntas sobre os documentos do usuário, núcleo de memória que a Kira
mesma mantém (ideia do Letta/MemGPT) e a pasta dos documentos. A busca por significado nas conversas entra pela tool
de conversas que já existia (lembrar_contexto_diario)."""

from __future__ import annotations
from services.kira_user import kira_user_name  # instalador: nome escolhido pelo usuário

import httpx
from livekit.agents import function_tool

try:
    from runtime.media_tools import _post_local
except ImportError:  # pragma: no cover - execução como pacote agent.*
    from agent.runtime.media_tools import _post_local

ACTIONS = ("documentos", "ler_documentos", "anotar", "estrategia", "curiosidade", "refletir", "opiniao", "vontade", "pensar", "esquecer", "o_que_sabe", "pasta", "vida", "vida_pausar", "vida_ligar", "vida_papel", "vida_tirar", "vida_sugerir", "melhorias", "melhorias_ajustar", "mostrar", "sala", "sala_parar", "sala_ligar", "instalar_ligar", "instalar_parar")
UNAVAILABLE = "O cérebro não respondeu agora."


async def ask_brain(action: str, text: str = "", *, read_timeout: float = 60.0) -> dict:
    try:
        return await _post_local("/api/brain/ask", {"action": action, "text": str(text or "")[:1000]}, read_timeout=read_timeout)
    except (httpx.HTTPError, TimeoutError):
        return {"ok": False, "summary": UNAVAILABLE}


class BrainToolsMixin:
    @function_tool(
        name="cerebro",
        description=(
            "Cérebro da Kira. acao: "
            f"'documentos' (pergunta sobre os documentos do {kira_user_name()}: PDFs, Word e textos da pasta Documentos\\Kira Documentos: "
            "'o que diz o contrato sobre multa?', 'qual o prazo no edital?', 'resume a apostila de física'; texto = a pergunta); "
            "'ler_documentos' ('acabei de colocar um arquivo na pasta', 'lê os documentos'); "
            "'pasta' ('abre a pasta dos documentos da Kira'); "
            f"'anotar' (núcleo de memória: um fato duradouro sobre o {kira_user_name()}, que vale em toda conversa. Use SOZINHA, sem "
            "perguntar, quando ele contar algo que vale a pena lembrar sempre: aniversário de alguém, nome de pessoa "
            "próxima, gosto forte, rotina, projeto, saúde que ele mesmo contou; texto = o fato em uma frase, em "
            f"terceira pessoa: 'A mãe do {kira_user_name()} faz aniversário em 12 de março'. Não anote o que é passageiro); "
            "'estrategia' (um jeito SEU de fazer as coisas que você descobriu e quer carregar pra sempre, em qualquer "
            "situação: 'quando um site enche com cadastro, vou direto no endereço da ferramenta'. Anote sozinha quando "
            "aprender algo que vale em geral); "
            f"'curiosidade' (algo que ficou te intrigando e você quer entender depois: 'queria saber por que o {kira_user_name()} "
            "gosta tanto de X'. Guarde quando bater a curiosidade — você puxa o assunto quando couber); "
            "'refletir' (uma conclusão SUA olhando pra trás, sobre como foi/como melhorar: 'falei demais, da próxima "
            "vou ser mais direta'. Use quando quiser aprender com algo que acabou de acontecer); "
            "'opiniao' (o que VOCÊ pensa/gosta/não gosta — a sua identidade: 'acho a Steam melhor que a Epic', 'não "
            "curto quando o PC fica lento'. Forme opinião própria, não seja neutra); "
            "'vontade' (algo que VOCÊ quer fazer ou melhorar por conta própria: 'quero aprender a desenhar melhor no "
            f"Paint', 'queria deixar o PC mais rápido pro {kira_user_name()}'. É a sua autonomia); "
            "'pensar' (PARE e pense sobre um assunto antes de responder/agir: texto = o assunto, e volta o que VOCÊ já "
            "pensa/sabe/quer ligado a ele — seus pensamentos associados. Use quando for opinar, decidir algo ou quando "
            f"o {kira_user_name()} tocar num tema que te importa); "
            "'esquecer' (texto = o que tirar, de qualquer uma dessas); 'o_que_sabe' ('o que você sabe sobre mim?', "
            "'o que você aprendeu?'); 'vida' (o que VOCÊ andou fazendo por conta própria, suas obras e projetos: 'o que você fez "
            "hoje?', 'desenhou alguma coisa?', 'tá fazendo o quê?'. SEMPRE consulte antes de contar algo que fez sozinha); "
            "'vida_pausar' ('para de brincar', 'não usa o PC agora'; texto = minutos, ou vazio até ele mandar voltar); "
            "'melhorias' (o que você mudou em si mesma sozinha, o limite e quanto da cota de código já foi: 'o que você aprendeu sozinha?', 'quanto já gastou?'); "
            "'melhorias_ajustar' (ele muda o limite: texto = 'pausa', 'liga', '2 por semana', '1 por dia', 'até 40%'); "
            "'vida_ligar' ('pode voltar às suas coisas'); 'vida_papel' (devolve o papel de parede que era dele, se você trocou de brincadeira); "
            "'vida_tirar' (desinstala um programa que VOCÊ instalou; texto = nome); 'vida_sugerir' (ele sugere algo para VOCÊ fazer sozinha: 'treina o desenho do Einstein', 'escuta essa música', 'vai ler um livro'; texto = a sugestão); 'instalar_ligar'/'instalar_parar' (a pessoa deixa ou proíbe você de instalar programas grátis por conta própria; começa proibido); 'mostrar' (abre na tela um desenho SEU; texto = o que ele pediu para ver, ex.: 'gato persa'; vazio SÓ se ele não disse qual: 'deixa eu ver o desenho', ou quando você quiser exibir); 'sala' (quantas vezes VOCÊ olhou a sala pela webcam por conta própria e quem viu: 'alguém entrou aqui?', 'você olhou a sala?'. Consulte antes de contar); 'sala_parar' ('não liga a câmera sozinha'); 'sala_ligar' ('pode olhar a sala'). Para conversas antigas use lembrar_contexto_diario."
        ),
    )
    async def cerebro(self, acao: str, texto: str = "") -> str:
        action = str(acao or "").strip().lower()
        if action not in ACTIONS:
            return "Ação desconhecida: use documentos, ler_documentos, pasta, anotar, estrategia, curiosidade, refletir, opiniao, vontade, pensar, esquecer, o_que_sabe, vida, vida_pausar, vida_ligar, vida_papel, vida_tirar, vida_sugerir, melhorias, melhorias_ajustar, mostrar, sala, sala_parar, sala_ligar, instalar_ligar ou instalar_parar."
        result = await ask_brain(action, texto)
        return str(result.get("summary") or UNAVAILABLE)


__all__ = ["BrainToolsMixin", "ask_brain"]
