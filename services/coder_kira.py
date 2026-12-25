"""A cabeça da Kira nos trabalhos de código (2026-12-24): o Claude Code digita, quem manda no projeto é ela.

- decide antes: nome, visual, cores, o que entra (e escreve as etapas);
- responde sozinha as dúvidas de detalhe; só leva ao dono o que é mesmo dele;
- confere no fim: abre a página, OLHA e manda consertar o que ficou feio, quebrado ou diferente do pedido;
- sabe quanto da cota do Claude Code já foi (o próprio programa informa) e não deixa o dono sem nada.
"""

from __future__ import annotations

import base64
import json
import logging
import os
import re
import shutil
import subprocess
import tempfile
import time
from pathlib import Path
from typing import Any

logger = logging.getLogger("kira.app.coder")
ROOT = Path(__file__).resolve().parents[1]
USO = ROOT / "data" / "claude_uso.json"

_S = {"type": "STRING"}
_L = {"type": "ARRAY", "items": _S}
DECISAO = {"type": "OBJECT", "properties": {"nome": _S, "ideia": _S, "visual": _S, "cores": _L, "entra": _L, "toque_meu": _S, "etapas": _L},
           "required": ["ideia", "visual", "entra", "etapas"]}
RESPOSTA = {"type": "OBJECT", "properties": {"posso_decidir": {"type": "BOOLEAN"}, "resposta": _S}, "required": ["posso_decidir"]}
REVISAO = {"type": "OBJECT", "properties": {"vejo": _S, "atende": {"type": "BOOLEAN"}, "bonito": {"type": "NUMBER"}, "consertar": _L},
           "required": ["vejo", "atende", "bonito", "consertar"]}


def _dono() -> str:
    try:
        from services.kira_user import kira_user_name
        return kira_user_name()
    except Exception:  # noqa: BLE001
        return "o usuário"


def _pensar(prompt: str, schema: dict, imagem: Path | None = None) -> dict[str, Any]:
    from services.vida import _gemini
    return _gemini(prompt, schema, imagem=imagem, temperatura=0.7)


# ------------------------------------------------------------------ cota do Claude Code
def anotar_uso(evento: dict[str, Any]) -> None:
    info = evento.get("rate_limit_info") or {}
    janelas = info.get("unifiedWindows") or {}
    novo = {"t": time.time(), "status": info.get("status"), "volta": info.get("resetsAt")}
    for k, curto in (("five_hour", "h5"), ("seven_day", "d7")):
        j = janelas.get(k) or {}
        if "utilization" in j:
            novo[curto], novo[curto + "_volta"] = float(j["utilization"]), float(j.get("resetsAt") or 0)
    if len(novo) > 3:
        try:
            USO.parent.mkdir(parents=True, exist_ok=True)
            USO.write_text(json.dumps(novo), encoding="utf-8")
        except OSError:
            pass


def uso() -> dict[str, float]:
    """Quanto da cota já foi, de 0 a 1 ({} = nunca vi). Janela que já virou conta como zero."""
    try:
        d = json.loads(USO.read_text(encoding="utf-8"))
    except (OSError, ValueError):
        return {}
    agora = time.time()
    return {k: 0.0 if d.get(k + "_volta", 0) and d[k + "_volta"] < agora else float(d[k]) for k in ("h5", "d7") if k in d}


def uso_texto() -> str:
    u = uso()
    return f"{u['h5'] * 100:.0f}% do limite de agora" + (f" · {u['d7'] * 100:.0f}% da semana" if "d7" in u else "") if "h5" in u else ""


def erro_do_programa(texto: str) -> tuple[str, str]:
    """(tipo, frase): 'modelo' = tentar outro modelo; 'limite' = esperar a cota voltar; 'sessao' = começar conversa nova."""
    t = str(texto or "")
    if re.search(r"usage credits|switch to another model|model.{0,30}(not (exist|available|found)|unavailable|no access)|invalid model", t, re.I):
        return "modelo", "esse modelo não está liberado na conta"
    if re.search(r"hit your .{0,20}limit|usage limit|limit reached|rate.?limit|out of .{0,12}usage", t, re.I):
        return "limite", "cheguei no limite de trabalho de código por agora"
    if re.search(r"no conversation found|session.{0,30}(not found|does not exist)", t, re.I):
        return "sessao", "perdi o fio da conversa antiga"
    if re.search(r"not logged in|please run /login|invalid api key|authentication", t, re.I):
        return "login", "a conta do programa de código saiu; entre nela de novo no VS Code"
    if re.search(r"overloaded|\b5\d\d\b|connection|network|ECONN|fetch failed", t, re.I):
        return "rede", "a internet ou o serviço falhou no meio"
    return "", t


