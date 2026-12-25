"""Forma da Kira na interface WPF: 'orb' (orbe de plasma) ou 'humanoide'. 2026-12-22.

Quem decide é a própria Kira (ferramenta mudar_forma do Gemini) ou o usuário pedindo. A WPF lê a forma junto do estado
da voz (/api/quickbar/voz, a cada 0,35 s) e a cena se transforma. Sessão encerrada = volta para orb.
"""

from __future__ import annotations

import threading
import time

FORMS = ("orb", "humanoide")
_lock = threading.Lock()
_state = {"forma": "orb", "seq": 0, "desde": time.time(), "motivo": "", "por": ""}
MIN_NA_FORMA_S = 120.0   # a vontade dela não fica piscando de uma forma para a outra
RESPEITA_S = 600.0       # o usuário (ou ela, falando) escolheu: o coração não desfaz logo em seguida


def get_form() -> dict:
    with _lock:
        return dict(_state)


def set_form(forma: str, motivo: str = "", por: str = "") -> dict:
    """por="coracao": troca que nasceu do que ela sentiu; respeita quem escolheu há pouco. Outros valores trocam sempre."""
    forma = str(forma or "").strip().lower()
    if forma in {"humano", "humana", "corpo", "pessoa", "humanoid"}:
        forma = "humanoide"
    if forma in {"orbe", "plasma", "bola", "esfera"}:
        forma = "orb"
    if forma not in FORMS:
        raise ValueError("forma deve ser 'orb' ou 'humanoide'")
    with _lock:
        mudou = _state["forma"] != forma
        if por == "coracao" and mudou and _state["por"]:
            espera = MIN_NA_FORMA_S if _state["por"] == "coracao" else RESPEITA_S
            if time.time() - _state["desde"] < espera:
                return {**_state, "mudou": False, "segurou": True}
        if mudou:
            _state.update(forma=forma, seq=_state["seq"] + 1, desde=time.time(), motivo=str(motivo or "")[:120])
        if por != "coracao" and motivo != "sessao encerrada":  # confirmar a mesma forma também é escolha
            _state.update(por=por or "escolha", desde=time.time())
        elif mudou:
            _state["por"] = por
        return {**_state, "mudou": mudou}
