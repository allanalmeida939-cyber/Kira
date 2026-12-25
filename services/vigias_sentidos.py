"""Sentidos dos avisos da Kira (2026-12-24): como ela PERCEBE que uma coisa aconteceu no PC, sem adivinhar.

Cada sentido é uma função checar(alvo, estado) -> dict | None. `estado` é a memória daquele aviso (dict que o sentido
pode mudar). Retorno: None = nada ainda; {"pronto": True, "resumo": str, "falhou": bool} = aconteceu (ou deu errado).
Tudo aqui é leitura local e leve; o que só dá para saber OLHANDO fica em services/vigias.py (sentido "tela").
"""

from __future__ import annotations

import ctypes
import json
import os
import re
import socket
import time
import unicodedata
from ctypes import wintypes
from pathlib import Path
from typing import Any

PARCIAIS = (".crdownload", ".part", ".opdownload", ".partial", ".download", ".!ut", ".!qb", ".aria2", ".fdmdownload")
CLAUDE_DIR = Path.home() / ".claude"


def limpo(texto: Any) -> str:
    s = unicodedata.normalize("NFKD", str(texto or "")).encode("ascii", "ignore").decode().lower()
    return " ".join(re.sub(r"[^a-z0-9]+", " ", s).split())


def combina(procurado: str, texto: str) -> bool:
    """Nome pedido x nome real: todas as palavras do pedido aparecem (ou o nome inteiro sem espaços)."""
    p, t = limpo(procurado), limpo(texto)
    if not p:
        return True
    if not t:
        return False
    palavras = set(t.split())
    return all(w in palavras or (len(w) >= 4 and any(x.startswith(w) for x in palavras)) for w in p.split()) or p.replace(" ", "") in t.replace(" ", "")


def tamanho(n: float) -> str:
    for u in ("B", "KB", "MB"):
        if n < 1024:
            return f"{n:.0f} {u}"
        n /= 1024
    return f"{n:.1f} GB".replace(".", ",")


# ---------------------------------------------------------------- Claude Code
def _pid_vivo(pid: int) -> bool:
    try:
        import psutil
        return psutil.pid_exists(int(pid))
    except Exception:  # noqa: BLE001
        return False


def _fim_do_arquivo(path: Path, n: int = 400_000) -> list[str]:
    with path.open("rb") as f:
        f.seek(0, 2)
        size = f.tell()
        f.seek(max(0, size - n))
        linhas = f.read().decode("utf-8", errors="replace").splitlines()
    return linhas[1:] if size > n else linhas


def claude_conversa(session_id: str, pasta: Path | None = None) -> dict[str, Any]:
    """Última coisa que o Claude Code fez naquela conversa: {'acabou': bool, 'texto': str, 'mtime': float}."""
    base = (pasta or CLAUDE_DIR) / "projects"
    achados = sorted(base.glob(f"*/{session_id}.jsonl"), key=lambda p: p.stat().st_mtime, reverse=True) if session_id else []
    if not achados:
        return {}
    acabou, texto = False, ""
    for linha in reversed(_fim_do_arquivo(achados[0])):
        try:
            d = json.loads(linha)
        except ValueError:
            continue
        if d.get("isSidechain") or d.get("type") not in ("assistant", "user"):
            continue
        msg = d.get("message") or {}
        if d["type"] == "user":
            break  # a última palavra foi do usuário ou de uma ferramenta: ainda está trabalhando
        acabou = msg.get("stop_reason") in ("end_turn", "stop_sequence", "max_tokens", "refusal")
        partes = msg.get("content")
        texto = " ".join(p.get("text", "") for p in partes if isinstance(p, dict) and p.get("type") == "text") if isinstance(partes, list) else str(partes or "")
        break
    return {"acabou": acabou, "texto": " ".join(texto.split()), "mtime": achados[0].stat().st_mtime}


