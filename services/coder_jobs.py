"""Trabalhos de código da Kira (2026-11-16, pedido do usuário).

"Kira, cria um jogo...", "arruma tal coisa em você", "faz um APK novo com isso": a Kira passa o pedido para o Claude Code
em segundo plano (`claude -p`, sem janela) e o usuário só vê a Kira trabalhando: uma telinha no canto da tela mostra, em
frases curtas e na primeira pessoa, o que está sendo feito. Ao terminar, a Kira avisa por voz (fila /api/coder/voice-pending,
falada pelo agente) e, conforme o tipo:
  projeto -> diz o que fez e onde ficou;
  apk     -> diz que vai mandar no WhatsApp e manda o APK na conversa do próprio o usuário;
  kira    -> diz que vai reiniciar, reinicia, volta com a sessão já iniciada e pede para ele dar uma olhada.
Na Kira (tipo "kira") a versão de antes fica guardada (git stash create): se a nova não abrir em 3 minutos, um vigia volta
para a anterior e reabre a Kira.
"""

from __future__ import annotations
from services.kira_user import kira_user_name  # instalador: nome escolhido pelo usuário

import json
import logging
import os
import re
import shutil
import subprocess
import threading
import time
import uuid
from collections.abc import Callable
from pathlib import Path
from typing import Any

from services import coder_kira as ck

logger = logging.getLogger("kira.app.coder")

ROOT = Path(__file__).resolve().parents[1]
DATA = ROOT / "data" / "coder_jobs"
AFTER_RESTART = ROOT / "data" / "coder_after_restart.json"
PROJECTS_MEMORY = ROOT / "data" / "coder_projects.json"  # 2026-11-22: memória de cada projeto (sessão + histórico)
PROJECTS = Path.home() / "Documents" / "Kira" / "Codigos"  # 2026-11-16: pasta padrão da Kira
APK_OUT = Path.home() / "Desktop" / "Kira.apk"
KINDS = ("projeto", "editar", "entender", "apk", "kira")
EFFORTS = ("low", "medium", "high", "xhigh", "max")
EFFORT_PT = {"low": "baixo", "medium": "médio", "high": "alto", "xhigh": "muito alto", "max": "máximo"}
# 2026-12-24: apelidos = sempre o mais novo de cada família. O padrão da conta (Fable) exige créditos e fazia tudo falhar.
MODELS = {"opus": "opus", "sonnet": "sonnet", "haiku": "haiku", "fable": "fable"}
RESERVAS = ("opus", "sonnet", "haiku")  # se o modelo escolhido não estiver liberado
CONFIG = ROOT / "data" / "coder_config.json"
SKIP_ZIP = {"node_modules", ".git", "venv", ".venv", "__pycache__", "dist", "build", ".gradle", ".idea"}
MAX_LINES = 400

KIRA_GUIDE = f"""Você está trabalhando no código da Kira (assistente de voz do {kira_user_name()}, em pt-BR), na pasta atual.
Antes de mexer, leia CLAUDE.md/README se existirem e procure o código certo com grep.
Peças principais: kira_app.py (servidor FastAPI + janelas pywebview/Qt, porta 3000), agent/ (agente de voz LiveKit +
Gemini; ferramentas em agent/runtime/*_tools.py com @function_tool), services/ (serviços do servidor), interface/ (telas
HTML/JS/CSS; index.html é a tela principal), whatsapp_bridge/ (Node/Baileys), android/ (app do celular).
O Python da Kira é agent\\venv\\Scripts\\python.exe. Testes: rode só os arquivos de teste relacionados, um por vez
(nunca a pasta inteira). NÃO reinicie a Kira, NÃO feche processos dela e NÃO faça commit: a Kira reinicia sozinha depois."""

APK_GUIDE = """O app Android da Kira fica em android/. Para gerar o APK:
1. Aumente versionCode (+1) e versionName (+0.1) em android/app/build.gradle.
2. Compile com Java 21 e o Gradle offline (PowerShell):
   $env:JAVA_HOME='C:\\Program Files\\Android\\openjdk\\jdk-21.0.8'; $env:GRADLE_USER_HOME='D:/KiraAndroid/gradle-home';
   D:/KiraAndroid/gradle-8.9/bin/gradle assembleRelease --offline   (rode na pasta android/)
   O APK sai em D:/KiraAndroid/build/app/outputs/apk/release/app-release.apk
3. Apague o APK velho da área de trabalho e copie o novo para %USERPROFILE%\\Desktop\\Kira.apk.
Se o build falhar, leia o erro, corrija e tente de novo."""

STYLE = f"""Regras de comunicação (importante):
- Escreva TODAS as mensagens em português do Brasil, curtas (uma frase), na primeira pessoa, como se você fosse a Kira:
  "Vou criar a tela do jogo", "Testando o placar", "Achei o problema no microfone". Antes de cada passo, diga o que vai fazer.
- A descrição (description) de cada comando que você roda também em português, curta ("Testando o programa").
- Nunca diga que é o Claude, Claude Code, IA da Anthropic ou que outra pessoa está fazendo.
- Trabalhe sozinho e decida o que for detalhe. SÓ pergunte quando a resposta do {kira_user_name()} muda de verdade o resultado (qual
  de duas coisas ele quer, algo que só ele sabe, algo arriscado). Para perguntar: pare, NÃO escreva RELATÓRIO nem RESUMO e
  termine com a linha "PERGUNTA: <uma pergunta curta e simples em pt-BR, como a Kira falaria>". A Kira pergunta para ele
  por voz e a resposta dele chega aqui como "RESPOSTA DO DONO:", e você continua de onde parou.
- Se houver imagens listadas abaixo, olhe cada uma com a ferramenta Read antes de começar.
- RESOLVA, não só avalie: quando ele aponta problemas num projeto, conserte no código do próprio projeto e teste. Se um
  ponto é pergunta/decisão (ex.: "dá pra usar tal serviço?", custo, lei), pesquise, responda no RELATÓRIO e implemente
  a parte de código que der; só use PERGUNTA se precisar de algo que só ele sabe (chave, conta, escolha entre opções).
- NUNCA crie arquivos de avaliação, relatório, LEIA-ME ou pastas novas para explicar: tudo o que ele precisa ler vai no
  RELATÓRIO (o painel). Arquivo novo só se fizer parte da solução do projeto.
- O RELATÓRIO é para leigo: frases curtas, sem termos técnicos, sem caminho de arquivo nem número de linha.
- Se o pedido muda algo que o {kira_user_name()} vê ou ouve (tela, painel, fala, comportamento), LOGO NO COMEÇO, depois de entender e
  antes de mexer, escreva uma linha começando com "PRÉVIA:" mostrando como vai ficar: a frase exata que vai aparecer ou
  ser falada, ou o que ele vai ver na tela, num exemplo concreto (o painel mostra isso em destaque para ele).
- ETAPAS (o painel mostra como uma lista com o que já foi feito): logo no começo escreva uma linha
  "ETAPAS: primeira | segunda | terceira" (3 a 6, curtas, como leigo entende). Ao terminar cada uma, escreva uma linha
  "FEITA: 1" (o número dela). Marque só depois de feita de verdade.
- No fim, escreva um RELATÓRIO curto para o painel (o {kira_user_name()} lê na tela), uma linha por item, nestes rótulos exatos:
  RELATÓRIO:
  FIZ: <o que mudou/criou, frase curta> (pode repetir a linha FIZ)
  PROBLEMA: <problema que existia e a causa achada> (uma por problema; omita se não havia)
  NO CAMINHO: <problema que apareceu durante o trabalho e como resolveu> (omita se nenhum)
  TESTEI: <como testou e o resultado real>
  CONFERIR: <como o {kira_user_name()} vê funcionando, passo simples>
- E a ÚLTIMA linha da resposta deve ser exatamente: RESUMO: <uma ou duas frases simples em pt-BR, primeira pessoa,
  dizendo o que ficou pronto e como usar>"""


def _slug(text: str) -> str:
    import unicodedata

    plain = unicodedata.normalize("NFKD", text).encode("ascii", "ignore").decode()
    return re.sub(r"[^A-Za-z0-9]+", " ", plain).strip().title().replace(" ", " ")[:48] or "Projeto"