def volta_em() -> float:
    try:
        return float(json.loads(USO.read_text(encoding="utf-8")).get("volta") or 0)
    except (OSError, ValueError):
        return 0.0


# ------------------------------------------------------------------ decidir
def decidir(pedido: str, pasta: str, tipo: str) -> dict[str, Any]:
    novo = tipo == "projeto"
    d = _pensar(
        f"""Você é a Kira, dona criativa deste trabalho. {_dono()} pediu: "{pedido[:1800]}"
{'É um projeto NOVO: você tem autonomia total.' if novo else f'É um projeto que já existe ({pasta}): respeite o estilo dele; decida só o que o pedido deixou em aberto.'}
Decida como diretora de arte e de produto, com gosto próprio e concreto:
- nome: curto (só se for projeto novo e ele não deu nome).
- ideia: uma frase do que vai ser. - visual: estilo em uma frase (tipografia, clima, movimento). Fuja do visual genérico de IA (roxo em degradê, cartões iguais, emoji como ícone).
- cores: 3 a 5 em hexadecimal, com contraste bom para ler. - entra: 3 a 7 coisas que ele vai poder fazer/ver.
- toque_meu: um detalhe surpresa seu, pequeno e útil. - etapas: 3 a 6 etapas curtas na primeira pessoa do futuro ("Montar a tela principal").
O que ele pediu manda; nunca contrarie nem invente requisito caro (servidor pago, conta, chave). Se não for coisa visual, deixe cores vazio e fale do funcionamento em "visual".""", DECISAO)
    return {k: v for k, v in d.items() if v}


def decisao_texto(d: dict[str, Any]) -> str:
    if not d:
        return ""
    linhas = [f"Nome: {d['nome']}" if d.get("nome") else "", f"Ideia: {d.get('ideia', '')}", f"Visual: {d.get('visual', '')}",
              "Cores: " + ", ".join(d["cores"]) if d.get("cores") else "", "Entra: " + "; ".join(d.get("entra", [])),
              f"Meu toque: {d['toque_meu']}" if d.get("toque_meu") else "", "Etapas: " + " | ".join(d.get("etapas", []))]
    return ("DECISÕES JÁ TOMADAS (são suas; siga. Se o pedido dele disser diferente, vale o pedido):\n" + "\n".join(x for x in linhas if x))


# ------------------------------------------------------------------ responder dúvidas
def responder(pedido: str, pergunta: str, decisoes: str = "") -> str:
    """Resposta dela mesma, ou '' quando só o dono pode responder."""
    r = _pensar(f"""Você é a Kira e está tocando um projeto de código para {_dono()}. Pedido dele: "{pedido[:1200]}"
{decisoes[:1200]}
No meio do trabalho surgiu a dúvida: "{pergunta[:600]}"
Você tem autonomia. posso_decidir = true para design, nome, detalhe, ordem, tecnologia, comportamento razoável: responda com uma escolha clara.
posso_decidir = false só se for algo que SÓ ELE sabe ou autoriza: senha, chave, conta, dinheiro, publicar/enviar para alguém, apagar coisa dele, dado pessoal, ou escolher entre dois significados bem diferentes do pedido.""", RESPOSTA)
    return " ".join(str(r.get("resposta") or "").split())[:600] if r.get("posso_decidir") else ""


# ------------------------------------------------------------------ conferir olhando
def _navegador() -> str:
    for p in (os.environ.get("PROGRAMFILES", ""), os.environ.get("PROGRAMFILES(X86)", ""), os.environ.get("LOCALAPPDATA", "")):
        exe = Path(p) / "Google" / "Chrome" / "Application" / "chrome.exe"
        if p and exe.is_file():
            return str(exe)
    edge = Path(os.environ.get("PROGRAMFILES(X86)", "")) / "Microsoft" / "Edge" / "Application" / "msedge.exe"
    return str(edge) if edge.is_file() else shutil.which("chrome") or ""


def pagina_do_projeto(pasta: Path, desde: float = 0.0) -> Path | None:
    if pasta in (Path.home(), Path.home() / "Desktop", Path.home() / "Downloads", Path.home() / "Documents"):
        return None  # pasta geral, não de um projeto: a revisão fotografava a página de outra coisa (2026-12-25)
    achados = [p for p in (pasta / "index.html", pasta / "public" / "index.html", pasta / "dist" / "index.html", *pasta.glob("*.html"), *pasta.glob("*/*.html"))
               if p.is_file() and "node_modules" not in p.parts]
    if desde and not any(p.stat().st_mtime >= desde for p in pasta.rglob("*") if p.suffix in (".html", ".css", ".js") and "node_modules" not in p.parts and p.is_file()):
        return None  # não mexeu em nada visual
    return achados[0] if achados else None


