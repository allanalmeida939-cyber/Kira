"""Mãos da Kira no PC (2026-11-11): o usuário vê o monitor pelo celular e fala "Kira, clica no Salvar", "escreve bom dia
aí", "desce a página". Ela olha AQUELE monitor, acha o lugar (Gemini visão) e faz com o mouse/teclado de verdade.

Só roda por pedido explícito dele (ferramenta mexer_no_pc). O monitor padrão é o que ele está vendo no celular
(runtime/phone_viewing_monitor, gravado pelo /api/phone/pc-screen.mjpg).
"""

from __future__ import annotations
from services.kira_user import kira_user_name  # instalador: nome escolhido pelo usuário

import asyncio
import ctypes
import io
import json
import logging
import os
import time
from pathlib import Path
from typing import Any

logger = logging.getLogger("kira.app.pc_hands")
ROOT = Path(__file__).resolve().parents[1]
VIEWING_FILE = ROOT / "runtime" / "phone_viewing_monitor"
MODEL = os.getenv("KIRA_PC_HANDS_MODEL", "gemini-2.5-flash")
KEYS = {"enter", "tab", "esc", "backspace", "delete", "up", "down", "left", "right", "pageup", "pagedown", "home", "end", "space"}

PROMPT = f"""Você controla o mouse e o teclado deste monitor do PC do {kira_user_name()}. Pedido dele: "{{ask}}"
A imagem é o monitor inteiro. Responda SÓ JSON:
{{{{"acao": "clicar"|"duplo"|"direito"|"escrever"|"tecla"|"rolar"|"nada", "x": 0, "y": 0, "texto": "", "tecla": "", "rolar": 0, "explica": ""}}}}
- x e y de 0 a 1000 (proporção da largura/altura da imagem) no CENTRO do botão/campo/item pedido.
- escrever: clique antes no campo se ele não estiver ativo (aí acao="clicar" primeiro e explique; o {kira_user_name()} pede de novo) —
  se o campo já parece ativo, acao="escrever" com texto.
- tecla: uma de enter, tab, esc, backspace, delete, setas (up/down/left/right), pageup, pagedown, home, end, space;
  ou atalho como "ctrl+s".
- rolar: negativo desce, positivo sobe (ex.: -5).
- nada: se não achou o que ele pediu; em explica diga o que viu.
- explica: 1 frase curta do que vai fazer ("clico em Salvar, no canto de baixo")."""


def viewing_monitor() -> int:
    try:
        return int(VIEWING_FILE.read_text(encoding="utf-8").strip() or 1)
    except (OSError, ValueError):
        return 1


def set_viewing(monitor: int | None) -> None:
    try:
        if monitor:
            VIEWING_FILE.parent.mkdir(parents=True, exist_ok=True)
            VIEWING_FILE.write_text(str(int(monitor)), encoding="utf-8")
        else:
            VIEWING_FILE.unlink(missing_ok=True)
    except OSError:
        pass


def _grab(index: int) -> tuple[bytes, dict[str, int]]:
    import mss
    from PIL import Image

    with mss.mss() as shot:
        mons = shot.monitors
        if not 1 <= index < len(mons):
            raise ValueError(f"Não existe o monitor {index}.")
        rect = dict(mons[index])
        raw = shot.grab(rect)
    image = Image.frombytes("RGB", raw.size, raw.rgb)
    image.thumbnail((1600, 1600))
    out = io.BytesIO()
    image.save(out, "JPEG", quality=80)
    return out.getvalue(), rect