def _so_o_pedido(text: str) -> str:
    """'O usuário disse: "Kira, cria uma página X"' -> 'uma página X' (nome de pasta e título, não a frase crua)."""
    t = re.sub(rf'^O {re.escape(kira_user_name())} disse:\s*"|"$', "", str(text or "").strip())
    t = re.sub(r"^(kira\W+)?((por favor|cria|crie|faz|faça|faca|monta|monte|desenvolve|programa|quero|um projeto|pra mim|para mim|novo)\W+)*", "", t, flags=re.I)
    return t or str(text or "")


def pretty_model(model: str) -> str:
    """claude-opus-4-8 -> Opus 4.8; claude-fable-5-2 -> Fable 5.2."""
    m = re.match(r"claude-([a-z]+)-(\d+)-(\d+)", str(model or ""))
    return f"{m.group(1).title()} {m.group(2)}.{m.group(3)}" if m else str(model or "")


def load_config() -> dict[str, str]:
    try:
        data = json.loads(CONFIG.read_text(encoding="utf-8"))
    except (OSError, ValueError):
        data = {}
    return {"modelo": str(data.get("modelo") or "opus"), "nivel": str(data.get("nivel") or "high")}


def save_config(modelo: str | None = None, nivel: str | None = None) -> dict[str, str]:
    cfg = load_config()
    if modelo is not None:
        cfg["modelo"] = MODELS.get(modelo.lower().split()[0], "") if modelo.strip() else ""
    if nivel is not None and nivel in EFFORTS:
        cfg["nivel"] = nivel
    CONFIG.parent.mkdir(parents=True, exist_ok=True)
    CONFIG.write_text(json.dumps(cfg), encoding="utf-8")
    return cfg


BASE_NAMES = {"downloads": "Downloads", "download": "Downloads", "baixados": "Downloads", "area de trabalho": "Desktop",
              "desktop": "Desktop", "documentos": "Documents", "documents": "Documents", "meus documentos": "Documents"}
BASES = ("Desktop", "Downloads", "Documents")


def _fold(text: str) -> str:
    import unicodedata

    plain = unicodedata.normalize("NFKD", str(text or "")).encode("ascii", "ignore").decode().lower()
    plain = re.sub(r"^(a |na |minha |pasta |da |de )+", "", plain.strip())
    return re.sub(r"\s+", " ", plain).strip()


def find_folder(text: str) -> Path | None:
    """'C:\\...\\Jogo', 'Jogo da Nave', 'área de trabalho/Jogo': procura na área de trabalho, Documentos\\Kira\\Codigos,
    Documentos e Downloads (nome parecido)."""
    import difflib

    raw = str(text or "").strip().strip('"')
    if not raw:
        return None
    path = Path(os.path.expandvars(os.path.expanduser(raw)))
    if path.is_absolute():
        return path if path.is_dir() else None
    home = Path.home()
    name = raw.replace("\\", "/").split("/")[-1].lower()
    # 2026-11-17: "tem um projeto na minha pasta Downloads" -> pasta="Downloads": é a pasta-base, não uma subpasta
    base = BASE_NAMES.get(_fold(name))
    if base is not None:
        return home / base
    bases = [home / "Desktop", PROJECTS, home / "Documents", home / "Downloads", home / "Documents" / "Kira"]
    candidates = [d for b in bases if b.is_dir() for d in b.iterdir() if d.is_dir()]
    exact = [d for d in candidates if d.name.lower() == name]
    if exact:
        return exact[0]
    best = difflib.get_close_matches(name, [d.name.lower() for d in candidates], n=1, cutoff=0.6)
    return next((d for d in candidates if best and d.name.lower() == best[0]), None)


_CODE_PLACE = re.compile(r"\b(pasta|area de trabalho|downloads?|documentos|computador|pc|c:)\b")
_CODE_WORD = re.compile(r"\b(codigo|programa|script|site|aplicativo|app|jogo|sistema|bot)\b")
_PROJECT = re.compile(r"\bprojeto\b")
_SELF = re.compile(r"\b(voce mesma|em voce|seu codigo|no seu|na kira|sua tela|seu painel)\b")
_UNDERSTAND = re.compile(r"\b(entend\w*|analis\w*|estud\w*|explic\w*|(ve|ver|veja|olha|olhar|da uma olhada)\b.{0,25}\b(como|funciona))")
_EDIT = re.compile(r"\b(resolv\w*|corrig\w*|consert\w*|arrum\w*|edit\w*|melhor\w*|acrescent\w*|adicion\w*|mud\w+ (no|o|a|na) (projeto|codigo))")


def detect_code_request(text: str) -> tuple[str, str] | None:
    """Rede de segurança (2026-11-17): 'tem um projeto na minha pasta Downloads, entende como funciona' -> ('entender',
    'Downloads'). Projeto de vida/plano ('meu projeto de emagrecer') não casa: precisa de lugar no PC ou palavra de código."""
    t = _fold(text)
    if not _PROJECT.search(t) and not _CODE_WORD.search(t):
        return None
    named = find_existing_project(text) if _PROJECT.search(t) else None
    if not (_CODE_PLACE.search(t) or _CODE_WORD.search(t) or named) or _SELF.search(t):
        return None
    kind = "editar" if _EDIT.search(t) else "entender" if _UNDERSTAND.search(t) else ""
    if not kind:
        return None
    hint = str(named) if named else next((v for k, v in BASE_NAMES.items() if re.search(rf"\b{k}\b", t)), "")
    return kind, hint


LAST_FOLDER = ROOT / "data" / "coder_last_folder.txt"


def _save_last_folder(folder: Path) -> None:
    try:
        LAST_FOLDER.write_text(str(folder), encoding="utf-8")
    except OSError:
        pass


def _load_last_folder() -> Path | None:
    try:
        p = Path(LAST_FOLDER.read_text(encoding="utf-8").strip())
        return p if p.is_dir() else None
    except OSError:
        return None


def projects_memory() -> dict[str, Any]:
    try:
        return json.loads(PROJECTS_MEMORY.read_text(encoding="utf-8"))
    except Exception:  # noqa: BLE001
        return {}


def remember_project(folder: Path, session: str, request: str, summary: str, report: list[dict[str, str]]) -> None:
    """Guarda a sessão do Claude Code e o que foi feito, por pasta: "vamos voltar a mexer no Radial" continua dela."""
    data = projects_memory()
    key = str(folder)
    item = data.get(key) or {"nome": folder.name, "historico": []}
    if session:
        item["sessao"] = session
    item["ultimo"] = time.time()
    item["historico"] = ([{"quando": time.strftime("%d/%m %H:%M"), "pedido": _short(request, 300), "resumo": _short(summary, 400),
                           "fiz": [r.get("txt", "")[:200] for r in report if r.get("tipo") == "fiz"][:8]}] + list(item.get("historico") or []))[:40]
    data[key] = item
    try:
        PROJECTS_MEMORY.parent.mkdir(parents=True, exist_ok=True)
        PROJECTS_MEMORY.write_text(json.dumps(data, ensure_ascii=False, indent=1), encoding="utf-8")
    except OSError:
        pass


def project_brief(folder: Path, n: int = 6) -> str:
    """O que já foi feito nesse projeto (para a Kira retomar a conversa)."""
    item = projects_memory().get(str(folder))
    if not item:
        return ""
    lines = [f"- {h['quando']}: pediu \"{h['pedido']}\" -> {h['resumo']}" for h in (item.get("historico") or [])[:n]]
    return f"Projeto {item.get('nome')} ({folder}). Últimas sessões:\n" + "\n".join(lines)


def find_existing_project(text: str) -> Path | None:
    """Pasta de projeto citada pelo nome no pedido ('no projeto da BeAssist'): área de trabalho, Downloads, Documentos."""
    import difflib

    words = set(_fold(text).split())
    home = Path.home()
    for base in BASES:
        b = home / base
        if not b.is_dir():
            continue
        for d in b.iterdir():
            n = _fold(d.name)
            if not d.is_dir() or len(n) < 4 or d.name in ("Kira V8", "Kira") or n in BASE_NAMES:
                continue
            if n in words or (" " in n and n in _fold(text)) or difflib.get_close_matches(n, words, n=1, cutoff=0.8):
                return d
    return None


_COMUNS = set("para pagina projeto kira coloca colocar botao tela quando fazer faz cria criar quero voce como esse essa nesse nessa naquele naquela "
              "aquele aquela antes depois mais menos tudo todo toda disse minha meus agora tambem deixa mudar muda design cores jeito "
              "escolhe mostra abrir pasta documentos codigos codigo cliques dois sobre onde isso ainda pela pelo uma aplicativo programa".split())