def claude_sessoes(pasta: Path | None = None) -> list[dict[str, Any]]:
    """Conversas do Claude Code abertas agora neste PC: projeto, nome e se está trabalhando."""
    out = []
    for f in ((pasta or CLAUDE_DIR) / "sessions").glob("*.json"):
        try:
            d = json.loads(f.read_text(encoding="utf-8"))
        except (OSError, ValueError):
            continue
        if not _pid_vivo(d.get("pid") or 0):
            continue
        sid = str(d.get("sessionId") or "")
        status = str(d.get("status") or "")
        if not status:  # versão antiga do Claude Code não grava o estado: olha a conversa
            c = claude_conversa(sid, pasta)
            status = "idle" if c.get("acabou") else "busy"
        out.append({"id": sid, "projeto": Path(str(d.get("cwd") or "")).name, "nome": str(d.get("name") or ""), "status": status,
                    "desde": float(d.get("statusUpdatedAt") or 0) / 1000.0, "tipo": str(d.get("kind") or "")})
    return out


def claude(alvo: dict, estado: dict, *, pasta: Path | None = None, agora: float | None = None) -> dict | None:
    agora = agora or time.time()
    abertas = {s["id"]: s for s in claude_sessoes(pasta) if combina(alvo.get("projeto", ""), f"{s['projeto']} {s['nome']}")}
    vistas = estado.setdefault("trabalhando", {})  # id -> {projeto, nome}
    calmas = estado.setdefault("calmas", {})
    for sid, s in abertas.items():
        if s["status"] == "busy":
            vistas[sid] = {"projeto": s["projeto"], "nome": s["nome"]}
            calmas.pop(sid, None)
    for sid, quem in list(vistas.items()):
        s = abertas.get(sid)
        if s and s["status"] == "busy":
            continue
        # parou: confirma por alguns segundos (entre uma etapa e outra o estado pode piscar)
        if agora - calmas.setdefault(sid, agora) < 5:
            continue
        del vistas[sid]
        c = claude_conversa(sid, pasta)
        onde = f" no projeto {quem['projeto']}" if quem.get("projeto") else ""
        if s is None and not c.get("acabou"):
            return {"pronto": True, "resumo": f"O Claude Code{onde} foi fechado.", "detalhe": c.get("texto", "")[:900]}
        if s and s["status"] not in ("idle", "busy"):
            return {"pronto": True, "resumo": f"O Claude Code{onde} parou e está esperando você responder.", "detalhe": c.get("texto", "")[:900]}
        return {"pronto": True, "resumo": f"O Claude Code terminou{onde}.", "detalhe": c.get("texto", "")[:900]}
    estado["andamento"] = ("trabalhando em " + ", ".join(v["projeto"] or v["nome"] for v in vistas.values())) if vistas else "nenhum trabalhando agora; aviso quando o próximo terminar"
    return None


# ---------------------------------------------------------------- downloads
def pasta_downloads() -> Path:
    try:
        import winreg
        with winreg.OpenKey(winreg.HKEY_CURRENT_USER, r"Software\Microsoft\Windows\CurrentVersion\Explorer\User Shell Folders") as k:
            return Path(os.path.expandvars(winreg.QueryValueEx(k, "{374DE290-123F-4565-9164-39C4925E467B}")[0]))
    except OSError:
        return Path.home() / "Downloads"


def _lista(pasta: Path) -> dict[str, tuple[int, float]]:
    out = {}
    try:
        for e in os.scandir(pasta):
            try:
                if e.is_file():
                    st = os.stat(e.path)  # DirEntry.stat no Windows devolve tamanho velho de arquivo aberto
                    out[e.name] = (st.st_size, max(st.st_mtime, st.st_ctime))
            except OSError:
                continue
    except OSError:
        pass
    return out


def _parcial(nome: str) -> bool:
    return nome.lower().endswith(PARCIAIS) or nome.lower().startswith("unconfirmed ")


def baixando(pasta: Path | None = None) -> list[dict[str, Any]]:
    p = pasta or pasta_downloads()
    return [{"nome": n, "bytes": s} for n, (s, _t) in _lista(p).items() if _parcial(n)]


