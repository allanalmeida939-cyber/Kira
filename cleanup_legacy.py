"""
Move stacks legadas da Kira para _legacy/.

Nao executa automaticamente. Use manualmente quando quiser enxugar a arvore
apos validar o fluxo novo de boot/sessao.
"""

from __future__ import annotations

import shutil
from pathlib import Path

ROOT = Path(__file__).resolve().parent
LEGACY_DIR = ROOT / "_legacy"

LEGACY_FILES = [
    "interface/server.py",
    "agent/desktop_app.py",
    "agent/token_server.py",
    "agent/web/voice-ai-agent.html",
    "start_kira.bat",
    "launcher.py",
    "main.py",
]


def main() -> None:
    LEGACY_DIR.mkdir(parents=True, exist_ok=True)
    print("=" * 80)
    print("LIMPEZA DE CODIGO LEGADO")
    print("=" * 80)

    for relative_path in LEGACY_FILES:
        source = ROOT / relative_path
        if not source.exists():
            print(f"NAO_ENCONTRADO {relative_path}")
            continue

        destination = LEGACY_DIR / relative_path
        destination.parent.mkdir(parents=True, exist_ok=True)
        print(f"MOVENDO {relative_path} -> {destination.relative_to(ROOT)}")
        shutil.move(str(source), str(destination))

    print("=" * 80)
    print(f"Arquivos legados movidos para: {LEGACY_DIR}")
    print("Se algo quebrar, restaure os arquivos a partir de _legacy/.")
    print("=" * 80)


if __name__ == "__main__":
    main()