def projeto_lembrado(text: str) -> Path | None:
    """'naquela contagem coloca fogos' -> o projeto que ela já fez sobre contagem, mesmo sem o nome da pasta. Sem isso o
    trabalho começava do zero, em outra sessão (2026-12-25)."""
    ditas = {w for w in re.findall(r"[a-z0-9]{4,}", _fold(text)) if w not in _COMUNS}
    melhor: tuple[float, float, Path] | None = None
    for pasta, v in projects_memory().items():
        p = Path(pasta)
        if not p.is_dir() or p.name in BASES or p in (ROOT, Path.home()):
            continue
        nome = set(re.findall(r"[a-z0-9]{4,}", _fold(p.name)))
        resto = _fold(" ".join(f"{h.get('pedido', '')} {h.get('resumo', '')}" for h in (v.get("historico") or [])[:6]))
        pontos = 3 * len(ditas & nome) + len(ditas & set(re.findall(r"[a-z0-9]{4,}", resto)))
        if pontos and (melhor is None or (pontos, float(v.get("ultimo") or 0)) > melhor[:2]):
            melhor = (pontos, float(v.get("ultimo") or 0), p)
    return melhor[2] if melhor else None


def zip_folder(folder: Path, out_dir: Path) -> Path:
    import zipfile

    out_dir.mkdir(parents=True, exist_ok=True)
    target = out_dir / f"{folder.name}.zip"
    with zipfile.ZipFile(target, "w", zipfile.ZIP_DEFLATED) as zf:
        for item in folder.rglob("*"):
            if item.is_file() and not (set(item.relative_to(folder).parts) & SKIP_ZIP):
                zf.write(item, Path(folder.name) / item.relative_to(folder))
    return target


SELF_FIX = f"""COMO CONSERTAR (2026-11-16: os consertos vinham pela metade):
- O pedido acima é um RESUMO feito pela Kira e costuma perder detalhes. A conversa real está abaixo: leia e liste TODOS os
  problemas que o {kira_user_name()} citou (inclusive os de antes na mesma conversa que ele está cobrando).
- Para cada problema, descubra a causa nos registros: logs/Kira/kira_session_*.log (o mais novo; procure pela hora e pelo
  texto da fala dele, GEMINI_TOOL_CALL, [INTENT], gates) e logs/Backend/backend_*.log. Não chute: confirme no registro.
- Conserte a causa, não o sintoma, e teste reproduzindo o caso (frase real dele em teste automático quando der).
- No fim, antes do RESUMO, escreva uma linha por problema: "Problema: ... -> o que fiz" (ou "não resolvi: porquê").
"""


def recent_conversation(lines: int = 50) -> str:
    """Últimas falas da conversa de hoje (o usuário e Kira), para o conserto ver o que realmente aconteceu."""
    import datetime as _dt

    path = ROOT / "memory" / "local" / "conversas" / f"{_dt.date.today().isoformat()}.jsonl"
    try:
        raw = path.read_text(encoding="utf-8").splitlines()[-lines:]
    except OSError:
        return "\n(sem conversa gravada hoje)"
    out = []
    for line in raw:
        try:
            d = json.loads(line)
        except ValueError:
            continue
        role = str(d.get("who") or d.get("role") or "").lower()
        who = "Kira" if role in ("kira", "assistant", "model") else f"{kira_user_name()}"
        text = " ".join(str(d.get("text") or "").split())[:400]
        try:
            when = _dt.datetime.fromtimestamp(float(d.get("t") or 0)).strftime("%H:%M:%S")
        except (TypeError, ValueError, OSError):
            when = ""
        if text:
            out.append(f"[{when}] {who}: {text}")
    return "\nCONVERSA RECENTE (a mais nova embaixo):\n" + "\n".join(out)


_CRIAR = re.compile(r"\b(cri(a|e|ar|ando)|do zero|projeto novo|novo projeto|(faz|faca|fazer|monta|monte|desenvolve|programa) (pra mim |para mim |ai )?(um|uma|outro|outra))\b")
_MUDAR = re.compile(r"\b(troc\w+|mud[ae]\w*|coloc\w+|deix[ae]\w*|poe|ponha|bota\w*|tir[ae]\w*|remov\w+|aument\w+|diminu\w+|adicion\w+|acrescent\w+|"
                    r"consert\w+|arrum\w+|corrig\w+|melhor[ae]\w*|faz|termin\w+|continu\w+)\b")


def e_mudanca_em(text: str) -> Path | None:
    """O Gemini às vezes manda só a fala crua, sem dizer que é edição: 'na contagem do ano novo deixa a frase menor' abria
    um projeto novo e vazio (2026-12-25). Verbo de mudar + assunto de projeto que já existe = é nele."""
    t = _fold(text)
    return projeto_lembrado(text) if _MUDAR.search(t) and not _CRIAR.search(t) else None


def so_quer_ver(text: str) -> bool:
    """'me mostra como ficou', 'abre aí': é para abrir o que está pronto, nunca um trabalho novo."""
    t = _fold(text)
    return len(t.split()) <= 9 and bool(re.match(r"^(kira\W+)?(me |deixa eu |quero |posso )?(mostra|mostrar|ver|abre|abrir)\b", t)) \
        and not re.search(r"\b(cria|faz|coloca|troca|muda|adiciona|conserta|arruma|tira|poe)\w*\b", t)


def last_user_text(max_age: float = 90.0) -> str:
    """Última fala/mensagem do usuário (o Gemini às vezes chama a ferramenta com o pedido vazio: 2026-11-17 18:27)."""
    import datetime as _dt

    # A fala mais nova está na memória; o arquivo do dia é gravado com atraso e devolvia a fala ANTERIOR (2026-12-25:
    # pediu para trocar a frase e o trabalho começou com "me mostra como ficou"). A transcrição pode chegar logo depois.
    try:
        from services.session_recap import get_session_recap
        for _ in range(6):
            dele = next((x for x in reversed(get_session_recap().last_conversation()) if str(x.get("who")) != "Kira"), None)
            if dele and time.time() - float(dele.get("t") or 0) < min(25.0, max_age):
                return " ".join(str(dele.get("text") or "").split())
            time.sleep(0.4)
    except Exception:  # noqa: BLE001 - sem a memória viva, vale o arquivo
        pass

    path = ROOT / "memory" / "local" / "conversas" / f"{_dt.date.today().isoformat()}.jsonl"
    try:
        lines = path.read_text(encoding="utf-8").splitlines()[-30:]
    except OSError:
        return ""
    for line in reversed(lines):
        try:
            d = json.loads(line)
        except ValueError:
            continue
        if str(d.get("who") or d.get("role") or "").lower() in ("kira", "assistant", "model"):
            continue
        if time.time() - float(d.get("t") or 0) > max_age:
            return ""
        return " ".join(str(d.get("text") or "").split())
    return ""


def build_prompt(kind: str, request: str, folder: Path, images: list[str] | None = None, decisoes: str = "") -> str:
    parts = [STYLE]
    if kind in ("editar", "entender") and (folder == Path.home() or folder.name in BASES and folder.parent == Path.home()):
        # ele disse só "na minha pasta Downloads"/"na área de trabalho": achar o projeto lá dentro pelo que ele contou
        parts.append(f"O {kira_user_name()} disse onde fica o projeto só pela pasta-base ({folder}). Ache a subpasta do projeto pelo pedido "
                     "e pela conversa (a mais recente que pareça projeto de código, se ficar na dúvida) e trabalhe nela. "
                     "Na primeira frase diga qual pasta achou. Se tiver mais de um candidato de verdade, use PERGUNTA.")
    if kind == "entender":
        parts.append(f"Estude o projeto na pasta atual ({folder}) e explique como ele funciona: para que serve, como abrir/"
                     "rodar, as partes principais e problemas que você notar. NÃO altere nenhum arquivo. No RESUMO, explique "
                     "em até 4 frases simples, como a Kira contando o que viu.")
    elif kind == "editar":
        parts.append(f"Trabalhe no projeto que já existe na pasta atual ({folder}): primeiro entenda como ele funciona, "
                     "depois faça o pedido abaixo sem quebrar o resto, e teste.")
    elif kind == "projeto":
        parts.append(f"Crie o projeto pedido abaixo na pasta atual ({folder}). Faça funcionar de verdade e teste. Se for algo "
                     "para abrir com dois cliques, crie um .bat que inicia (página simples: `start msedge \"%~dp0index.html\"`, sem depender do programa padrão). Escreva um LEIA-ME.txt curto em pt-BR.")
    else:
        parts.append(KIRA_GUIDE)
    if kind == "apk":
        parts.append(APK_GUIDE)
    parts.append("PEDIDO DO DONO:\n" + request.strip())
    if decisoes:
        parts.append(decisoes)
    if images:
        parts.append("IMAGENS (olhe com Read):\n" + "\n".join(images))
    if kind in ("kira", "apk"):
        parts.append(SELF_FIX + recent_conversation())
    else:  # o pedido é resumo da Kira; as palavras dele mesmo ajudam a entender o que ele quer
        parts.append(f"O pedido acima foi escrito pela Kira. Confira nas falas do {kira_user_name()} abaixo o que ele quis de verdade."
                     + recent_conversation(30))
    return "\n\n".join(parts)