def download(alvo: dict, estado: dict, *, agora: float | None = None) -> dict | None:
    agora = agora or time.time()
    pasta = Path(alvo.get("pasta") or pasta_downloads())
    nome = str(alvo.get("nome") or "")
    lista = _lista(pasta)
    parciais = {n: s for n, (s, _t) in lista.items() if _parcial(n)}
    if "antes" not in estado:
        estado["antes"] = {n: s for n, (s, _t) in lista.items() if not _parcial(n)}
        estado["t0"] = agora
    antes = estado["antes"]
    estado["viu"] = sorted(set(estado.get("viu", [])) | set(parciais))[-40:]
    novos = {n: s for n, (s, t) in lista.items()
             if not _parcial(n) and s > 0 and (n not in antes or (antes[n] != s and t >= estado["t0"] - 5))
             and not n.lower().endswith((".tmp", ".ini", ".lnk"))}
    certos = {n: s for n, s in novos.items() if combina(nome, n)}
    # Pediram um nome que não aparece no arquivo ("o filme"): com os parciais já encerrados, vale o que terminou.
    # Baixou tão rápido que nem se viu o parcial: espera uns segundos por um nome melhor e aceita.
    if not certos and novos and not parciais and (estado["viu"] or agora - estado.setdefault("outro_nome", agora) > 9):
        certos = novos
    anterior = estado.get("tam", {})
    estado["tam"] = certos
    for n, s in certos.items():
        companheiro = any(x.lower().startswith(n.lower()) for x in parciais)
        if anterior.get(n) == s and not companheiro:  # mesmo tamanho em duas olhadas e sem parcial do lado
            return {"pronto": True, "resumo": f"O download terminou: {n} ({tamanho(s)}).", "arquivo": str(pasta / n)}
    if parciais:
        estado.pop("sumiu", None)
        total = sum(parciais.values())
        if total != (estado.get("prog") or [0, -1])[1]:
            estado["prog"] = [agora, total]
        estado["andamento"] = f"baixando, {tamanho(total)} até agora"
        if agora - estado["prog"][0] > 600 and not estado.get("avisou_parado"):
            estado["avisou_parado"] = True
            return {"pronto": True, "falhou": True, "continua": True, "resumo": f"O download está parado há 10 minutos em {tamanho(total)}. Pode ter travado ou estar pausado."}
    elif estado["viu"] and not certos:
        if agora - estado.setdefault("sumiu", agora) > 12:
            estado["viu"] = []
            return {"pronto": True, "falhou": True, "resumo": "O download sumiu sem deixar o arquivo: foi cancelado ou deu erro."}
    else:
        estado["andamento"] = "nenhum download em andamento; aviso quando chegar um arquivo novo"
    return None


# ---------------------------------------------------------------- instalação
_UNINST = r"Software\Microsoft\Windows\CurrentVersion\Uninstall"
_INSTALADORES = re.compile(r"(^|[\W_])(setup|install(er|ar)?|instala\w*|msiexec|unins\w*)([\W_\d]|$)", re.I)


def _instalador(nome: str) -> bool:
    return bool(_INSTALADORES.search(re.sub(r"(?<=[a-z0-9])(?=[A-Z])", " ", nome)))  # DiscordSetup -> Discord Setup


def programas_instalados() -> dict[str, str]:
    import winreg
    out: dict[str, str] = {}
    for raiz, vis in ((winreg.HKEY_LOCAL_MACHINE, winreg.KEY_WOW64_64KEY), (winreg.HKEY_LOCAL_MACHINE, winreg.KEY_WOW64_32KEY), (winreg.HKEY_CURRENT_USER, 0)):
        try:
            with winreg.OpenKey(raiz, _UNINST, 0, winreg.KEY_READ | vis) as k:
                for i in range(winreg.QueryInfoKey(k)[0]):
                    try:
                        with winreg.OpenKey(k, winreg.EnumKey(k, i)) as s:
                            nome = str(winreg.QueryValueEx(s, "DisplayName")[0])
                            try:
                                ver = str(winreg.QueryValueEx(s, "DisplayVersion")[0])
                            except OSError:
                                ver = ""
                            out[nome] = ver
                    except OSError:
                        continue
        except OSError:
            continue
    return out


