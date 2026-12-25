"""Ações programadas (services/scheduled_actions.py) e avisos "me avisa quando" (services/vigias.py)."""

from __future__ import annotations
from services.kira_user import kira_user_name  # instalador: nome escolhido pelo usuário

import json

from livekit.agents import function_tool

try:
    from runtime.media_tools import _post_local
except ImportError:  # pragma: no cover - execução como pacote agent.*
    from agent.runtime.media_tools import _post_local


async def _call(path: str, payload: dict) -> str:
    try:
        result = await _post_local(path, payload, read_timeout=45.0)
    except Exception as exc:  # noqa: BLE001
        return json.dumps({"ok": False, "erro": f"backend indisponível ({type(exc).__name__})"}, ensure_ascii=False)
    return json.dumps(result, ensure_ascii=False)[:3000]


class ScheduledToolsMixin:
    @function_tool(
        name="acao_programada",
        description=(
            "Faz algo SOZINHA numa hora marcada (executa de verdade; lembrete comum só fala). Use para: 'daqui a 40 minutos "
            "desliga a TV' (tipo='casa', acao='desligar', alvo='TV da sala' ou vazio, valor se precisar, ex. volume); "
            "'daqui a 1 hora me manda uma notificação no celular: tirar a roupa do varal' (tipo='celular', texto); "
            "'daqui a 10 min manda pra Carla: tô chegando' / 'todo dia às 8h manda bom dia pra minha mãe' (tipo='whatsapp', "
            "alvo=contato, texto=a mensagem EXATA que vai, sem 'Kira:' a não ser que ele peça); 'todo dia às 21h me lembra "
            f"do remédio' (tipo='falar', texto='{kira_user_name()}, hora do remédio X', repetir='diario'). Quando: em_minutos (daqui a X; "
            "'meia hora'=30, '2 horas'=120) OU horario 'HH:MM' (próxima vez que for essa hora). repetir: 'nao', 'diario', "
            "'semanal' ou 'intervalo' (intervalo_min, ex. a cada 6 h = 360). lista='listar' mostra as programadas; "
            "lista='cancelar' com qual = id ou palavra ('TV', 'remédio', 'Carla', 'todas'). Só confirme com ok=true e "
            "diga quando vai acontecer (quando_texto). Na TV ela avisa por voz 1 minuto antes."
        ),
    )
    async def acao_programada(self, tipo: str = "", em_minutos: float = 0.0, horario: str = "", repetir: str = "nao",
                              intervalo_min: int = 0, alvo: str = "", texto: str = "", acao: str = "", valor: str = "",
                              lista: str = "criar", qual: str = "") -> str:
        return await _call("/api/acoes-programadas", {
            "acao_lista": lista, "qual": qual, "tipo": tipo, "em_minutos": em_minutos, "horario": horario, "repetir": repetir,
            "intervalo_min": intervalo_min, "alvo": alvo, "texto": texto, "acao": acao, "valor": valor})

    @function_tool(
        name="rotina",
        description=(
            "ROTINAS com condição: 'entre 20h e 23h, se o PC estiver parado e sem música tocando, toca lofi e manda pra "
            "Carla: cheguei'. Ela confere sozinha a cada 30 s e executa a sequência UMA vez por janela quando tudo bate. "
            "acao='criar' com nome curto, inicio e fim 'HH:MM' (pode virar a meia-noite; iguais = o dia todo), condicoes = "
            "texto separado por vírgula: 'pc_parado:15' (sem mexer há 15 min; padrão 10), 'musica', 'chamada' (microfone em "
            "uso por outro programa), 'celular' (usando a Kira pelo celular); prefixo 'sem_' ou 'nao_' inverte "
            "('sem_musica, nao_chamada'); vazio = sem condição. passos = lista JSON em ordem, cada um {tipo,...}: "
            "{'tipo':'musica','texto':'o que tocar'}, {'tipo':'whatsapp','alvo':contato,'texto':mensagem exata}, "
            "{'tipo':'falar','texto':...}, {'tipo':'celular','texto':notificação}, {'tipo':'casa','acao':'ligar','alvo':'TV'}, "
            "{'tipo':'programa','alvo':'spotify' ou caminho}, {'tipo':'esperar','valor':'segundos'}. "
            "acao='listar'; 'ligar'/'desligar' (pausar) ou 'apagar' com qual = nome ou id ('todas'); 'testar' roda os "
            "passos agora. Confirme só com ok=true, resumindo janela, condições e passos."
        ),
    )
    async def rotina(self, acao: str = "criar", nome: str = "", inicio: str = "", fim: str = "", condicoes: str = "",
                     passos: str = "", qual: str = "") -> str:
        return await _call("/api/rotinas", {"acao": acao, "nome": nome, "inicio": inicio, "fim": fim,
                                            "condicoes": condicoes, "passos": passos, "qual": qual})

    @function_tool(
        name="me_avisa_quando",
        description=(
            "Fica de olho em QUALQUER coisa do computador e avisa sozinha (voz + celular) quando acontecer ou der errado: 'me avisa "
            "quando o Claude Code terminar', 'quando esse download acabar', 'quando instalar', 'quando a Fulana responder no "
            "WhatsApp/Instagram', 'quando o jogo fechar', 'quando a renderização/o vídeo acabar', 'quando esse site voltar', 'quando a "
            "internet voltar', 'presta atenção nisso na tela'. Não é para hora marcada (isso é lembrete). pedido = as palavras DELE "
            "completas, com nomes, programa, projeto, site ou monitor que ele disse ou que você está vendo na tela (nunca só "
            "'isso'). depois = o que VOCÊ deve fazer no PC quando acontecer, se ele pediu ('quando baixar, instala'). "
            "whatsapp_para + mensagem se for para avisar outra pessoa. celular=false se ele quiser só voz. acao='listar' = no que você "
            "está de olho e como está cada coisa ('já terminou?', 'como tá o download?'); acao='parar' com qual = palavra (vazio = "
            "tudo). Confirme em uma frase curta só com ok=true, dizendo o que entendeu; se vier 'pergunta', pergunte isso. O aviso sai "
            "sozinho depois: não prometa nem invente que já aconteceu."
        ),
    )
    async def me_avisa_quando(self, pedido: str = "", acao: str = "avisar", qual: str = "", depois: str = "", celular: bool = True,
                              whatsapp_para: str = "", mensagem: str = "") -> str:
        return await _call("/api/vigias", {"acao": acao, "pedido": pedido, "qual": qual, "depois": depois, "celular": celular,
                                           "whatsapp_para": whatsapp_para, "mensagem": mensagem})