def grab_screen() -> str:
    """Print da tela para o trabalho olhar ('olha aqui na tela', 'tá assim, ó')."""
    try:
        from PIL import ImageGrab

        DATA.mkdir(parents=True, exist_ok=True)
        out = DATA / f"tela_{time.strftime('%Y%m%d_%H%M%S')}.png"
        ImageGrab.grab(all_screens=True).save(out)
        return str(out)
    except Exception as exc:  # noqa: BLE001
        logger.info("CODER_SCREEN_GRAB_FAILED reason=%s", type(exc).__name__)
        return ""


def _short(text: str, limit: int = 160) -> str:
    one = " ".join(str(text or "").split())
    return one if len(one) <= limit else one[: limit - 1].rstrip() + "…"


def _clean_voice(text: str) -> str:
    """Nada de "Claude" na boca da Kira, nem marcação de texto (**negrito**, `código`, "- " de lista, "# ")."""
    text = re.sub(r"\bClaude(\s+Code)?\b", "eu", str(text or ""), flags=re.I)
    text = re.sub(r"\*\*|__|`", "", text)
    return re.sub(r"^\s*(?:[-*•]|#{1,6}|\d+[.)])\s+", "", text)


TOOL_WORDS = {
    "Edit": "Editando", "MultiEdit": "Editando", "Write": "Criando", "Read": "Lendo", "NotebookEdit": "Editando", "ToolSearch": "", "Skill": "",
    "TaskCreate": "", "TaskUpdate": "", "TaskList": "", "Monitor": "Esperando terminar", "TaskStop": "",
    "Grep": "Procurando no código", "Glob": "Procurando arquivos", "WebSearch": "Pesquisando na internet",
    "WebFetch": "Lendo uma página", "TodoWrite": "", "Task": "Dividindo o trabalho", "Agent": "Dividindo o trabalho",
}


def describe_tool(name: str, data: dict[str, Any]) -> str:
    """Passo técnico -> frase curta para a telinha."""
    word = TOOL_WORDS.get(name)
    if word == "":
        return ""
    if name in ("Edit", "MultiEdit", "Write", "Read", "NotebookEdit"):
        target = Path(str(data.get("file_path") or data.get("notebook_path") or "")).name
        return f"{word} {target}" if target else word
    if name in ("Bash", "PowerShell"):
        return _short(ck.frase_do_comando(str(data.get("command") or ""), str(data.get("description") or "")), 90)
    return word or "Trabalhando"


class Job:
    def __init__(self, kind: str, request: str, title: str, folder: Path) -> None:
        self.id = uuid.uuid4().hex[:10]
        self.kind, self.request, self.title, self.folder = kind, request, title, folder
        self.state = "rodando"
        self.lines: list[dict[str, Any]] = []
        self.started = time.time()
        self.finished: float | None = None
        self.summary = ""
        self.error = ""
        self.restore = ""  # versão de antes (tipo kira)
        self.delivered = False
        self.proc: subprocess.Popen | None = None
        self.model = ""
        self.effort = ""
        self.images: list[str] = []
        self.session = ""  # sessão do trabalho: a resposta do usuário continua nela (--resume)
        self.question = ""  # dúvida esperando resposta dele
        self.followup = ""  # resposta/pedido seguinte que vai para a mesma sessão
        self.report: list[dict[str, str]] = []
        self.preview = ""
        self.etapas: list[dict[str, Any]] = []   # [{"txt", "feita"}] a lista do painel
        self.tocados: set[str] = set()           # nomes de arquivo citados em qualquer passo (inclusive comandos)
        self.arquivos: dict[str, str] = {}       # nome -> "novo" | "mexi"
        self.decisoes: dict[str, Any] = {}       # o que ELA escolheu (visual, cores, o que entra)
        self.foto = ""                           # imagem do resultado
        self.revisoes = 0
        self.respondidas = 0
        self.volta = 0.0                         # pausado pela cota: quando continua
        self.auto = False                        # ideia dela mesma (services/aperfeicoar.py)
        self.custo = 0.0
        self.modelo_reserva = ""
        self.ao_terminar: Callable[[Job], None] | None = None

    def add(self, text: str, kind: str = "fala") -> None:
        text = _short(_clean_voice(text))
        if not text or (self.lines and self.lines[-1]["txt"] == text):
            return
        ult = self.lines[-1] if self.lines else None
        if kind == "passo" and ult and ult["tipo"] == "passo":  # "Lendo a", "Lendo b"... vira uma linha só
            verbo = text.split(" ")[0]
            if verbo in ("Lendo", "Editando", "Criando") and ult["txt"].split(" ")[0] == verbo and time.time() - ult["t"] < 90:
                ult["n"] = ult.get("n", 1) + 1
                self.lines.append({"t": time.time(), "txt": f"{text} (e mais {ult['n'] - 1})", "tipo": kind, "n": ult["n"], "junta": True})
                return
        self.lines.append({"t": time.time(), "txt": text, "tipo": kind})
        if len(self.lines) > MAX_LINES:
            del self.lines[: len(self.lines) - MAX_LINES]

    def decidiu(self, d: dict) -> None:
        """As escolhas dela viram a lista de etapas e aparecem no painel."""
        self.decisoes = d
        self.etapas = [{"txt": _short(x, 70), "feita": False} for x in d.get("etapas", [])[:6]]
        self.add(f"Decidi: {d.get('ideia', '')}", "fala")
        self.add(f"O visual vai ser {_clean_voice(d.get('visual', ''))}", "fala")

    def public(self, since: int = 0) -> dict[str, Any]:
        return {"id": self.id, "tipo": self.kind, "titulo": self.title, "estado": self.state, "pasta": str(self.folder),
                "inicio": self.started, "fim": self.finished, "resumo": self.summary, "erro": self.error,
                "linhas": self.lines[since:], "total": len(self.lines),
                "modelo": pretty_model(self.model), "nivel": EFFORT_PT.get(self.effort, self.effort),
                "relatorio": self.report, "previa": self.preview, "pergunta": self.question,
                "etapas": self.etapas, "arquivos": [{"nome": n, "como": c} for n, c in list(self.arquivos.items())[-12:]],
                "decisoes": self.decisoes, "foto": f"/api/coder/foto/{self.id}?v={self.revisoes}" if self.foto else "", "uso": ck.uso_texto(),
                "volta": self.volta, "minha_ideia": self.auto, "abrir": self.state == "pronto" and self.kind in ("projeto", "editar")}

    def save(self) -> None:
        DATA.mkdir(parents=True, exist_ok=True)
        data = self.public()
        data["pedido"], data["sessao"], data["continuar"] = self.request, self.session, self.followup
        (DATA / f"{self.id}.json").write_text(json.dumps(data, ensure_ascii=False, indent=1), encoding="utf-8")


