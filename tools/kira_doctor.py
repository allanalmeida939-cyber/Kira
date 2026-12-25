"""Médico da Kira (2026-11-16, pedido do usuário): se ela não abrir ou travar, ela mesma se conserta.

Fica rodando escondido (um só por vez). A cada 20 s pergunta ao servidor se está vivo (/api/boot/state). Se ficar sem
resposta ou sem ficar pronta por 3 minutos seguidos:
  1. junta o fim dos registros e um retrato de onde o servidor está parado (py-spy);
  2. guarda a versão atual (git stash create) e passa tudo para o Claude Code consertar o código (sem janela);
  3. reabre a Kira; ela volta com a sessão iniciada e fala o que aconteceu e que consertou.
No máximo 2 consertos a cada 6 horas (nunca entra em ciclo). Registro em logs/Backend/kira_doctor.log.
Uso: python tools/kira_doctor.py   (o kira_app abre sozinho ao iniciar)
"""

from __future__ import annotations
from services.kira_user import kira_user_name  # instalador: nome escolhido pelo usuário

import json
import os
import shutil
import subprocess
import sys
import time
import urllib.request
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
LOGS = ROOT / "logs" / "Backend"
LOG = LOGS / "kira_doctor.log"
PID_FILE = ROOT / "runtime" / "kira_doctor.pid"
STATE = ROOT / "data" / "kira_doctor.json"
AFTER_RESTART = ROOT / "data" / "coder_after_restart.json"
STUCK_S = 180
MAX_FIXES, WINDOW_S = 2, 6 * 3600
FLAGS = 0x00000008 | 0x00000200 | 0x08000000  # sem console, grupo próprio, sem janela


def log(text: str) -> None:
    LOGS.mkdir(parents=True, exist_ok=True)
    with LOG.open("a", encoding="utf-8") as fh:
        fh.write(f"{time.strftime('%Y-%m-%d %H:%M:%S')} {text}\n")


def boot_state() -> dict | None:
    try:
        with urllib.request.urlopen("http://127.0.0.1:3000/api/boot/state", timeout=8) as resp:
            return json.loads(resp.read().decode("utf-8"))
    except Exception:  # noqa: BLE001
        return None


def already_running() -> bool:
    try:
        pid = int(PID_FILE.read_text().strip())
    except (OSError, ValueError):
        return False
    if pid == os.getpid():
        return False
    out = subprocess.run(["tasklist", "/FI", f"PID eq {pid}", "/FO", "CSV", "/NH"], capture_output=True, text=True, check=False, creationflags=0x08000000)
    return str(pid) in out.stdout and "python" in out.stdout.lower()


def tail(path: Path, chars: int = 6000) -> str:
    try:
        return path.read_text(encoding="utf-8", errors="replace")[-chars:]
    except OSError:
        return ""


def evidence() -> str:
    parts = []
    outputs = sorted(LOGS.glob("backend_output_*.log"), key=lambda p: p.stat().st_mtime)
    backends = sorted(LOGS.glob("backend_2*.log"), key=lambda p: p.stat().st_mtime)
    for label, files in (("SAÍDA DO SERVIDOR", outputs), ("REGISTRO DO SERVIDOR", backends)):
        if files:
            parts.append(f"=== {label} ({files[-1].name}, final) ===\n{tail(files[-1])}")
    spy = ROOT / "agent" / "venv" / "Scripts" / "py-spy.exe"
    pid = server_pid()
    if spy.is_file() and pid:
        out = subprocess.run([str(spy), "dump", "--pid", str(pid)], capture_output=True, text=True, timeout=60, check=False, creationflags=0x08000000)
        parts.append(f"=== ONDE O SERVIDOR ESTÁ PARADO (py-spy, pid {pid}) ===\n{out.stdout[-8000:]}")
    return "\n\n".join(parts) or "(sem registros)"


def server_pid() -> int:
    out = subprocess.run(["netstat", "-ano"], capture_output=True, text=True, errors="replace", check=False, creationflags=0x08000000).stdout
    preso = 0
    for line in out.splitlines():
        cols = line.split()
        if len(cols) >= 5 and cols[1].endswith(":3000"):
            if cols[3] == "LISTENING":
                return int(cols[4])
            if cols[3] == "ESTABLISHED":
                preso = int(cols[4])  # 2026-12-24: vivo mas sem escutar (porta fechada): também é ele
    return preso


def fecha_travado(pid: int) -> None:
    """Fecha o servidor travado e os filhos dele, MENOS o médico (que é filho dele: taskkill /T fechava os dois)."""
    import psutil

    eu = {os.getpid(), *(p.pid for p in psutil.Process().parents())} - {pid}
    try:
        velho = psutil.Process(pid)
        alvos = [p for p in velho.children(recursive=True) if p.pid not in eu]
        pai = velho.parent()  # o python.exe da venv é só um lançador do verdadeiro
        alvos += [velho, *([pai] if pai and "python" in pai.name().lower() else [])]
    except psutil.Error:
        return
    for p in alvos:
        try:
            p.kill()
        except psutil.Error:
            pass


