"""Vigia de atualização (2026-11-16): depois que a Kira se altera e reinicia, espera ela abrir de novo.

Se em 4 minutos o servidor não responder "pronto", volta os arquivos para a versão de antes (a referência que o
gerenciador de trabalhos guardou com `git stash create`) e reabre a Kira, que avisa por voz que voltou atrás.
Uso: python tools/kira_update_guard.py <ref>
"""

from __future__ import annotations

import json
import subprocess
import sys
import time
import urllib.request
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
AFTER_RESTART = ROOT / "data" / "coder_after_restart.json"
LOG = ROOT / "logs" / "Backend" / "update_guard.log"


def log(text: str) -> None:
    LOG.parent.mkdir(parents=True, exist_ok=True)
    with LOG.open("a", encoding="utf-8") as fh:
        fh.write(f"{time.strftime('%Y-%m-%d %H:%M:%S')} {text}\n")


def ready() -> bool:
    try:
        with urllib.request.urlopen("http://127.0.0.1:3000/api/boot/state", timeout=3) as resp:
            return bool(json.loads(resp.read().decode("utf-8")).get("ready"))
    except Exception:  # noqa: BLE001
        return False


def main() -> int:
    ref = sys.argv[1] if len(sys.argv) > 1 else ""
    log(f"vigiando a reabertura ref={ref[:12]}")
    time.sleep(20)  # a Kira velha ainda está fechando
    deadline = time.time() + 240
    while time.time() < deadline:
        if ready():
            log("abriu normalmente")
            return 0
        time.sleep(5)
    if not ref:
        log("não abriu e não há versão anterior guardada")
        return 1
    log("não abriu: voltando para a versão anterior")
    subprocess.run(["git", "checkout", ref, "--", "."], cwd=ROOT, capture_output=True, check=False, creationflags=0x08000000)
    AFTER_RESTART.write_text(json.dumps({
        "fala": "Opa, a alteração que eu fiz deu problema para abrir, então voltei para a versão anterior. "
                "Quer que eu tente de outro jeito?", "restore": "", "t": time.time()}, ensure_ascii=False), encoding="utf-8")
    flags = 0x00000008 | 0x00000200  # DETACHED_PROCESS | CREATE_NEW_PROCESS_GROUP
    subprocess.Popen(["cmd.exe", "/d", "/c", str(ROOT / "scripts" / "restart_kira.cmd")], cwd=str(ROOT), creationflags=flags,
                     stdin=subprocess.DEVNULL, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL, close_fds=True)
    log("reabrindo a Kira na versão anterior")
    return 2


if __name__ == "__main__":
    raise SystemExit(main())