def fotografar(pagina: Path, destino: Path, tamanho: str = "1280,800") -> Path | None:
    """Foto da página sem abrir janela nenhuma."""
    exe = _navegador()
    if not exe:
        return None
    destino.parent.mkdir(parents=True, exist_ok=True)
    destino.unlink(missing_ok=True)
    with tempfile.TemporaryDirectory(ignore_cleanup_errors=True) as perfil:
        try:
            subprocess.run([exe, "--headless=new", "--disable-gpu", "--hide-scrollbars", "--mute-audio", "--no-first-run", f"--user-data-dir={perfil}",
                            f"--window-size={tamanho}", "--virtual-time-budget=5000", f"--screenshot={destino}", pagina.resolve().as_uri()],
                           capture_output=True, timeout=45, check=False, creationflags=getattr(subprocess, "CREATE_NO_WINDOW", 0))
        except (OSError, subprocess.SubprocessError):
            return None
    return destino if destino.is_file() else None


def conferir(pedido: str, decisoes: str, foto: Path) -> dict[str, Any]:
    r = _pensar(f"""Você é a Kira conferindo o seu próprio trabalho antes de entregar para {_dono()}. Pedido: "{pedido[:1200]}"
{decisoes[:900]}
A imagem é a tela inicial do que ficou pronto (só a primeira tela, sem clicar em nada). Seja exigente e honesta.
vejo: o que aparece. atende: a tela inicial é coerente com o pedido e nada parece quebrado. bonito: 0 a 10.
consertar: só defeitos que você VÊ e que valem a pena (texto cortado, sobreposto ou ilegível, tela vazia, elemento quebrado, desalinhado, contraste ruim, falta algo pedido que deveria estar nesta tela). Vazio se está bom. No máximo 4, concretos. Não reclame do que só aparece ao clicar.""", REVISAO, imagem=foto)
    r["consertar"] = [str(x)[:240] for x in r.get("consertar") or [] if str(x).strip()][:4]
    return r


# ------------------------------------------------------------------ o que aparece no quadradinho
_COMANDOS = (
    (r"pytest|unittest|\bnpm (run )?test|node --test|--check|py_compile|pyflakes|tsc\b|lint", "Testando se está tudo certo"),
    (r"npm (i|install|ci)\b|pip install|winget|yarn add", "Instalando as peças que faltam"),
    (r"npm run (build|dist)|gradle|dotnet (build|publish)|vite build|pyinstaller", "Montando a versão final"),
    (r"npm (start|run dev)|http\.server|uvicorn|flask run", "Abrindo para testar"),
    (r"playwright|puppeteer|--screenshot|--headless", "Olhando como ficou na tela"),
    (r"\bgit\b", "Conferindo o que mudou"), (r"curl|Invoke-WebRequest|wget", "Buscando na internet"),
    (r"^\s*(ls|dir|cat|head|tail|find|grep|rg|Get-|type)\b", "Olhando os arquivos"), (r"mkdir|New-Item|cp |copy|mv ", "Organizando os arquivos"),
    (r"\b(python|node|py)\b", "Testando o programa"),
)
_INGLES = re.compile(r"\b(the|run|check|list|show|install|create|verify|start|test|find|read|file|files|directory|with|and|for|project|server)\b", re.I)


def frase_do_comando(comando: str, descricao: str) -> str:
    """Comando -> frase em português que um leigo entende."""
    d = " ".join(str(descricao or "").split())
    if d and len(_INGLES.findall(d)) < 2 and not re.match(r"(Run|Check|List|Show|Install|Create|Verify|Start|Test|Find|Read)\b", d):
        return d[:90]
    return next((f for padrao, f in _COMANDOS if re.search(padrao, comando or "", re.I)), "Rodando um comando")


def foto_base64(caminho: str) -> str:
    try:
        return base64.b64encode(Path(caminho).read_bytes()).decode()
    except OSError:
        return ""


__all__ = ["anotar_uso", "conferir", "decidir", "decisao_texto", "erro_do_programa", "fotografar", "frase_do_comando", "pagina_do_projeto",
           "responder", "uso", "uso_texto", "volta_em"]
