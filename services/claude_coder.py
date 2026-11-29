"""A Kira programando com o Claude (2026-11-11, pedido do usuário): "Kira, corrige o painel X", "cria tal coisa em você".

Ela passa o pedido para o Claude Code do PC (`claude -p`, a conta já logada), que edita o código da própria Kira e
devolve um resumo; a Kira fala "pronto" com o que foi feito. Antes de cada tarefa fica um retrato do código
(`git stash create`, não mexe em nada) para "Kira, desfaz o que o Claude fez".
Uma tarefa por vez; no máximo 15 minutos. Histórico em data/claude_tarefas.jsonl (fora do git).
"""

from __future__ import annotations
from services.kira_user import kira_user_name  # instalador: nome escolhido pelo usuário

import asyncio
import json
import logging
import shutil
import subprocess
import time
from collections.abc import Awaitable, Callable
from pathlib import Path
from typing import Any

logger = logging.getLogger("kira.app.claude_coder")
ROOT = Path(__file__).resolve().parents[1]
LOG_FILE = ROOT / "data" / "claude_tarefas.jsonl"
TIMEOUT_S = 15 * 60
ALLOWED = "Read,Edit,Write,Grep,Glob,Bash(python:*),Bash(node:*),Bash(git diff:*),Bash(git status:*)"
PREFIX = (
    f"Você está trabalhando no projeto da Kira (assistente do {kira_user_name()}) A PEDIDO DELE, por voz, pela própria Kira. "
    "Faça exatamente o que ele pediu, no menor número de arquivos possível, sem quebrar o resto; se der, rode o teste "
    "do arquivo que mexeu (agent/venv/Scripts/python.exe -m pytest arquivo). Não faça commit. Não apague dados. "
    "No fim, responda SÓ em português simples, em até 3 frases, o que mudou e se precisa reiniciar a Kira. Pedido: "
)


def _git(*args: str) -> str:
    out = subprocess.run(["git", *args], cwd=ROOT, capture_output=True, text=True, timeout=60,
                         creationflags=getattr(subprocess, "CREATE_NO_WINDOW", 0))
    return (out.stdout or "").strip()


class ClaudeCoder:
    def __init__(self, notify: Callable[[str], Awaitable[None] | None]) -> None:
        self._notify = notify
        self.running: dict[str, Any] | None = None

    def _log(self, item: dict[str, Any]) -> None:
        LOG_FILE.parent.mkdir(parents=True, exist_ok=True)
        with LOG_FILE.open("a", encoding="utf-8") as fh:
            fh.write(json.dumps(item, ensure_ascii=False) + "\n")

    def start(self, pedido: str) -> dict[str, Any]:
        pedido = " ".join(str(pedido or "").split())[:3000]
        if not pedido:
            return {"ok": False, "fala": "Diga o que o Claude tem que fazer."}
        if self.running:
            return {"ok": False, "fala": f"O Claude ainda está fazendo: {self.running['pedido'][:80]}. Espere terminar."}
        exe = shutil.which("claude.cmd") or shutil.which("claude")
        if not exe:
            return {"ok": False, "fala": "O Claude Code não está instalado neste PC."}
        snapshot = _git("stash", "create") or _git("rev-parse", "HEAD")
        self._untracked = set(_git("ls-files", "--others", "--exclude-standard").splitlines())
        self.running = {"pedido": pedido, "inicio": time.time(), "retrato": snapshot}
        asyncio.ensure_future(self._run(exe, pedido, snapshot))
        logger.info("CLAUDE_TASK_STARTED chars=%d", len(pedido))
        return {"ok": True, "fala": "Passei para o Claude. Quando ele terminar eu te aviso (pode levar alguns minutos)."}

    async def _run(self, exe: str, pedido: str, snapshot: str) -> None:
        started = time.time()
        summary, ok = "", False
        try:
            proc = await asyncio.create_subprocess_exec(
                exe, "-p", PREFIX + pedido, "--output-format", "json", "--permission-mode", "acceptEdits",
                "--allowedTools", ALLOWED, cwd=str(ROOT), stdout=asyncio.subprocess.PIPE, stderr=asyncio.subprocess.PIPE,
                creationflags=getattr(subprocess, "CREATE_NO_WINDOW", 0))
            out, err = await asyncio.wait_for(proc.communicate(), TIMEOUT_S)
            data = json.loads(out.decode("utf-8", "replace") or "{}")
            summary = str(data.get("result") or "").strip()
            ok = proc.returncode == 0 and not data.get("is_error")
            if not summary:
                summary = (err.decode("utf-8", "replace") or "sem resposta")[-300:]
        except asyncio.TimeoutError:
            summary = "Passou de 15 minutos e eu parei."
        except Exception as exc:  # noqa: BLE001
            summary = f"Deu erro ao chamar o Claude ({type(exc).__name__})."
        changed = _git("diff", "--name-only", snapshot) if snapshot else ""
        new_files = set(_git("ls-files", "--others", "--exclude-standard").splitlines()) - getattr(self, "_untracked", set())
        changed = chr(10).join([*changed.splitlines(), *sorted(new_files)])
        self._log({"quando": time.strftime("%Y-%m-%d %H:%M"), "pedido": pedido, "ok": ok, "resumo": summary[:2000],
                   "retrato": snapshot, "arquivos": changed.splitlines()[:50], "segundos": int(time.time() - started)})
        logger.info("CLAUDE_TASK_DONE ok=%s files=%d secs=%d", ok, len(changed.splitlines()), int(time.time() - started))
        self.running = None
        text = ("Pronto, o Claude terminou: " if ok else "O Claude não conseguiu terminar: ") + summary[:400]
        try:
            result = self._notify(text)
            if asyncio.iscoroutine(result):
                await result
        except Exception:  # noqa: BLE001
            pass

    def undo(self) -> dict[str, Any]:
        """Volta os arquivos que a última tarefa mexeu ao retrato de antes (arquivos novos que ela criou são apagados)."""
        if self.running:
            return {"ok": False, "fala": "Espere o Claude terminar antes de desfazer."}
        try:
            last = json.loads(LOG_FILE.read_text(encoding="utf-8").strip().splitlines()[-1])
        except (OSError, ValueError, IndexError):
            return {"ok": False, "fala": "Não achei nenhuma tarefa do Claude para desfazer."}
        snap, files = last.get("retrato"), last.get("arquivos") or []
        if not snap or not files:
            return {"ok": False, "fala": "A última tarefa não mudou arquivos."}
        tracked = set(_git("ls-tree", "-r", "--name-only", snap).splitlines())
        for name in files:
            if name in tracked:
                _git("checkout", snap, "--", name)
            else:
                (ROOT / name).unlink(missing_ok=True)
        self._log({**last, "desfeito": True, "quando_desfeito": time.strftime("%Y-%m-%d %H:%M")})
        return {"ok": True, "fala": f"Desfiz a última tarefa do Claude ({len(files)} arquivo(s)). Reinicie a Kira para valer."}


__all__ = ["ClaudeCoder"]