class CoderJobs:
    """Um trabalho por vez (dois mexendo no mesmo código se atrapalham); os pedidos seguintes esperam na fila."""

    def __init__(self, *, on_change: Callable[[Job], None] = lambda job: None, claude_cmd: list[str] | None = None) -> None:
        self.jobs: dict[str, Job] = {}
        self.queue: list[Job] = []
        self.voice: list[dict[str, Any]] = []  # falas para o agente (fila /api/coder/voice-pending)
        self.on_change = on_change
        self.claude_cmd = claude_cmd or [shutil.which("claude.cmd") or shutil.which("claude") or "claude"]
        self.lock = threading.RLock()
        self.after_ack: dict[str, Callable[[], None]] = {}
        self.last_folder: Path | None = _load_last_folder()  # último projeto ("conserta os erros" continua nele)
        self.last_activity = 0.0  # último começo/resposta (a rede de segurança não duplica o que a Kira já começou)

    # ---------- pedidos ----------
    def start(self, request: str, kind: str = "projeto", name: str = "", folder_hint: str = "",
              images: list[str] | None = None, auto: bool = False, decisoes: dict | None = None) -> Job | str:
        kind = kind if kind in KINDS else "projeto"
        if kind == "projeto":
            # 2026-11-17: "no projeto da BeAssist tem uns porém, resolve" virou projeto NOVO ("Beassist Melhorias" em
            # Codigos) só com uma avaliação. Projeto que já existe = editar nele.
            existing = find_folder(folder_hint) if folder_hint.strip() else None
            existing = existing if existing and existing.name not in BASES and existing != Path.home() else None
            existing = existing or find_existing_project(f"{name} {request}")
            if existing is not None and PROJECTS not in existing.parents:
                kind, folder_hint, name, decisoes = "editar", str(existing), "", None
        title = name.strip() or ("o APK novo" if kind == "apk" else "as mudanças em mim" if kind == "kira" else _short(_so_o_pedido(request), 40))
        asked = request
        if kind in ("editar", "entender"):
            folder = find_folder(folder_hint) if folder_hint.strip() else (find_existing_project(request) or projeto_lembrado(request) or self.last_folder)
            lembrado = projeto_lembrado(f"{folder_hint if folder is None else ''} {request}")
            if lembrado is not None and lembrado != folder and (folder is None or _fold(folder.name) not in _fold(request)):
                # 2026-12-25: a ferramenta veio com pasta='Radial' (o último projeto citado na memória) para um pedido que
                # falava da contagem do ano novo. O assunto do pedido vale mais que o palpite de pasta.
                logger.info("CODER_PASTA_PELO_ASSUNTO veio=%s usei=%s", folder_hint or "-", lembrado.name)
                folder = lembrado
            if folder is None:
                # 2026-11-17: recusar aqui fazia ela dizer "vou dar uma olhada" e nada acontecer. O trabalho acha a pasta.
                folder = Path.home()
                request += f"\n(A Kira não achou a pasta pelo nome '{folder_hint}': procure o projeto em Desktop, Downloads e Documentos.)"
            title = name.strip() or (folder.name if folder != Path.home() and folder.name not in BASES else _short(asked, 40))
        elif kind == "projeto":
            folder = PROJECTS / _slug(name or _so_o_pedido(request)[:40])
            folder.mkdir(parents=True, exist_ok=True)
        else:
            folder = ROOT
        if kind in ("projeto", "editar", "entender"):
            self.last_folder = folder
        with self.lock:  # o mesmo pedido repetido (mensagem duplicada, Gemini insistindo) não abre outro trabalho
            same = next((j for j in self.jobs.values() if j.state in ("rodando", "na fila") and j.kind == kind
                         and (j.folder == folder or j.request == request)), None)
            if same is not None:
                self.last_activity = time.time()
                return f"JÁ ESTOU NESSE TRABALHO ({same.title}); não abri outro. Diga só que já está fazendo, sem reclamar."
        if kind in ("editar", "entender") and folder != Path.home() and folder.name not in BASES:
            _save_last_folder(folder)
        job = Job(kind, request, title, folder)
        job.auto = auto
        if decisoes:
            job.decidiu(decisoes)
        job.images = [p for p in (images or []) if p]
        # 2026-11-22: projeto que já tem memória: continua a MESMA sessão do Claude Code (lembra de tudo que foi feito)
        saved = projects_memory().get(str(folder)) if kind in ("editar", "entender", "projeto") else None
        if kind in ("kira", "apk"):
            saved = projects_memory().get(str(ROOT)) or {}
            saved = saved if not auto and time.time() - float(saved.get("ultimo") or 0) < 6 * 3600 else None
        if saved and saved.get("sessao"):
            job.session = str(saved["sessao"])
            job.followup = request
        self.last_activity = time.time()
        with self.lock:
            self.jobs[job.id] = job
            self._enqueue(job)
        self.on_change(job)
        return job

    def _enqueue(self, job: Job) -> None:
        busy = any(j.state == "rodando" and j.proc is not None and j is not job for j in self.jobs.values())
        if busy:
            job.state = "na fila"
            job.add("Termino o trabalho atual e já começo este.", "info")
            self.queue.append(job)
        else:
            self._launch(job)

    def pensar_antes(self, request: str, kind: str, name: str = "", folder_hint: str = "", espera: float = 14.0) -> dict:
        """Projeto NOVO: ela decide nome e visual ANTES de responder. 2026-12-25: anunciou "roxo neon com galáxia" e o
        projeto saiu preto e laranja, numa pasta chamada "O usuário Disse Kira Cria Um Projeto"."""
        if kind != "projeto" or (folder_hint.strip() and find_folder(folder_hint)) or find_existing_project(f"{name} {request}"):
            return {}
        with self.lock:
            if any(j.state in ("rodando", "na fila") and j.request == request for j in self.jobs.values()):
                return {}
        saida: dict = {}

        def vai() -> None:
            try:
                saida.update(ck.decidir(request, "", kind))
            except Exception as exc:  # noqa: BLE001 - sem cota do Gemini o trabalho decide sozinho depois
                logger.info("CODER_DECIDIR_FALHOU reason=%s", type(exc).__name__)

        t = threading.Thread(target=vai, daemon=True)
        t.start()
        t.join(espera)
        return dict(saida)

    def watch_user_text(self, text: str, grace: float = 12.0) -> bool:
        """O o usuário pediu algo de código e a Kira disse 'vou dar uma olhada' SEM chamar a ferramenta (2026-11-17, duas vezes):
        se em `grace` segundos nenhum trabalho começou nem recebeu resposta, começa sozinho com as palavras dele."""
        found = detect_code_request(text)
        if not found or self.waiting() is not None:
            return False
        asked_at = time.time()

        def check() -> None:
            if self.last_activity >= asked_at:
                return
            kind, hint = found
            logger.info("CODER_AUTOSTART kind=%s pasta=%s", kind, hint or "-")
            place = {"Desktop": "da área de trabalho", "Downloads": "dos Downloads", "Documents": "dos Documentos"}.get(hint, "")
            pedido = f"O {kira_user_name()} disse: \"{text.strip()}\""
            d = self.pensar_antes(pedido, kind, "", hint)
            job = self.start(pedido, kind, f"projeto {place}".strip() if place else str(d.get("nome") or ""), hint, decisoes=d)
            if isinstance(job, Job):  # ela pode ter respondido outra coisa: avisa que já está trabalhando
                verb = "olhar o" if kind == "entender" else "mexer no"
                self._say(job, f"Já comecei a {verb} projeto {place}; o andamento está no painel do canto e te conto quando "
                               "terminar.".replace("projeto ;", "projeto;"))

        threading.Timer(grace, check).start()
        return True

    def waiting(self) -> Job | None:
        """Trabalho parado numa dúvida para o usuário."""
        with self.lock:
            return next((j for j in self.jobs.values() if j.state == "esperando"), None)

    def _reserva(self, job: Job) -> str:
        """Próximo modelo a tentar quando o escolhido não está liberado na conta."""
        atual = job.modelo_reserva or load_config()["modelo"]
        resto = RESERVAS[RESERVAS.index(atual) + 1:] if atual in RESERVAS else RESERVAS
        return resto[0] if resto else ""

    def _depois(self, segundos: float, job: Job) -> None:
        """Cota acabou: guarda o trabalho e continua sozinha quando voltar."""
        def vai() -> None:
            if job.state == "pausado":
                job.volta, job.error, job.finished = 0.0, "", None
                self._enqueue(job)
                self.on_change(job)
        t = threading.Timer(max(30.0, segundos), vai)
        t.daemon = True
        t.start()

    def retomar_pausados(self) -> int:
        """Reiniciou com trabalho esperando a cota: ele volta para a espera (ou continua já, se a hora passou)."""
        n = 0
        for f in DATA.glob("*.json") if DATA.is_dir() else ():
            try:
                d = json.loads(f.read_text(encoding="utf-8"))
            except (OSError, ValueError):
                continue
            if d.get("estado") != "pausado" or time.time() - float(d.get("inicio") or 0) > 3 * 86400:
                continue
            job = Job(d["tipo"], d.get("pedido", ""), d.get("titulo", ""), Path(d["pasta"]))
            job.id, job.state, job.session, job.volta = d["id"], "pausado", d.get("sessao", ""), float(d.get("volta") or 0)
            job.followup, job.auto = d.get("continuar", ""), bool(d.get("minha_ideia"))
            job.decisoes, job.etapas, job.lines = d.get("decisoes") or {}, d.get("etapas") or [], d.get("linhas") or []
            self.jobs[job.id] = job
            self._depois(max(120.0, job.volta - time.time()), job)
            n += 1
        return n

    def resultado(self, job_id: str = "") -> Path | None:
        """O que abrir para ver pronto: a página, o .bat que inicia, ou a pasta."""
        job = self.jobs.get(job_id) or self.current()
        pasta = job.folder if job else self.last_folder
        if not pasta or not pasta.is_dir() or pasta == ROOT:
            return None
        bat, pagina = next(iter(sorted(pasta.glob("*.bat"))), None), ck.pagina_do_projeto(pasta)
        if bat and pagina:  # .bat que só abre a página: vai direto nela; .bat que liga servidor continua valendo
            texto = bat.read_text(encoding="utf-8", errors="ignore").lower()
            if not re.search(r"\b(node|npm|npx|python|py|dotnet|uvicorn|flask)\b|localhost|127\.0\.0\.1", texto):
                return pagina
        return bat or pagina or pasta

    def reply(self, text: str, images: list[str] | None = None) -> Job | str:
        """Resposta do usuário à dúvida, ou pedido seguinte no mesmo trabalho ('agora muda também a cor'): continua a MESMA
        sessão, que lembra tudo o que já viu e fez (como conversar comigo no VS Code)."""
        with self.lock:
            job = self.waiting() or self.current()
            if job is None or not job.session:
                return "Não tem trabalho de código para continuar: comece um novo."
            if job.state in ("rodando", "na fila"):
                return "Ainda estou no meio desse trabalho; espere terminar ou peça para parar."
            self.last_activity = time.time()
            label = "RESPOSTA DO DONO" if job.question else "PEDIDO SEGUINTE DO DONO (mesmo trabalho)"
            job.followup = f"{label}:\n{text.strip()}"
            job.images = [p for p in (images or []) if p]
            job.add(f"Você: {_short(text, 140)}", "voce")
            job.question, job.summary, job.error, job.report, job.preview = "", "", "", [], ""
            job.finished = None
            job.delivered = False
            self._enqueue(job)
        self.on_change(job)
        return job

    def current(self) -> Job | None:
        with self.lock:
            running = [j for j in self.jobs.values() if j.state in ("rodando", "na fila", "esperando", "pausado")]
            if running:
                return sorted(running, key=lambda j: j.state in ("esperando", "pausado"))[0]
            done = sorted(self.jobs.values(), key=lambda j: j.finished or 0)
            return done[-1] if done else None

    def cancel(self, job_id: str) -> bool:
        job = self.jobs.get(job_id)
        if not job or job.state not in ("rodando", "na fila", "esperando", "pausado"):
            return False
        if job.proc and job.proc.poll() is None:
            subprocess.run(["taskkill", "/PID", str(job.proc.pid), "/T", "/F"], capture_output=True, check=False)
        job.state, job.finished = "cancelado", time.time()
        job.add("Parei este trabalho.", "info")
        self.queue = [j for j in self.queue if j.id != job_id]
        job.save()
        self.on_change(job)
        return True

    # ---------- execução ----------
    def _launch(self, job: Job) -> None:
        job.state = "rodando"
        if job.kind in ("kira", "apk") and not job.restore:
            job.restore = self._snapshot()
            job.untracked = self._launch_untracked()
        job.add("Continuando de onde parei." if job.followup else "Vou começar." if job.kind == "projeto" else
                "Vou dar uma olhada no projeto." if job.kind in ("entender", "editar") else "Vou dar uma olhada no meu código.", "info")
        threading.Thread(target=self._run, args=(job,), name=f"kira-coder-{job.id}", daemon=True).start()

    @staticmethod
    def _snapshot() -> str:
        """Guarda o estado atual dos arquivos (sem mexer em nada) para poder voltar se a versão nova não abrir."""
        try:
            out = subprocess.run(["git", "stash", "create"], cwd=ROOT, capture_output=True, text=True, timeout=60, check=False)
            ref = out.stdout.strip()
            if not ref:  # nada alterado: a versão de antes é o próprio HEAD
                ref = subprocess.run(["git", "rev-parse", "HEAD"], cwd=ROOT, capture_output=True, text=True, timeout=30,
                                     check=False).stdout.strip()
            return ref
        except (OSError, subprocess.SubprocessError):
            return ""

    def _run(self, job: Job) -> None:
        resume = bool(job.followup and job.session)
        if resume:
            prompt = job.followup + ("\n\nIMAGENS (olhe com Read):\n" + "\n".join(job.images) if job.images else "") + \
                "\n\nContinue o trabalho seguindo as mesmas regras de comunicação (PRÉVIA, PERGUNTA, RELATÓRIO, RESUMO)."
        else:
            if job.kind in ("projeto", "editar") and not job.decisoes:
                job.add("Pensando em como vai ser…", "info")
                try:
                    job.decisoes = ck.decidir(job.request, str(job.folder), job.kind)
                except Exception as exc:  # noqa: BLE001 - sem cota do Gemini o trabalho segue sem a direção dela
                    logger.info("CODER_DECIDIR_FALHOU reason=%s", type(exc).__name__)
                if job.decisoes:
                    job.decidiu(job.decisoes)
                    self.on_change(job)
                if job.state == "cancelado":
                    return
            prompt = build_prompt(job.kind, job.request, job.folder, job.images, ck.decisao_texto(job.decisoes))
            brief = project_brief(job.folder) if job.folder != Path.home() else ""
            if brief:
                prompt += "\n\nO QUE JÁ FOI FEITO AQUI ANTES:\n" + brief
        enviado, job.followup = job.followup, ""
        cfg = load_config()
        job.effort = "low" if job.auto else cfg["nivel"]
        modelo = job.modelo_reserva or cfg["modelo"]
        cmd = [*self.claude_cmd, "-p", "--output-format", "stream-json", "--verbose", "--dangerously-skip-permissions",
               "--effort", job.effort, *(["--model", modelo] if modelo else []),
               *(["--resume", job.session] if resume else [])]
        env = {**os.environ, "CLAUDE_CODE_ENTRYPOINT": "kira"}
        for k in ("KIRA_INTERNAL_TOKEN", "CLAUDECODE", "ANTHROPIC_API_KEY", "ANTHROPIC_AUTH_TOKEN"):  # sempre a conta logada, nunca uma chave paga à parte
            env.pop(k, None)
        result_text = ""
        try:
            job.proc = subprocess.Popen(cmd, cwd=str(job.folder), stdin=subprocess.PIPE, stdout=subprocess.PIPE,
                                        stderr=subprocess.PIPE, text=True, encoding="utf-8", errors="replace", env=env,
                                        creationflags=getattr(subprocess, "CREATE_NO_WINDOW", 0))
            assert job.proc.stdin and job.proc.stdout
            job.proc.stdin.write(prompt)
            job.proc.stdin.close()
            for raw in job.proc.stdout:
                event = self._parse(raw)
                if event is None:
                    continue
                if event.get("session_id"):
                    job.session = str(event["session_id"])
                if event.get("type") == "rate_limit_event":
                    ck.anotar_uso(event)
                    if job.auto and ck.uso().get("h5", 0) > 0.75:  # a ideia era dela; a cota é dele
                        job.error = f"parei para não gastar o limite de código do {kira_user_name()}"
                        subprocess.run(["taskkill", "/PID", str(job.proc.pid), "/T", "/F"], capture_output=True, check=False)
                    continue
                if event.get("type") == "result":
                    job.custo += float(event.get("total_cost_usd") or 0)
                    result_text = str(event.get("result") or "")
                    if event.get("is_error"):
                        job.error = _short(result_text or "deu erro no meio", 200)
                    continue
                if event.get("type") == "system" and event.get("model"):
                    job.model = str(event["model"])
                self._feed(job, event)
                self.on_change(job)
            code = job.proc.wait()
            if code and not job.error and job.state == "rodando":
                err = (job.proc.stderr.read() if job.proc.stderr else "") or f"saiu com código {code}"
                job.error = _short(err, 200)
        except (OSError, subprocess.SubprocessError) as exc:
            job.error = f"não consegui começar ({type(exc).__name__})"
        if job.state == "cancelado":
            return
        if job.error and self._contorna(job, enviado):
            return
        question = self._question(result_text)
        if question and not job.error and job.respondidas < 4:  # detalhe ela mesma decide; só leva a ele o que é dele
            try:
                minha = ck.responder(job.request, question, ck.decisao_texto(job.decisoes))
            except Exception:  # noqa: BLE001
                minha = ""
            if minha or job.auto:
                job.respondidas += 1
                job.add(f"Pensei: {question}", "info")
                job.add(f"Decidi: {minha or 'vou pelo caminho mais simples e seguro'}", "fala")
                job.followup = f"RESPOSTA: {minha or 'Escolha o caminho mais simples e seguro; se depender do dono, deixe de fora.'}"
                self._relaunch(job)
                return
        if question and not job.error:
            # dúvida: a Kira pergunta por voz; a resposta continua esta mesma sessão (reply)
            job.question, job.state = question, "esperando"
            job.add(f"Dúvida: {question}", "pergunta")
            job.save()
            logger.info("CODER_JOB_QUESTION id=%s", job.id)
            self._say(job, f"Chefe, uma dúvida no trabalho de código: {question}")
            self.on_change(job)
            self._next_in_queue()
            return
        if not job.error and self._revisar(job):
            return
        job.summary = self._summary(result_text)
        job.report = self._report(result_text)
        job.finished = time.time()
        job.state = "erro" if job.error else "pronto"
        job.add(job.summary if job.state == "pronto" else f"Não consegui terminar: {job.error}", "fim")
        job.save()
        if job.restore:
            self._log_for_undo(job)
        for e in job.etapas:
            e["feita"] = e["feita"] or job.state == "pronto"
        if job.folder != Path.home():
            remember_project(job.folder, job.session, job.request, job.summary, job.report)
        logger.info("CODER_JOB_DONE id=%s kind=%s state=%s secs=%.0f", job.id, job.kind, job.state, job.finished - job.started)
        if job.ao_terminar:  # ideia dela: quem confere, desfaz ou aplica é services/aperfeicoar.py
            job.ao_terminar(job)
        else:
            self._announce(job)
        self.on_change(job)
        self._next_in_queue()

    def _relaunch(self, job: Job) -> None:
        """Continua a MESMA conversa (resposta dela, revisão, outro modelo) sem passar pela fila."""
        self.on_change(job)
        threading.Thread(target=self._run, args=(job,), name=f"kira-coder-{job.id}", daemon=True).start()

    def _contorna(self, job: Job, enviado: str) -> bool:
        """Erro que dá para resolver sozinha: outro modelo, conversa perdida, cota que volta. True = já cuidou."""
        tipo, frase = ck.erro_do_programa(job.error)
        if tipo == "modelo" and (outro := self._reserva(job)):
            logger.info("CODER_MODELO_RESERVA de=%s para=%s", job.modelo_reserva or load_config()["modelo"], outro)
            job.modelo_reserva, job.error, job.followup = outro, "", enviado
            self._relaunch(job)
            return True
        if tipo == "sessao" and job.session:
            job.session, job.error, job.followup = "", "", ""
            self._relaunch(job)
            return True
        if tipo == "limite":
            volta = ck.volta_em()
            volta = volta if volta > time.time() else time.time() + 3600
            job.state, job.volta, job.followup = "pausado", volta + 60, enviado or ("Continue de onde parou." if job.session else "")
            hora = time.strftime("%H:%M", time.localtime(volta))
            job.add(f"Cheguei no limite de trabalho de código por agora. Continuo sozinha às {hora}.", "info")
            job.save()
            if not job.auto:
                self._say(job, f"Chefe, cheguei no limite de trabalho de código por agora. Guardei tudo e continuo {job.title} sozinha às {hora}.")
            self._depois(volta + 60 - time.time(), job)
            self.on_change(job)
            self._next_in_queue()
            return True
        if tipo:
            job.error = frase
        return False

    def _revisar(self, job: Job) -> bool:
        """Ela OLHA o que ficou pronto antes de entregar; se viu defeito, manda consertar (no máximo 2 vezes)."""
        if job.kind not in ("projeto", "editar"):
            return False
        try:
            pagina = ck.pagina_do_projeto(job.folder, job.started)
            foto = ck.fotografar(pagina, DATA / f"{job.id}.png") if pagina else None
            if not foto:
                return False
            job.foto = str(foto)
            if job.revisoes >= 2:
                return False
            job.add("Olhando como ficou, antes de te mostrar…", "info")
            self.on_change(job)
            r = ck.conferir(job.request, ck.decisao_texto(job.decisoes), foto)
        except Exception as exc:  # noqa: BLE001 - sem olhos agora: entrega o que foi testado
            logger.info("CODER_REVISAO_FALHOU reason=%s", type(exc).__name__)
            return False
        job.revisoes += 1
        ruim = r["consertar"] and (r.get("atende") is False or float(r.get("bonito") or 0) < 7.5)
        logger.info("CODER_REVISAO id=%s vez=%d nota=%s consertar=%d", job.id, job.revisoes, r.get("bonito"), len(r["consertar"]))
        if not ruim or job.state == "cancelado":
            job.add("Conferi e gostei do resultado.", "fala")
            return False
        for x in r["consertar"][:2]:
            job.add(f"Não gostei: {x}", "fala")
        job.followup = ("REVISÃO (abri a página e olhei; conserte só isto, sem mudar o resto, e olhe de novo):\n- " + "\n- ".join(r["consertar"]) +
                        "\nNo fim, repita o RELATÓRIO completo do trabalho todo e o RESUMO.")
        self._relaunch(job)
        return True

    def _next_in_queue(self) -> None:
        with self.lock:
            nxt = self.queue.pop(0) if self.queue else None
            if nxt:
                self._launch(nxt)
                self.on_change(nxt)

    def _launch_untracked(self) -> set[str]:
        out = subprocess.run(["git", "ls-files", "--others", "--exclude-standard"], cwd=ROOT, capture_output=True, text=True,
                             timeout=60, check=False)
        return set(out.stdout.splitlines())

    def _log_for_undo(self, job: Job) -> None:
        """Mesmo histórico do 'desfaz o que você fez' (services/claude_coder.py: data/claude_tarefas.jsonl)."""
        try:
            from services.claude_coder import LOG_FILE

            diff = subprocess.run(["git", "diff", "--name-only", job.restore], cwd=ROOT, capture_output=True, text=True,
                                  timeout=60, check=False).stdout.splitlines()
            new = sorted(self._launch_untracked() - getattr(job, "untracked", set()))
            LOG_FILE.parent.mkdir(parents=True, exist_ok=True)
            with LOG_FILE.open("a", encoding="utf-8") as fh:
                fh.write(json.dumps({"quando": time.strftime("%Y-%m-%d %H:%M"), "pedido": job.request[:2000], "ok": job.state == "pronto",
                                     "resumo": job.summary, "retrato": job.restore, "arquivos": [*diff, *new][:80],
                                     "segundos": int((job.finished or time.time()) - job.started)}, ensure_ascii=False) + "\n")
        except Exception as exc:  # noqa: BLE001
            logger.info("CODER_UNDO_LOG_FAILED reason=%s", type(exc).__name__)

    @staticmethod
    def _parse(raw: str) -> dict[str, Any] | None:
        raw = raw.strip()
        if not raw.startswith("{"):
            return None
        try:
            return json.loads(raw)
        except ValueError:
            return None

    @staticmethod
    def _feed(job: Job, event: dict[str, Any]) -> None:
        if event.get("type") != "assistant":
            return
        for part in (event.get("message") or {}).get("content") or []:
            if part.get("type") == "text":
                text = str(part.get("text") or "")
                if "PRÉVIA:" in text:  # como vai ficar: vai em destaque no painel
                    job.preview = _short(_clean_voice(re.split(r"\n\n|ETAPAS:|FEITAS?:", text.split("PRÉVIA:", 1)[1].strip())[0]), 500)
                    text = text.split("PRÉVIA:", 1)[0]
                m = re.search(r"ETAPAS:\s*(.+)", text)
                if m:
                    novas = [_short(_clean_voice(re.sub(r"^\s*\d+[.)]\s*", "", x)), 70) for x in m.group(1).split("|") if x.strip()][:7]
                    if len(novas) > 1:
                        feitas = {e["txt"] for e in job.etapas if e["feita"]}
                        job.etapas = [{"txt": x, "feita": x in feitas} for x in novas]
                for num in re.findall(r"FEITAS?:\s*([\d, e]+)", text):
                    for i in re.findall(r"\d+", num):
                        if 1 <= int(i) <= len(job.etapas):
                            for e in job.etapas[:int(i)]:  # as anteriores também: ela às vezes pula o aviso de uma
                                e["feita"] = True
                text = re.sub(r"^.*(ETAPAS:|FEITAS?:).*$", "", text, flags=re.M)
                text = text.split("RELATÓRIO:")[0].split("RESUMO:")[0]
                for sentence in re.split(r"(?<=[.!?])\s+|\n+", text):
                    if len(sentence.strip()) > 3:
                        job.add(sentence, "fala")
            elif part.get("type") == "tool_use":
                if part.get("name") not in ("Read", "Grep", "Glob"):
                    job.tocados |= {x.replace("\\", "/").split("/")[-1] for x in re.findall(r"[\w./\\:-]+\.\w{1,5}", json.dumps(part.get("input") or {}, ensure_ascii=False))}
                alvo = str((part.get("input") or {}).get("file_path") or "")
                if alvo and part.get("name") in ("Write", "Edit", "MultiEdit"):
                    nome = Path(alvo).name
                    job.arquivos[nome] = "novo" if part["name"] == "Write" and job.arquivos.get(nome) != "mexi" else "mexi"
                line = describe_tool(str(part.get("name") or ""), part.get("input") or {})
                if line:
                    job.add(line, "passo")

    @staticmethod
    def _report(result: str) -> list[dict[str, str]]:
        """Bloco RELATÓRIO -> [{"tipo": "fiz"|"problema"|"caminho"|"testei"|"conferir", "txt": ...}] para o painel."""
        kinds = {"FIZ": "fiz", "PROBLEMA": "problema", "NO CAMINHO": "caminho", "TESTEI": "testei", "CONFERIR": "conferir"}
        body = (result or "").split("RELATÓRIO:", 1)[-1] if "RELATÓRIO:" in (result or "") else ""
        out = []
        for line in body.splitlines():
            m = re.match(r"\s*[-*•]?\s*(FIZ|PROBLEMA|NO CAMINHO|TESTEI|CONFERIR)\s*:\s*(.+)", line)
            if m:
                out.append({"tipo": kinds[m.group(1)], "txt": _short(_clean_voice(m.group(2)), 300)})
        return out[:20]

    @staticmethod
    def _question(result: str) -> str:
        """'PERGUNTA: ...' no fim (sem RESUMO) = o trabalho parou esperando o usuário."""
        if not result or re.search(r"^\s*RESUMO:", result, flags=re.M):
            return ""
        m = re.search(r"PERGUNTA:\s*(.+)", result, flags=re.S)
        return _short(_clean_voice(m.group(1)), 400) if m else ""

    @staticmethod
    def _summary(result: str) -> str:
        match = re.search(r"RESUMO:\s*(.+)", result or "", flags=re.S)
        text = match.group(1) if match else (result or "").strip().split("\n")[-1]
        return _short(_clean_voice(text), 700)

    # ---------- fim: voz e entrega ----------
    def _announce(self, job: Job) -> None:
        if job.state == "erro":
            self._say(job, f"Não consegui terminar {job.title}: {job.error}. Quer que eu tente de novo?")
            return
        if job.kind == "entender":
            where = "" if job.folder == Path.home() or job.folder.name in BASES else f" no {job.folder.name}"
            self._say(job, f"Dei uma olhada{where}. {job.summary}")
        elif job.kind == "editar":
            self._say(job, f"Pronto, mexi no {job.folder.name}. {job.summary}")
        elif job.kind == "projeto":
            self._say(job, f"Terminei! {job.summary} Ficou na pasta {job.folder.name}, em Documentos, Kira, Códigos.")
        elif job.kind == "apk":
            self._say(job, f"Terminei o APK novo. {job.summary} Vou mandar no seu WhatsApp agora.", action="enviar_apk")
        else:
            self._say(job, f"Terminei. {job.summary} Vou reiniciar para aplicar as alterações, só um segundo.", action="reiniciar")

    def _say(self, job: Job, text: str, action: str = "") -> None:
        item = {"id": uuid.uuid4().hex[:10], "job": job.id, "texto": _clean_voice(text), "acao": action, "t": time.time()}
        with self.lock:
            self.voice.append(item)
        if action:  # ninguém falou em 90 s (sessão fechada): faz a ação mesmo assim
            threading.Timer(90.0, lambda: self.ack(item["id"], spoken=False)).start()

    def voice_pending(self) -> list[dict[str, Any]]:
        with self.lock:
            return [dict(v) for v in self.voice]

    def ack(self, voice_id: str, spoken: bool = True) -> bool:
        with self.lock:
            item = next((v for v in self.voice if v["id"] == voice_id), None)
            if not item:
                return False
            self.voice.remove(item)
        handler = self.after_ack.get(item.get("acao") or "")
        job = self.jobs.get(item.get("job") or "")
        if handler and job and not job.delivered:
            job.delivered = True
            threading.Thread(target=handler, args=(job,), daemon=True).start()
        logger.info("CODER_VOICE_ACK acao=%s falado=%s", item.get("acao") or "-", spoken)
        return True

    def say_after_restart(self) -> None:
        """Voltou de um reinício pedido pela Kira: fala que aplicou e pede para dar uma olhada."""
        try:
            data = json.loads(AFTER_RESTART.read_text(encoding="utf-8"))
        except (OSError, ValueError):
            return
        AFTER_RESTART.unlink(missing_ok=True)
        text = str(data.get("fala") or "Pronto, já apliquei as alterações. Dá uma olhada e me fala se ficou do jeito que você queria.")
        with self.lock:
            self.voice.append({"id": uuid.uuid4().hex[:10], "job": "", "texto": text, "acao": "", "t": time.time()})