class InstagramWatchToolsMixin:
    @function_tool(
        name="vigiar_instagram",
        description=(
            f"Vigia SEGUIDORES e SEGUINDO de um perfil do Instagram (pelo Instagram do {kira_user_name()} logado no navegador da Kira): "
            "'fica de olho no @fulana', 'vigia quem a fulana segue'. A cada 10 minutos compara as listas e manda no "
            f"WhatsApp do {kira_user_name()} e no celular quem começou a seguir / quem o perfil começou a seguir. perfil = o @ (com ou "
            "sem @). acao: 'vigiar' (padrão), 'listar' (o que está sendo vigiado), 'parar', 'checar' (olha agora)."
        ),
    )
    async def vigiar_instagram(self, perfil: str = "", acao: str = "vigiar") -> str:
        return await _call("/api/instagram/vigiar", {"perfil": perfil, "acao": acao})


class ClaudeCodeToolsMixin:
    @function_tool(
        name="fazer_projeto",
        description=(
            "VOCÊ programa: use para QUALQUER pedido sobre código/projeto de programação no PC. ANTES de começar um trabalho "
            "NOVO que muda arquivos (projeto/editar/kira/apk), confirme em uma frase o que vai fazer e em qual projeto e espere o "
            "'sim' dele, a menos que ele tenha falado claramente COM VOCÊ ('Kira, conserta...'). Se ele parecer estar ditando "
            "ou falando com outra pessoa/outra IA, não faça nada. 'Projeto' só é de código "
            "quando é pasta/app/site/script/jogo no computador; projeto de vida, trabalho ou plano pessoal é conversa normal, "
            "sem esta ferramenta (na dúvida, pergunte). tipo='projeto': criar do zero ('cria um jogo de nave com .bat'); "
            "tipo='entender': olhar um projeto que já existe e explicar como funciona (não muda nada; 'tem um projeto na "
            "minha pasta Downloads, entende como funciona'); tipo='editar': mudar/consertar um projeto que já existe "
            "('conserta os erros', 'acrescenta tal coisa') — sem pasta continua no último projeto; tipo='kira': mudar ou "
            "consertar VOCÊ MESMA; tipo='apk': mudar o app do celular e gerar APK novo. pedido = um PROMPT completo, como um "
            "programador escreveria: objetivo, o que ele disse com as palavras dele, o que está errado/como deve ficar, "
            "exemplos que ele deu, o que conferir no fim. Quando ele NÃO disser como deve ficar, o projeto é SEU: escreva no pedido "
            "decisões com a sua personalidade e capricho (nada simples ou genérico): identidade visual própria (paleta "
            "com várias cores, fontes, ícones, fundo com profundidade), animações e efeitos ao passar o mouse e ao clicar, "
            "sons ou detalhes divertidos, um toque de humor seu (frases, easter egg, o nome/raposa da Kira), recursos extras "
            "úteis além do básico (ex.: calculadora com histórico, temas, atalhos, modo científico) e acabamento de produto. Pode usar as imagens da própria Kira (PNGs da raposa e do rosto em interface/assets/ui da sua própria pasta, copiando para o projeto) como ícone, logo ou mascote. Se ele descrever uma aparência própria ou disser para não usar coisas da Kira, siga só o que ele pediu, sem nada seu. pasta = nome, caminho ou só a pasta-base que ele disse "
            "('Downloads', 'área de trabalho'). nome = nome curto. print_tela=true quando ele falar da tela ('olha aqui', "
            "'tá assim na tela'); imagens = caminhos de imagens que ele mostrou. O trabalho às vezes PARA com uma dúvida e "
            "você pergunta a ele: quando ele responder, chame acao='responder' com resposta = o que ele disse. Depois de "
            "pronto, se ele pedir mais coisa no MESMO projeto ('agora muda também…'), acao='continuar' com resposta = o "
            "pedido (o trabalho lembra tudo o que já fez). Se a resposta vier com NÃO COMEÇOU/NÃO FEITO, diga isso e não "
            "diga que vai fazer. "
            "acao='zip' + contato: compacta o projeto em zip e manda no WhatsApp ('põe em zip e manda pro Pedro'; sem "
            "contato só compacta). acao='modelo' com modelo ('opus', 'sonnet', 'fable', 'haiku' ou vazio=padrão) e/ou nivel "
            "('low','medium','high','xhigh','max'): muda como você programa daqui pra frente. acao='abrir' + pasta: começar ou RETOMAR um projeto ('vamos mexer no Radial', 'vamos voltar a mexer no Radial'): ela lembra das sessões anteriores e conta o que foi feito; depois todos os pedidos de código continuam nele. acao='projetos': lista os projetos com memória. acao='mostrar': abre na tela o que você acabou de fazer ('me mostra', 'abre aí'). acao='status' (o que está rodando/esperando ou o último que acabou, com resultado ou erro), acao='trabalhos' (histórico dos últimos trabalhos e a fila), 'cancelar', "
            "'desfazer' (desfaz a última mudança em você). Roda em segundo plano com um painel no canto da tela: responda "
            "só 'vou fazer'/'vou dar uma olhada' e continue conversando; você mesma avisa quando terminar. NUNCA diga que "
            "outra IA ou o Claude está fazendo: é você."
        ),
    )
    async def fazer_projeto(self, pedido: str = "", tipo: str = "projeto", nome: str = "", acao: str = "fazer",
                            pasta: str = "", contato: str = "", modelo: str = "", nivel: str = "", resposta: str = "",
                            print_tela: bool = False, imagens: str = "") -> str:
        payload = {"pedido": pedido, "tipo": tipo, "nome": nome, "acao": acao, "pasta": pasta, "contato": contato, "nivel": nivel,
                   "resposta": resposta, "print_tela": print_tela, "imagens": imagens}
        if modelo or acao.startswith("modelo"):
            payload["modelo"] = modelo
        return await _call("/api/claude/tarefa", payload)


__all__ = ["ClaudeCodeToolsMixin", "InstagramWatchToolsMixin", "ScheduledToolsMixin"]