def processos() -> dict[int, str]:
    import psutil
    out = {}
    for p in psutil.process_iter(["name"]):
        out[p.pid] = str(p.info.get("name") or "")
    return out


def instalacao(alvo: dict, estado: dict, *, agora: float | None = None, lista=programas_instalados, procs=processos) -> dict | None:
    agora = agora or time.time()
    nome = str(alvo.get("nome") or "")
    atuais = lista()
    if "antes" not in estado:
        estado["antes"] = atuais
    antes = estado["antes"]
    novos = [n for n, v in atuais.items() if n not in antes or antes[n] != v]
    certos = [n for n in novos if combina(nome, n)] or ([] if nome else novos)
    rodando = [(p, n) for p, n in procs().items() if _instalador(n) and "msiexec" not in n.lower()
               and not n.lower().startswith(("trustedinstaller", "microsoftedgeupdate", "googleupdate"))]
    do_alvo = [n for _p, n in rodando if combina(nome, n)] if nome else [n for _p, n in rodando]
    if do_alvo:
        estado["instalador"] = do_alvo[0]
        estado.pop("fim", None)
    if certos:
        if do_alvo and agora - estado.setdefault("registrou", agora) < 600:
            estado["andamento"] = "quase: já registrou, falta o instalador fechar"
            return None
        return {"pronto": True, "resumo": f"Instalou: {certos[0]}."}
    if estado.get("instalador") and not do_alvo:
        if agora - estado.setdefault("fim", agora) > 8:
            return {"pronto": True, "falhou": True, "resumo": f"O instalador ({estado['instalador']}) fechou, mas não achei o programa novo na lista do Windows. Pode ter sido cancelado ou ser portátil."}
    estado["andamento"] = "instalador aberto" if do_alvo else "esperando a instalação"
    return None


# ---------------------------------------------------------------- programa abre/fecha
def janelas() -> list[dict[str, Any]]:
    u = ctypes.WinDLL("user32", use_last_error=True)
    out: list[dict[str, Any]] = []
    proto = ctypes.WINFUNCTYPE(wintypes.BOOL, wintypes.HWND, wintypes.LPARAM)

    def cada(hwnd, _l):
        if u.IsWindowVisible(hwnd):
            n = u.GetWindowTextLengthW(hwnd)
            if n:
                b = ctypes.create_unicode_buffer(n + 1)
                u.GetWindowTextW(hwnd, b, n + 1)
                pid = wintypes.DWORD()
                u.GetWindowThreadProcessId(hwnd, ctypes.byref(pid))
                out.append({"hwnd": int(hwnd), "titulo": b.value, "pid": pid.value})
        return True

    u.EnumWindows(proto(cada), 0)
    return out


def programa(alvo: dict, estado: dict, *, agora: float | None = None, procs=processos, jans=janelas) -> dict | None:
    agora = agora or time.time()
    nome, evento = str(alvo.get("nome") or ""), str(alvo.get("evento") or "fechar")
    vivos = {p: n for p, n in procs().items() if combina(nome, re.sub(r"\.exe$", "", n, flags=re.I))}
    titulos = [j["titulo"] for j in jans() if combina(nome, j["titulo"])]
    aberto = bool(vivos or titulos)
    if evento.startswith("abr"):
        if "antes" not in estado:
            estado["antes"] = aberto
        if aberto and not estado["antes"]:
            return {"pronto": True, "resumo": f"{nome} abriu."}
        estado["antes"] = aberto and estado["antes"]
        return None
    if aberto:
        estado["viu"], estado["andamento"] = True, "ainda aberto"
        estado.pop("fim", None)
        return None
    if estado.get("viu") and agora - estado.setdefault("fim", agora) >= 3:
        return {"pronto": True, "resumo": f"{nome} fechou."}
    if not estado.get("viu"):
        estado["andamento"] = "ainda não está aberto; aviso quando abrir e fechar"
    return None


