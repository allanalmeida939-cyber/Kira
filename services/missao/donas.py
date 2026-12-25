"""De quem é cada janela (2026-12-24): a Kira só fecha o que ELA abriu.

Numa atividade própria ela viu uma janela "estranha" na frente e apertou Ctrl+W: podia ser trabalho do usuário. Agora tudo que
já estava aberto antes, ou apareceu sem ela ter pedido, é dos outros. Exceção: o usuário mandou fechar.
"""

from __future__ import annotations

import ctypes
import re
from ctypes import wintypes
from typing import Any

FECHAM = {"alt+f4", "ctrl+w", "ctrl+f4", "ctrl+shift+w", "ctrl+shift+f4"}
_MANDOU_FECHAR = re.compile(r"\b(fech\w*|encerr\w*|finaliz\w*|sai[ra]?|mat[ae]r?)\b", re.I)
RECUSA = ("essa janela não é sua (já estava aberta ou apareceu sem você pedir; pode ser trabalho dele). Não feche: deixe como está e "
          "volte para a sua clicando nela ou com alt+tab")


def _janelas() -> dict[int, dict[str, Any]]:
    from services.vigias_sentidos import janelas

    return {j["hwnd"]: j for j in janelas()}


class Donas:
    def __init__(self, objetivo: str = "", propria: bool = False, listar=_janelas) -> None:
        self._listar = listar
        self.livre = not propria and bool(_MANDOU_FECHAR.search(objetivo))
        self.antes = set(listar())
        self.minhas: set[int] = set()
        self.pids: set[int] = set()
        self.pedidos: list[str] = []
        self.abas = 0
        self._fotografia = set(self.antes)

    def antes_de(self, acao: dict) -> None:
        self._fotografia = set(self._listar())

    def depois_de(self, acao: dict) -> None:
        """O que surgiu DURANTE a ação dela é dela."""
        novas = {h: j for h, j in self._listar().items() if h not in self._fotografia and h not in self.antes}
        self.minhas |= set(novas)
        self.pids |= {j["pid"] for j in novas.values()}
        if str(acao.get("tipo") or "").startswith("abrir_"):
            self.pedidos.append(str(acao.get("texto") or ""))
            if acao["tipo"] == "abrir_endereco" and not novas:
                self.abas += 1

    def minha(self, hwnd: int) -> bool:
        from services.vigias_sentidos import combina

        if hwnd in self.minhas:
            return True
        if hwnd in self.antes:
            return False
        j = self._listar().get(hwnd)  # programa que demorou para abrir, ou aviso/diálogo de um programa dela
        return bool(j and (j["pid"] in self.pids or any(p and combina(p, j["titulo"]) for p in self.pedidos)))

    def recusa(self, acao: dict, hwnd: int, no_x: bool = False) -> str:
        """Motivo para NÃO executar, ou ''."""
        teclas = str(acao.get("teclas") or acao.get("texto") or "").lower().replace(" ", "")
        fecha = (acao.get("tipo") == "tecla" and teclas in FECHAM) or no_x
        if not fecha or self.livre or self.minha(hwnd):
            return ""
        if teclas == "ctrl+w" and self.abas > 0:  # aba que ela mesma abriu no navegador que já estava aberto
            self.abas -= 1
            return ""
        return RECUSA


def no_x_da_janela(hwnd: int, x: int, y: int) -> bool:
    """O clique cai no X (canto superior direito) da janela?"""
    r = wintypes.RECT()
    if not hwnd or not ctypes.windll.user32.GetWindowRect(hwnd, ctypes.byref(r)):
        return False
    return r.right - 60 <= x <= r.right and r.top - 8 <= y <= r.top + 40


__all__ = ["Donas", "RECUSA", "no_x_da_janela"]
