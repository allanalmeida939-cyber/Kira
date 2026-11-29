"""Atualização automática pelo GitHub (passo 17 do instalador).

Como funciona:
  - A versão instalada fica em VERSION (ex.: 1.0.0).
  - No GitHub (allanalmeida939-cyber/Kira) cada atualização é uma "release" com a tag vX.Y.Z e dois arquivos:
      atualizacao.json  -> {"versao", "notas", "completa", "sha256", "remover": [...]}
      kira-atualizacao-X.Y.Z.zip -> só os arquivos de código que mudaram desde a versão anterior
    A release "instalador" guarda o instalador completo (para quem vai instalar do zero).
  - A Kira olha as releases 3 min depois de abrir e de 6 em 6 horas. Achou versão nova = a WPF mostra o aviso.
  - "Atualizar agora": baixa os pacotes de TODAS as versões que faltam (em ordem), confere o sha256 de cada um,
    monta tudo numa pasta de preparo e chama o scripts/kira_aplicar_atualizacao.ps1, que fecha a Kira, guarda cópia
    do que vai ser trocado, aplica, abre a Kira e, se ela não ficar pronta em 5 min, volta a versão anterior.
  - Versão marcada "completa" (Python/Node/.NET mudaram): baixa o instalador da release "instalador" e roda ele.
  - Os dados do usuário (%APPDATA%\\Kira\\dados) nunca são tocados.
"""
from __future__ import annotations

import hashlib
import json
import logging
import os
import shutil
import subprocess
import time
import zipfile
from pathlib import Path
from typing import Any

logger = logging.getLogger("kira.app.updater")

APP = Path(__file__).resolve().parents[1]
REPO = os.getenv("KIRA_UPDATE_REPO", "allanalmeida939-cyber/Kira")
API = f"https://api.github.com/repos/{REPO}"
WORK = Path(os.getenv("APPDATA") or Path.home() / "AppData" / "Roaming") / "Kira" / "atualizacao"
RESULT = WORK / "resultado.json"
CHECK_EVERY_S = 6 * 3600

_state: dict[str, Any] = {"checked_at": 0.0, "pendentes": [], "erro": "", "aplicando": False, "progresso": ""}


def current_version() -> str:
    try:
        return (APP / "VERSION").read_text(encoding="utf-8").strip() or "0.0.0"
    except OSError:
        return "0.0.0"


def _parse(v: str) -> tuple[int, ...]:
    try:
        return tuple(int(x) for x in v.strip().lstrip("vV").split("."))
    except ValueError:
        return ()


def _get_json(url: str, timeout: float = 20.0) -> Any:
    import httpx

    r = httpx.get(url, timeout=timeout, follow_redirects=True, headers={"Accept": "application/vnd.github+json", "User-Agent": "Kira-atualizador"})
    r.raise_for_status()
    return r.json()


def _download(url: str, dest: Path) -> None:
    import httpx

    dest.parent.mkdir(parents=True, exist_ok=True)
    tmp = dest.with_suffix(dest.suffix + ".parte")
    with httpx.stream("GET", url, timeout=60.0, follow_redirects=True, headers={"User-Agent": "Kira-atualizador"}) as r:
        r.raise_for_status()
        total = int(r.headers.get("content-length") or 0)
        got = 0
        with tmp.open("wb") as f:
            for chunk in r.iter_bytes(1 << 20):
                f.write(chunk)
                got += len(chunk)
                if total:
                    _state["percent"] = got * 100 // total
                    _state["progresso"] = f"Baixando a versão nova: {got * 100 // total}% ({got >> 20} de {max(1, total >> 20)} MB)"
    tmp.replace(dest)


def _sha256(path: Path) -> str:
    h = hashlib.sha256()
    with path.open("rb") as f:
        for chunk in iter(lambda: f.read(1 << 20), b""):
            h.update(chunk)
    return h.hexdigest()


def check(force: bool = False) -> dict[str, Any]:
    """Lista as versões mais novas que a instalada (mais antiga primeiro)."""
    if not force and time.time() - _state["checked_at"] < 600:
        return status()
    mine = _parse(current_version())
    try:
        releases = _get_json(f"{API}/releases?per_page=60")
        pend = []
        for rel in releases:
            tag = str(rel.get("tag_name") or "")
            ver = _parse(tag)
            if not ver or rel.get("draft") or rel.get("prerelease") or ver <= mine:
                continue
            assets = {a["name"]: a["browser_download_url"] for a in rel.get("assets") or []}
            if "atualizacao.json" not in assets:
                continue
            pend.append({"versao": tag.lstrip("vV"), "assets": assets, "notas": str(rel.get("body") or "").strip()[:1500]})
        pend.sort(key=lambda p: _parse(p["versao"]))
        _state.update(pendentes=pend, erro="", checked_at=time.time())
    except Exception as exc:  # noqa: BLE001 - sem internet: tenta depois
        _state.update(erro=type(exc).__name__, checked_at=time.time())
    return status()


def status() -> dict[str, Any]:
    pend = _state["pendentes"]
    last = {}
    try:
        last = json.loads(RESULT.read_text(encoding="utf-8"))
    except (OSError, ValueError):
        pass
    return {
        "versao": current_version(),
        "disponivel": bool(pend),
        "nova": pend[-1]["versao"] if pend else "",
        "notas": "\n\n".join(f"Versão {p['versao']}:\n{p['notas']}" for p in pend if p["notas"])[:3000],
        "aplicando": _state["aplicando"],
        "progresso": _state["progresso"],
        "percent": int(_state.get("percent") or 0),
        "erro": _state["erro"],
        "ultimo_resultado": last,
    }