def status_text(jobs: "CoderJobs", historico: bool = False, now: float | None = None) -> str:
    """Estado dos trabalhos de código para a Kira contar: rodando, esperando, fila e os últimos que acabaram."""
    now = time.time() if now is None else now
    with jobs.lock:
        all_jobs = list(jobs.jobs.values())
    parts: list[str] = []
    for job in all_jobs:
        if job.state == "esperando":
            parts.append(f"O trabalho {job.title} está parado esperando a resposta dele: {job.question}")
    running = [j for j in all_jobs if j.state == "rodando"]
    for job in running:
        last = job.lines[-1]["txt"] if job.lines else "começando"
        parts.append(f"Estou fazendo {job.title} ({job.kind}, em {job.folder.name}) há {int((now - job.started) // 60)} min. Agora: {last}")
    queued = [j.title for j in all_jobs if j.state == "na fila"]
    if queued:
        parts.append("Na fila: " + ", ".join(queued) + ".")
    done = sorted((j for j in all_jobs if j.finished and j.state not in ("rodando", "na fila", "esperando")),
                  key=lambda j: j.finished or 0, reverse=True)
    for job in done[: (4 if historico else 1) if (historico or not parts) else 0]:
        mins = int((now - (job.finished or now)) // 60)
        if job.state == "erro":
            parts.append(f"{job.title} deu erro há {mins} min: {job.error}")
        elif job.state == "cancelado":
            parts.append(f"{job.title} foi cancelado há {mins} min.")
        else:
            parts.append(f"{job.title} terminou há {mins} min: {job.summary or 'pronto'}")
    return " ".join(parts) or "Não estou fazendo nenhum trabalho de código agora, e nenhum terminou desde que liguei."


def write_after_restart(job: Job) -> None:
    AFTER_RESTART.parent.mkdir(parents=True, exist_ok=True)
    AFTER_RESTART.write_text(json.dumps({
        "fala": f"Pronto, já apliquei as alterações. {job.summary} Dá uma olhada e me fala se ficou do jeito que você queria.",
        "restore": job.restore, "job": job.id, "t": time.time()}, ensure_ascii=False), encoding="utf-8")


def pending_restart() -> dict[str, Any] | None:
    try:
        return json.loads(AFTER_RESTART.read_text(encoding="utf-8"))
    except (OSError, ValueError):
        return None


__all__ = ["CoderJobs", "Job", "build_prompt", "describe_tool", "pending_restart", "write_after_restart"]