# ---------------------------------------------------------------- arquivo / pasta
def _foto(caminho: Path, limite: int = 4000) -> dict[str, list[float]]:
    if caminho.is_file():
        st = os.stat(caminho)
        return {str(caminho): [st.st_size, st.st_mtime]}
    out: dict[str, list[float]] = {}
    for raiz, ds, fs in os.walk(caminho):
        ds[:] = [d for d in ds if d not in {"node_modules", ".git", "__pycache__", "venv"}]
        for f in fs:
            p = os.path.join(raiz, f)
            try:
                st = os.stat(p)
            except OSError:
                continue
            out[p] = [st.st_size, st.st_mtime]
            if len(out) >= limite:
                return out
    return out


def arquivo(alvo: dict, estado: dict, *, agora: float | None = None) -> dict | None:
    """evento: aparecer (nome/extensão opcional), mudar, sumir, terminar (parou de crescer)."""
    agora = agora or time.time()
    caminho = Path(os.path.expandvars(os.path.expanduser(str(alvo.get("caminho") or pasta_downloads()))))
    evento, nome = str(alvo.get("evento") or "aparecer"), str(alvo.get("nome") or "")
    serve = (lambda p: Path(p).suffix.lower() == nome.lower()) if nome.startswith(".") else (lambda p: combina(nome, Path(p).name))
    atual = {p: v for p, v in _foto(caminho).items() if serve(p)} if caminho.exists() else {}
    if "antes" not in estado:
        estado["antes"], estado["existia"] = atual, bool(atual)
        estado["ult"], estado["t_ult"] = atual, agora
        return None
    antes = estado["antes"]
    if evento == "sumir":
        if estado["existia"] and not atual:
            return {"pronto": True, "resumo": f"{nome or caminho.name} foi apagado ou movido."}
        return None
    novos = [p for p in atual if p not in antes]
    if atual != estado["ult"]:
        estado["ult"], estado["t_ult"] = atual, agora
        estado["mexeu"] = True
        estado["andamento"] = f"mexendo agora ({tamanho(sum(v[0] for v in atual.values()))})"
        return None
    quieto = agora - estado["t_ult"]
    if evento == "aparecer" and novos and quieto >= 2:
        extra = f" e mais {len(novos) - 1}" if len(novos) > 1 else ""
        return {"pronto": True, "resumo": f"Apareceu {Path(novos[0]).name}{extra}.", "arquivo": novos[0]}
    if evento == "mudar" and atual != antes and quieto >= 2:
        qual = next((p for p in atual if antes.get(p) != atual[p]), str(caminho))
        return {"pronto": True, "resumo": f"{Path(qual).name} mudou.", "arquivo": qual}
    if evento == "terminar" and estado.get("mexeu") and quieto >= float(alvo.get("calma") or 20):
        return {"pronto": True, "resumo": f"{Path(max(atual, key=lambda p: atual[p][1])).name if len(atual) == 1 else nome or caminho.name} parou de crescer em {tamanho(sum(v[0] for v in atual.values()))}: terminou."}
    return None


# ---------------------------------------------------------------- internet / computador
def tem_internet(timeout: float = 2.0) -> bool:
    for host in (("1.1.1.1", 53), ("8.8.8.8", 53)):
        try:
            socket.create_connection(host, timeout).close()
            return True
        except OSError:
            continue
    return False


def internet(alvo: dict, estado: dict, *, agora: float | None = None, teste=tem_internet) -> dict | None:
    evento, on = str(alvo.get("evento") or "voltar"), teste()
    estado["andamento"] = "com internet" if on else "sem internet"
    if evento.startswith("cai"):
        if not on:
            estado["fora"] = estado.get("fora", 0) + 1
            if estado["fora"] >= 2:
                return {"pronto": True, "resumo": "A internet caiu."}
        else:
            estado["fora"] = 0
        return None
    if not on:
        estado["caiu"] = True
    elif estado.get("caiu"):
        return {"pronto": True, "resumo": "A internet voltou."}
    return None