def apply() -> dict[str, Any]:
    """Baixa, confere e manda aplicar. A Kira fecha e reabre sozinha."""
    if _state["aplicando"]:
        return status()
    if not _state["pendentes"]:
        check(force=True)
    pend = list(_state["pendentes"])
    if not pend:
        return {**status(), "erro": "nada_novo"}
    _state.update(aplicando=True, erro="", progresso="Preparando...")
    try:
        stage = WORK / "preparo"
        shutil.rmtree(stage, ignore_errors=True)
        stage.mkdir(parents=True)
        remover: set[str] = set()
        for p in pend:
            info_path = WORK / f"atualizacao-{p['versao']}.json"
            _download(p["assets"]["atualizacao.json"], info_path)
            info = json.loads(info_path.read_text(encoding="utf-8"))
            if info.get("completa"):
                return _apply_full(p)
            name = f"kira-atualizacao-{p['versao']}.zip"
            zpath = WORK / name
            _download(p["assets"][name], zpath)
            if _sha256(zpath) != str(info.get("sha256") or "").lower():
                raise RuntimeError(f"pacote {p['versao']} corrompido (sha256 diferente)")
            with zipfile.ZipFile(zpath) as z:
                for member in z.namelist():  # nunca escreve fora da pasta de preparo
                    target = (stage / member).resolve()
                    if not str(target).startswith(str(stage.resolve())):
                        raise RuntimeError("pacote com caminho inválido")
                z.extractall(stage)
                for member in z.namelist():
                    remover.discard(member.replace("\\", "/"))
            for r in info.get("remover") or []:
                rel_path = str(r).replace("\\", "/")
                remover.add(rel_path)
                (stage / rel_path).unlink(missing_ok=True)  # versão anterior tinha trazido e esta apagou
            zpath.unlink(missing_ok=True)
        (stage / "VERSION").write_text(pend[-1]["versao"], encoding="utf-8")
        (WORK / "remover.json").write_text(json.dumps(sorted(remover)), encoding="utf-8")
        _state.update(percent=100, progresso="Pronto! A Kira vai fechar e abrir de novo já atualizada (uns 30 s).")
        _launch_applier(stage)
        return status()
    except Exception as exc:  # noqa: BLE001
        logger.warning("UPDATE_FAILED reason=%s", exc)
        _state.update(aplicando=False, erro=str(exc)[:200], progresso="")
        return status()


def _apply_full(p: dict) -> dict[str, Any]:
    """Atualização grande: baixa o instalador completo da release 'instalador' e roda em modo silencioso."""
    rel = _get_json(f"{API}/releases/tags/instalador")
    assets = {a["name"]: a["browser_download_url"] for a in rel.get("assets") or []}
    dest = WORK / "instalador"
    shutil.rmtree(dest, ignore_errors=True)
    exe = None
    for name, url in assets.items():
        if name.lower().startswith("instalar") and name.lower().endswith((".exe", ".bin")):
            _download(url, dest / name)
            if name.lower().endswith(".exe"):
                exe = dest / name
    if exe is None:
        raise RuntimeError("instalador não encontrado no GitHub")
    _state["progresso"] = "Instalando a versão nova..."
    subprocess.Popen([str(exe), "/SILENT", "/SUPPRESSMSGBOXES", "/CLOSEAPPLICATIONS"], cwd=str(dest), creationflags=0x00000008)  # DETACHED
    return status()


def _launch_applier(stage: Path) -> None:
    """2026-11-29: roda como tarefa agendada do Windows (fora da árvore de processos da Kira). Antes era filho do
    servidor: ao fechar a Kira para trocar os arquivos, o Windows podia matar o aplicador junto e a Kira não voltava."""
    script = APP / "scripts" / "kira_aplicar_atualizacao.ps1"
    worker = WORK / "aplicar.ps1"  # roda uma cópia: o original pode ser trocado pela própria atualização
    shutil.copy2(script, worker)
    args = ["powershell.exe", "-NoProfile", "-ExecutionPolicy", "Bypass", "-WindowStyle", "Hidden", "-File", str(worker),
            "-App", str(APP), "-Preparo", str(stage), "-Trabalho", str(WORK)]
    runner = WORK / "aplicar.cmd"
    runner.write_text("@echo off\r\n" + subprocess.list2cmdline(args) + "\r\n", encoding="mbcs")
    task = "KiraAtualizar"
    try:
        subprocess.run(["schtasks", "/Create", "/TN", task, "/TR", f'"{runner}"', "/SC", "ONCE", "/ST", "00:00", "/SD", "01/01/2030",
                        "/RL", "LIMITED", "/IT", "/F"], check=True, capture_output=True, timeout=20, creationflags=0x08000000)
        subprocess.run(["schtasks", "/Run", "/TN", task], check=True, capture_output=True, timeout=20, creationflags=0x08000000)
        logger.info("UPDATE_APPLIER_STARTED via=schtasks")
        return
    except Exception as exc:  # noqa: BLE001 - sem agendador: processo solto (tenta sair do "job" da Kira)
        logger.info("UPDATE_SCHTASKS_FAILED reason=%s", exc)
    flags = 0x00000008 | 0x00000200 | 0x08000000  # DETACHED_PROCESS | NEW_PROCESS_GROUP | CREATE_NO_WINDOW
    try:
        subprocess.Popen(args, creationflags=flags | 0x01000000, cwd=str(WORK), close_fds=True)  # + BREAKAWAY_FROM_JOB
    except OSError:
        subprocess.Popen(args, creationflags=flags, cwd=str(WORK), close_fds=True)


async def loop() -> None:
    import asyncio

    await asyncio.sleep(180)
    while True:
        try:
            await asyncio.to_thread(check, True)
        except Exception:  # noqa: BLE001
            pass
        await asyncio.sleep(CHECK_EVERY_S)


__all__ = ["apply", "check", "current_version", "loop", "status"]
