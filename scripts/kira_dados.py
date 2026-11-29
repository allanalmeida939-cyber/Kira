"""Separa o PROGRAMA da Kira dos DADOS do usuário (instalador, passo 2).

O programa fica na pasta de instalação (%LOCALAPPDATA%\\Programs\\Kira\\app). Tudo que a Kira grava enquanto roda
(memória, configurações, conversas, WhatsApp, logs, cache...) fica em %APPDATA%\\Kira\\dados (ou KIRA_DATA_DIR).
Cada pasta de dados do programa vira uma junção (atalho de pasta do Windows, sem precisar de administrador) apontando
para lá — o código continua gravando nos mesmos caminhos de sempre.

Roda antes de cada abertura (é rápido e não faz nada se já estiver tudo certo):
- pasta de verdade vinda do instalador (primeira vez ou atualização): o que for novo entra nos dados SEM sobrescrever o
  que o usuário já tem; depois a pasta vira junção;
- junção já existente: nada a fazer.
Desinstalar ou atualizar nunca apaga os dados do usuário.
"""
from __future__ import annotations

import os
import shutil
import subprocess
import sys
from pathlib import Path

APP = Path(__file__).resolve().parents[1]

# pastas onde a Kira grava enquanto roda (levantado em 2026-11-29 na Kira V8 do usuário)
DATA_DIRS = [
    "data", "configs", "memory/local", "memory/user_vault", "runtime", "cache", "logs", "logs_whatsapp", "artifacts", "outputs", "musics",
    "whatsapp_bridge/data",
    "agent/data", "agent/runtime/artifacts", "agent/runtime/manus", "agent/memory/local_memory", "agent/learning/data", "agent/outputs", "agent/Documents", "agent/databases",
    "agent/skills_chrome_profile",
    "models/brain",  # modelo do "cérebro" baixado na primeira vez
]


def data_root() -> Path:
    custom = os.getenv("KIRA_DATA_DIR", "").strip()
    if custom:
        return Path(custom)
    return Path(os.getenv("APPDATA") or Path.home() / "AppData" / "Roaming") / "Kira" / "dados"


def is_junction(path: Path) -> bool:
    try:
        return path.is_junction() if hasattr(path, "is_junction") else bool(os.readlink(path))
    except OSError:
        return False


def merge_missing(src: Path, dst: Path) -> None:
    """Copia de src para dst só o que dst ainda não tem (nunca sobrescreve dado do usuário)."""
    for item in src.rglob("*"):
        target = dst / item.relative_to(src)
        if item.is_dir():
            target.mkdir(parents=True, exist_ok=True)
        elif not target.exists():
            target.parent.mkdir(parents=True, exist_ok=True)
            shutil.copy2(item, target)


def make_junction(link: Path, target: Path) -> None:
    subprocess.run(["cmd", "/c", "mklink", "/J", str(link), str(target)], check=True, capture_output=True)


def link_all(app: Path = APP, root: Path | None = None) -> list[str]:
    root = root or data_root()
    done = []
    for rel in DATA_DIRS:
        link = app / rel
        target = root / rel
        target.mkdir(parents=True, exist_ok=True)
        if is_junction(link):
            continue
        if link.exists():
            merge_missing(link, target)
            shutil.rmtree(link)
        link.parent.mkdir(parents=True, exist_ok=True)
        make_junction(link, target)
        done.append(rel)
    return done


def unlink_all(app: Path = APP) -> int:
    """Desinstalar: tira só as junções (os dados do usuário em %APPDATA% ficam intactos)."""
    n = 0
    for rel in DATA_DIRS:
        link = app / rel
        if is_junction(link):
            os.rmdir(link)  # rmdir numa junção apaga o atalho, nunca o conteúdo
            n += 1
    return n


if __name__ == "__main__":
    if "--desligar" in sys.argv:
        print(f"KIRA_DADOS desligadas={unlink_all()}", file=sys.stderr)
        sys.exit(0)
    changed = link_all()
    print(f"KIRA_DADOS root={data_root()} ligadas={len(changed)}", file=sys.stderr)