def uso_cpu() -> float:
    import psutil
    return float(psutil.cpu_percent(interval=1.0))


def computador(alvo: dict, estado: dict, *, agora: float | None = None, cpu=uso_cpu) -> dict | None:
    """evento: aliviar (processador abaixo do limite por um tempo) ou sobrecarregar; disco (espaço livre em GB abaixo)."""
    agora = agora or time.time()
    evento = str(alvo.get("evento") or "aliviar")
    if evento == "disco":
        import shutil
        livre = shutil.disk_usage(str(alvo.get("nome") or "C:\\")).free / 2**30
        estado["andamento"] = f"{livre:.0f} GB livres"
        return {"pronto": True, "resumo": f"O disco está com só {livre:.0f} GB livres."} if livre < float(alvo.get("limite") or 10) else None
    u, limite = cpu(), float(alvo.get("limite") or (30 if evento == "aliviar" else 90))
    estado["andamento"] = f"processador em {u:.0f}%"
    bate = u < limite if evento == "aliviar" else u > limite
    if not bate:
        estado.pop("t", None)
        return None
    if agora - estado.setdefault("t", agora) < float(alvo.get("calma") or 30):
        return None
    return {"pronto": True, "resumo": f"O computador aliviou: processador em {u:.0f}%." if evento == "aliviar" else f"O computador está sobrecarregado: processador em {u:.0f}%."}


# ---------------------------------------------------------------- jogo da Steam
def _bibliotecas_steam() -> list[Path]:
    try:
        import winreg
        with winreg.OpenKey(winreg.HKEY_CURRENT_USER, r"Software\Valve\Steam") as k:
            base = Path(winreg.QueryValueEx(k, "SteamPath")[0])
    except OSError:
        return []
    libs = [base]
    try:
        libs += [Path(p.replace("\\\\", "\\")) for p in re.findall(r'"path"\s+"([^"]+)"', (base / "steamapps" / "libraryfolders.vdf").read_text(encoding="utf-8", errors="replace"))]
    except OSError:
        pass
    return list({str(p).lower(): p for p in libs}.values())


def jogos_steam(libs: list[Path] | None = None) -> list[dict[str, Any]]:
    out = []
    for lib in libs if libs is not None else _bibliotecas_steam():
        for f in (lib / "steamapps").glob("appmanifest_*.acf"):
            try:
                t = f.read_text(encoding="utf-8", errors="replace")
            except OSError:
                continue
            campo = lambda k: (re.search(rf'"{k}"\s+"([^"]*)"', t) or [None, ""])[1]  # noqa: E731, B023
            out.append({"nome": campo("name"), "pronto": campo("StateFlags") == "4",
                        "baixado": int(campo("BytesDownloaded") or 0), "total": int(campo("BytesToDownload") or 0)})
    return out


def steam(alvo: dict, estado: dict, *, agora: float | None = None, lista=jogos_steam) -> dict | None:
    nome = str(alvo.get("nome") or "")
    jogos = [j for j in lista() if combina(nome, j["nome"])]
    pend = estado.setdefault("pendentes", {})
    for j in jogos:
        if not j["pronto"]:
            pend[j["nome"]] = True
            pct = f"{100 * j['baixado'] // j['total']}%" if j["total"] else "começando"
            estado["andamento"] = f"{j['nome']}: {pct}"
        elif pend.pop(j["nome"], None):
            return {"pronto": True, "resumo": f"{j['nome']} terminou de baixar na Steam e já dá para jogar."}
    return None


SENTIDOS = {"claude": claude, "download": download, "instalacao": instalacao, "programa": programa, "arquivo": arquivo,
            "internet": internet, "computador": computador, "steam": steam}
INTERVALO = {"claude": 3, "download": 3, "instalacao": 6, "programa": 3, "arquivo": 4, "internet": 6, "computador": 5, "steam": 8,
             "site": 60, "tela": 4, "mensagem": 3600}
