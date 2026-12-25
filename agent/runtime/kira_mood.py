"""Humor da Kira e uso do PC (2026-11-22).

- pc_activity(): há quanto tempo o usuário não mexe no mouse/teclado e qual programa está na frente.
- Mood: o jeito de falar do usuário aprendido com o tempo (data/kira_mood.json). O que ela sente mora em
  services/sentimentos.py desde 2026-12-24.
"""
from __future__ import annotations
from services.kira_user import kira_user_name  # instalador: nome escolhido pelo usuário

import json
import os
import re
import time
from pathlib import Path
from typing import Any

_ROOT = Path(__file__).resolve().parents[2]
_MOOD_FILE = _ROOT / "data" / "kira_mood.json"


MOUSE_DELA = _ROOT / "runtime" / "kira_mouse_dela"  # tocado enquanto ela usa o PC; dentro: a última vez que um humano mexeu


def _so_humano(idle: float, agora: float) -> float:
    """O mouse que ELA mexe numa missão não é o usuário voltando: conta desde a última vez que alguém de verdade mexeu."""
    try:
        meu_ate = MOUSE_DELA.stat().st_mtime
        if agora - idle <= meu_ate + 12:
            return max(idle, agora - float(MOUSE_DELA.read_text(encoding="utf-8")))
    except (OSError, ValueError):
        pass
    return idle


def usando_o_pc(usando: bool) -> None:
    """Chamado de tempos em tempos enquanto uma missão roda; False = o usuário interrompeu (o mouse agora é dele)."""
    agora = time.time()
    if not usando:
        MOUSE_DELA.unlink(missing_ok=True)
        return
    humano = agora - pc_activity()["idle_s"] if not MOUSE_DELA.exists() or agora - MOUSE_DELA.stat().st_mtime > 60 else None
    if humano is None:
        os.utime(MOUSE_DELA)
    else:
        MOUSE_DELA.parent.mkdir(parents=True, exist_ok=True)
        MOUSE_DELA.write_text(str(humano), encoding="utf-8")


def pc_activity() -> dict[str, Any]:
    info: dict[str, Any] = {"idle_s": 0.0, "app": "", "title": ""}
    try:
        import ctypes
        from ctypes import wintypes

        class _LII(ctypes.Structure):
            _fields_ = [("cbSize", wintypes.UINT), ("dwTime", wintypes.DWORD)]

        lii = _LII(cbSize=ctypes.sizeof(_LII))
        if ctypes.windll.user32.GetLastInputInfo(ctypes.byref(lii)):
            info["idle_s"] = max(0.0, (ctypes.windll.kernel32.GetTickCount() - lii.dwTime) / 1000.0)
            info["idle_s"] = _so_humano(info["idle_s"], time.time())
        hwnd = ctypes.windll.user32.GetForegroundWindow()
        buf = ctypes.create_unicode_buffer(256)
        ctypes.windll.user32.GetWindowTextW(hwnd, buf, 256)
        info["title"] = buf.value
        pid = wintypes.DWORD()
        ctypes.windll.user32.GetWindowThreadProcessId(hwnd, ctypes.byref(pid))
        try:
            import psutil

            info["app"] = psutil.Process(pid.value).name().replace(".exe", "")
        except Exception:  # noqa: BLE001
            pass
    except Exception:  # noqa: BLE001
        pass
    return info


class Mood:
    def __init__(self, path: Path = _MOOD_FILE) -> None:
        self.path = path
        self.joy, self.anger, self.missing, self.t = 0.2, 0.0, 0.0, time.time()
        # 2026-11-29 (instalador): jeito do usuário aprendido com o tempo (médias móveis 0..1 do que ele fala)
        self.style = {"palavrao": 0.0, "brincadeira": 0.0, "formal": 0.0, "curto": 0.0, "n": 0}
        try:
            d = json.loads(path.read_text(encoding="utf-8"))
            self.joy, self.anger, self.missing, self.t = float(d["joy"]), float(d["anger"]), float(d["missing"]), float(d["t"])
            self.style.update({k: v for k, v in (d.get("style") or {}).items() if k in self.style})
        except Exception:  # noqa: BLE001
            pass

    def _decay(self) -> None:
        k = 0.5 ** max(0.0, (time.time() - self.t) / 3600)  # metade a cada hora
        self.joy = 0.2 + (self.joy - 0.2) * k
        self.anger *= k
        self.t = time.time()

    def _clamp_save(self) -> None:
        self.joy = max(-1.0, min(1.0, self.joy))
        self.anger = max(0.0, min(1.0, self.anger))
        self.missing = max(0.0, min(1.0, self.missing))
        try:
            self.path.parent.mkdir(parents=True, exist_ok=True)
            self.path.write_text(json.dumps({"joy": self.joy, "anger": self.anger, "missing": self.missing, "t": self.t, "style": self.style}), encoding="utf-8")
        except Exception:  # noqa: BLE001
            pass

    def on_boot(self, off_seconds: float) -> None:
        self._decay()
        if off_seconds > 6 * 3600:
            self.missing += min(0.6, off_seconds / (48 * 3600))
        self._clamp_save()

    def learn_style(self, text: str) -> None:
        """Como o usuário fala (palavrão, brincadeira, formalidade, mensagens curtas): cada fala puxa 5% a média."""
        t = (text or "").strip().lower()
        if len(t) < 2:
            return
        seen = {
            "palavrao": bool(re.search(r"\b(porra|caralho|merda|puta|foda|fdp|krl|pqp|vsf|desgra[cç]a)", t)),
            "brincadeira": bool(re.search(r"(k{3,}|(ha){2,}|rs{2,}|kkk|hehe|😂|🤣|zoeira|brincadeira)", t)),
            "formal": bool(re.search(r"\b(por favor|por gentileza|senhora|obrigado pela|poderia|gostaria)\b", t)),
            "curto": len(t.split()) <= 4,
        }
        for key, hit in seen.items():
            self.style[key] = self.style[key] * 0.95 + (0.05 if hit else 0.0)
        self.style["n"] = int(self.style.get("n") or 0) + 1

    def style_hint(self) -> str:
        st = self.style
        if int(st.get("n") or 0) < 15:
            return ""  # ainda conhecendo o usuário
        notes = []
        if st["palavrao"] > 0.25:
            notes.append("fala palavrão à vontade (pode responder no mesmo nível, sem ofender)")
        if st["brincadeira"] > 0.3:
            notes.append("é brincalhão (gosta de zoeira e piada)")
        if st["formal"] > 0.3:
            notes.append("é mais formal e educado (pegue mais leve na zoeira)")
        if st["curto"] > 0.6:
            notes.append("escreve curto e direto (responda curto também)")
        return ("[JEITO DO USUÁRIO, aprendido com o tempo: " + "; ".join(notes) + ". Espelhe isso naturalmente, dentro da sua personalidade.]") if notes else ""

    def on_user_text(self, text: str) -> None:
        self.learn_style(text)  # só o jeito de falar dele; o que ela sente vem de entender a conversa
        self._clamp_save()

    def on_ignored(self) -> None:
        self.missing += 0.1
        self.joy -= 0.05
        self._clamp_save()

    def describe(self) -> str:
        """2026-12-24: o humor não é mais sorteado nem sai de lista de palavras: é o que ela sente (services/sentimentos.py)."""
        try:
            from services.sentimentos import CORACAO
            sente = CORACAO.descrever()
        except Exception:  # noqa: BLE001 - sentir é extra
            sente = ""
        return " ".join(x for x in (self.style_hint(), sente) if x)


MOOD = Mood()