def allowed() -> bool:
    try:
        fixes = [t for t in json.loads(STATE.read_text()).get("fixes", []) if time.time() - t < WINDOW_S]
    except (OSError, ValueError):
        fixes = []
    return len(fixes) < MAX_FIXES


def note_fix() -> None:
    try:
        fixes = [t for t in json.loads(STATE.read_text()).get("fixes", []) if time.time() - t < WINDOW_S]
    except (OSError, ValueError):
        fixes = []
    STATE.parent.mkdir(parents=True, exist_ok=True)
    STATE.write_text(json.dumps({"fixes": [*fixes, time.time()]}))


def heal(reason: str) -> None:
    log(f"a Kira {reason}: chamando o conserto")
    note_fix()
    proof = evidence()
    restore = subprocess.run(["git", "stash", "create"], cwd=ROOT, capture_output=True, text=True, check=False, creationflags=0x08000000).stdout.strip()
    prompt = (
        f"A Kira (assistente de voz do {kira_user_name()}; servidor kira_app.py na porta 3000, agente em agent/, telas em interface/) "
        f"{reason}. Descubra a causa pelos registros abaixo e CORRIJA o código com a menor mudança possível. Não apague "
        "dados, não faça commit, não reinicie a Kira (eu reinicio depois). Rode só os testes dos arquivos que mexer, um "
        "por vez, com agent\\venv\\Scripts\\python.exe. Se o problema não for de código (internet, conta, PC), não mude "
        "nada e explique. Responda em português simples; a ÚLTIMA linha deve ser 'RESUMO: <uma frase, primeira pessoa, "
        "como a Kira falando, dizendo o que deu errado e o que consertou>'.\n\n" + proof
    )
    exe = shutil.which("claude.cmd") or shutil.which("claude")
    summary = ""
    if exe:
        try:
            out = subprocess.run([exe, "-p", "--output-format", "json", "--dangerously-skip-permissions", "--model", "opus", "--effort", "medium"], input=prompt, cwd=ROOT,
                                 capture_output=True, text=True, encoding="utf-8", errors="replace", timeout=1500,
                                 creationflags=0x08000000)
            result = str(json.loads(out.stdout or "{}").get("result") or "")
            summary = result.split("RESUMO:")[-1].strip() if "RESUMO:" in result else result.strip()[-300:]
        except (subprocess.SubprocessError, ValueError, OSError) as exc:
            log(f"conserto falhou: {type(exc).__name__}")
    else:
        log("Claude Code não encontrado")
    log(f"conserto: {summary[:300] or '(sem resumo)'}")
    AFTER_RESTART.parent.mkdir(parents=True, exist_ok=True)
    AFTER_RESTART.write_text(json.dumps({
        "fala": (f"Voltei! Deu um problema para eu {'ligar' if 'abr' in reason else 'funcionar'}. {summary} " if summary else
                 "Voltei! Deu um problema comigo e eu me reiniciei. ") + "Dá uma olhada se está tudo certo.",
        "restore": restore, "t": time.time()}, ensure_ascii=False), encoding="utf-8")
    # 2026-11-22: fecha a cópia travada antes de reabrir (senão ficam duas e a nova também trava)
    hung = server_pid()
    if hung:
        fecha_travado(hung)
        log(f"fechei a cópia travada (pid {hung})")
        time.sleep(3)
    subprocess.Popen(["cmd.exe", "/d", "/c", str(ROOT / "scripts" / "restart_kira.cmd")], cwd=str(ROOT), creationflags=0x00000008 | 0x00000200,
                     stdin=subprocess.DEVNULL, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL, close_fds=True)
    log("reabrindo a Kira")


def main() -> int:
    if already_running():
        return 0
    PID_FILE.parent.mkdir(parents=True, exist_ok=True)
    PID_FILE.write_text(str(os.getpid()))
    log("médico ligado")
    bad_since: float | None = None
    started = time.time()
    while True:
        time.sleep(20)
        state = boot_state()
        ok = bool(state and state.get("ready"))
        if ok:
            bad_since = None
            continue
        if (ROOT / "runtime" / "kira_closed_by_user").exists() and not server_pid():
            log("Kira fechada por você: médico desligando")  # fechou de propósito: nada a consertar
            return 0
        bad_since = bad_since or time.time()
        if time.time() - bad_since < STUCK_S:
            continue
        opening = ROOT / "runtime" / "kira_opening"
        if opening.exists() and time.time() - opening.stat().st_mtime < 240:
            continue  # 2026-11-22: alguém está abrindo a Kira agora: não abre outra (duas cópias travavam o servidor)
        if not allowed():
            log("travada de novo, mas já consertei 2 vezes nas últimas 6 h: não mexo mais")
            bad_since = time.time() + 3600
            continue
        heal("não abriu (ficou mais de 3 minutos sem ficar pronta)" if state else "travou: o servidor parou de responder")
        bad_since = None
        started = time.time()
        time.sleep(240)  # deixa reabrir com calma


if __name__ == "__main__":
    sys.exit(main())
