"""Porta que não fecha sozinha (2026-12-24).

No Windows, se alguém desiste da conexão no instante em que o servidor a aceita (PC lento, app fechado), o asyncio recebe
WinError 64 e FECHA a porta para sempre: a Kira seguia viva, mas ninguém mais falava com ela até reiniciar.
Aqui a conexão perdida é ignorada e o servidor continua aceitando as próximas.
"""

from __future__ import annotations

import asyncio
import sys

PASSAGEIROS = {64, 1236, 10053, 10054}  # rede sumiu, abortada, cancelada pelo outro lado


def instalar() -> bool:
    if sys.platform != "win32":
        return False
    from asyncio.windows_events import IocpProactor

    if getattr(IocpProactor.accept, "_kira", False):
        return True
    original = IocpProactor.accept

    def accept(self, listener):
        async def insistir():
            while True:
                try:
                    return await original(self, listener)
                except OSError as exc:
                    if getattr(exc, "winerror", 0) not in PASSAGEIROS or listener.fileno() == -1:
                        raise
        return asyncio.ensure_future(insistir(), loop=self._loop)

    accept._kira = True
    IocpProactor.accept = accept
    return True


__all__ = ["instalar"]
