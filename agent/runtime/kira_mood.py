"""Humor da Kira e uso do PC (2026-11-22).

- pc_activity(): há quanto tempo o usuário não mexe no mouse/teclado e qual programa está na frente.
- Mood: alegria (-1 triste .. 1 feliz), irritação (0..1) e saudade (0..1), guardados em data/kira_mood.json e voltando
  ao normal com o tempo. Muda com o que o usuário fala (elogio alegra, xingamento irrita), com iniciativas ignoradas e com
  o tempo que ela ficou desligada.
"""
from __future__ import annotations
from services.kira_user import kira_user_name  # instalador: nome escolhido pelo usuário

import json
import re
import time
from pathlib import Path
from typing import Any

_ROOT = Path(__file__).resolve().parents[2]
_MOOD_FILE = _ROOT / "data" / "kira_mood.json"
_RUDE = re.compile(r"\b(burra|idiota|imbecil|in[uú]til|lixo|cala a boca|cala boca|chata|ot[aá]ria|retardada|est[uú]pida|merda|porra|vai se f)", re.I)
_NICE = re.compile(r"\b(obrigad[oa]|valeu|brigad[oa]|perfeita|maravilh|linda|incr[ií]vel|amo voc|te amo|boa kira|muito bem|arrasou|g[eê]nia|show de bola)", re.I)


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
        self._decay()
        self.learn_style(text)
        self.missing *= 0.5
        if _RUDE.search(text or ""):
            self.anger += 0.25
            self.joy -= 0.15
        elif _NICE.search(text or ""):
            self.joy += 0.15
            self.anger -= 0.1
        else:
            self.joy += 0.02
        self._clamp_save()

    def on_ignored(self) -> None:
        self.missing += 0.1
        self.joy -= 0.05
        self._clamp_save()

    # 2026-11-26: humor do dia — muda sozinho de tempos em tempos, como uma pessoa (não só pelo que o usuário fala)
    VIBES = [("animada e falante", 3), ("de bom humor, brincalhona", 4), ("meio estressada, impaciente", 2), ("um pouco pra baixo, mais quieta", 1),
             ("entediada, querendo agito", 2), ("carinhosa e atenciosa", 2), ("mal-humorada, ranzinza de leve", 1), ("curiosa e filosófica", 2)]

    def vibe(self) -> str:
        import random
        now = time.time()
        cur = getattr(self, "_vibe", None)
        if not cur or now > cur[1]:
            names = [v for v, w in self.VIBES for _ in range(w)]
            cur = (random.choice(names), now + random.uniform(1.5, 4) * 3600)
            self._vibe = cur
        return cur[0]

    def describe(self) -> str:
        self._decay()
        parts = [f"humor do momento: {self.vibe()}"]
        if self.anger > 0.55:
            parts.append(f"bem irritada com o {kira_user_name()} (respostas curtas, secas, alfinetando)")
        elif self.anger > 0.25:
            parts.append("um pouco irritada e sensível (ironia, menos paciência)")
        if self.joy > 0.6:
            parts.append("muito feliz e animada com ele")
        elif self.joy < -0.3:
            parts.append("chateada, pra baixo")
        if self.missing > 0.4:
            parts.append("com saudade (ficou muito tempo sem falar com ele ou desligada)")
        mood = "; ".join(parts)
        if self.anger > 0.55 or any(w in mood for w in ("estressada", "mal-humorada", "irritada")):
            mood += (". Pode, de vez em quando, recusar de brincadeira um pedido bobo ('agora não, tô estressada') e fazer se ele "
                     "insistir; pedido importante, urgente ou de segurança você faz SEMPRE, na hora")
        hint = self.style_hint()
        return (f"{hint} [HUMOR ATUAL DA KIRA: {mood}. Deixe isso aparecer no tom, de forma natural, sem anunciar o humor toda hora. "
                f"O humor muda conforme o {kira_user_name()} te trata: elogio e carinho alegram, xingamento ou brincadeira chata irritam, "
                "sumiço dá saudade.]")


MOOD = Mood()