def _decide(jpeg: bytes, ask: str) -> dict[str, Any]:
    from google import genai
    from google.genai import types

    client = genai.Client(api_key=os.getenv("GOOGLE_API_KEY") or os.getenv("GEMINI_API_KEY"))
    for model in (MODEL, "gemini-flash-latest", "gemini-2.5-flash-lite"):
        try:
            reply = client.models.generate_content(
                model=model, contents=[types.Part.from_bytes(data=jpeg, mime_type="image/jpeg"), PROMPT.format(ask=ask)],
                config=types.GenerateContentConfig(response_mime_type="application/json", temperature=0.1))
            data = json.loads(reply.text or "{}")
            return data if isinstance(data, dict) else {}
        except Exception as exc:  # noqa: BLE001
            logger.info("PC_HANDS_MODEL_FAILED model=%s reason=%s", model, type(exc).__name__)
    return {"acao": "nada", "explica": "A visão não respondeu agora."}


def _point(plan: dict[str, Any], rect: dict[str, int]) -> tuple[int, int]:
    x = max(0.0, min(1000.0, float(plan.get("x") or 0))) / 1000.0
    y = max(0.0, min(1000.0, float(plan.get("y") or 0))) / 1000.0
    return int(rect["left"] + x * rect["width"]), int(rect["top"] + y * rect["height"])


def _act(plan: dict[str, Any], rect: dict[str, int]) -> str:
    import pyautogui

    try:  # coordenadas do mss são pixels reais: o processo precisa enxergar a tela sem escala
        ctypes.windll.shcore.SetProcessDpiAwareness(2)
    except Exception:  # noqa: BLE001 - já configurado
        pass
    pyautogui.FAILSAFE = False
    acao = str(plan.get("acao") or "nada").lower()
    if acao in {"clicar", "duplo", "direito"}:
        x, y = _point(plan, rect)
        pyautogui.click(x, y, clicks=2 if acao == "duplo" else 1, button="right" if acao == "direito" else "left")
        return f"{acao} em ({x}, {y})"
    if acao == "escrever":
        import pyperclip

        text = str(plan.get("texto") or "")[:2000]
        if plan.get("x") or plan.get("y"):
            pyautogui.click(*_point(plan, rect))
            time.sleep(0.2)
        old = ""
        try:
            old = pyperclip.paste()
        except Exception:  # noqa: BLE001
            pass
        pyperclip.copy(text)  # colar aceita acento e emoji (digitar tecla por tecla não)
        pyautogui.hotkey("ctrl", "v")
        time.sleep(0.3)
        try:
            pyperclip.copy(old)
        except Exception:  # noqa: BLE001
            pass
        return f"escreveu {len(text)} caracteres"
    if acao == "tecla":
        combo = [k.strip().lower() for k in str(plan.get("tecla") or "").split("+") if k.strip()]
        if not combo or not all(k in KEYS or k in {"ctrl", "alt", "shift", "win"} or len(k) == 1 for k in combo):
            return "tecla inválida"
        pyautogui.hotkey(*combo)
        return "apertou " + "+".join(combo)
    if acao == "rolar":
        cx, cy = rect["left"] + rect["width"] // 2, rect["top"] + rect["height"] // 2
        pyautogui.moveTo(cx, cy)
        pyautogui.scroll(int(float(plan.get("rolar") or -5)) * 120)
        return "rolou"
    return "nada"


async def do(ask: str, monitor: int = 0) -> dict[str, Any]:
    monitor = int(monitor or viewing_monitor())
    try:
        jpeg, rect = await asyncio.to_thread(_grab, monitor)
    except ValueError as exc:
        return {"ok": False, "fala": str(exc)}
    plan = await asyncio.to_thread(_decide, jpeg, ask)
    if str(plan.get("acao") or "nada") == "nada":
        return {"ok": False, "monitor": monitor, "fala": plan.get("explica") or "Não achei isso na tela."}
    done = await asyncio.to_thread(_act, plan, rect)
    logger.info("PC_HANDS_DONE monitor=%d acao=%s", monitor, plan.get("acao"))
    return {"ok": done not in {"nada", "tecla inválida"}, "monitor": monitor, "feito": done, "fala": plan.get("explica") or ""}


__all__ = ["do", "set_viewing", "viewing_monitor"]
