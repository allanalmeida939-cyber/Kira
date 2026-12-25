"""Ver a tela: captura (mss) + elementos clicáveis da janela da frente (UI Automation), numerados na imagem."""

from __future__ import annotations

import base64
import ctypes
import io
import os
from ctypes import wintypes
from dataclasses import dataclass, field

import mss
from PIL import Image, ImageDraw, ImageFont

user32 = ctypes.WinDLL("user32", use_last_error=True)
MAX_EDGE = 1280          # lado maior da imagem mandada ao modelo (menos tokens, mais rápido)
MAX_ELEMENTS = 70        # elementos numerados por passo

# processos da própria Kira: a missão nunca mexe neles
KIRA_PROCS = {"kirawpf.exe", "qtwebengineprocess.exe", "msedgewebview2.exe"}

_CLICKABLE = {
    50000: "botão", 50004: "campo", 50005: "link", 50002: "caixa", 50003: "lista", 50007: "item",
    50011: "menu", 50009: "menu", 50019: "aba", 50018: "aba", 50024: "item", 50031: "botão", 50013: "opção",
    50008: "item", 50023: "item", 50030: "documento", 50020: "texto", 50025: "item", 50006: "item",
}


@dataclass
class Elemento:
    n: int
    tipo: str
    nome: str
    x: int  # centro, pixels reais da tela
    y: int
    w: int
    h: int


@dataclass
class Visao:
    imagem_b64: str
    largura: int          # tamanho da imagem mandada
    altura: int
    escala: float         # pixels reais por pixel da imagem
    origem: tuple[int, int]
    janela: str
    processo: str
    elementos: list[Elemento] = field(default_factory=list)

    def para_tela(self, x: float, y: float) -> tuple[int, int]:
        """2026-12-22: x,y do modelo vêm na escala 0-1000 (padrão do Gemini; em pixels ele errava: clicava em y=970 numa
        imagem de 720 de altura e desenhava em cima da barra do Paint). 0,0 = canto superior esquerdo; 1000,1000 = inferior direito."""
        ix, iy = x * self.largura / 1000.0, y * self.altura / 1000.0
        return int(self.origem[0] + ix * self.escala), int(self.origem[1] + iy * self.escala)

    def para_mil(self, px: int, py: int) -> tuple[float, float]:
        """Ponto real da tela -> escala 0-1000 (inverso de para_tela)."""
        return ((px - self.origem[0]) / self.escala * 1000.0 / self.largura,
                (py - self.origem[1]) / self.escala * 1000.0 / self.altura)


def _dpi_aware() -> None:
    try:
        ctypes.windll.shcore.SetProcessDpiAwareness(2)
    except Exception:
        try:
            user32.SetProcessDPIAware()
        except Exception:
            pass


_dpi_aware()


def janela_da_frente() -> tuple[int, str, str]:
    hwnd = user32.GetForegroundWindow()
    # a faixa/anel da própria missão (este processo) nunca conta como "janela da frente": pega a de baixo
    meu = os.getpid()
    for _ in range(30):
        pid0 = wintypes.DWORD()
        user32.GetWindowThreadProcessId(hwnd, ctypes.byref(pid0))
        t0 = ctypes.create_unicode_buffer(64)
        user32.GetWindowTextW(hwnd, t0, 64)
        # 2026-12-23: a barra rápida da Kira (mostra o KiraSky) também não conta: pegava o foco e o Paint "sumia"
        if (pid0.value != meu and not t0.value.startswith("Kira - Barra")) or not hwnd:
            break
        hwnd = user32.GetWindow(hwnd, 2)  # GW_HWNDNEXT
        while hwnd and not user32.IsWindowVisible(hwnd):
            hwnd = user32.GetWindow(hwnd, 2)
    buf = ctypes.create_unicode_buffer(256)
    user32.GetWindowTextW(hwnd, buf, 256)
    pid = wintypes.DWORD()
    user32.GetWindowThreadProcessId(hwnd, ctypes.byref(pid))
    return int(hwnd or 0), buf.value, nome_processo(pid.value)


def nome_processo(pid: int) -> str:
    try:
        import psutil
        return psutil.Process(pid).name().lower()
    except Exception:
        return ""


def processo_no_ponto(x: int, y: int) -> str:
    hwnd = user32.WindowFromPoint(wintypes.POINT(int(x), int(y)))
    root = user32.GetAncestor(hwnd, 2) or hwnd
    pid = wintypes.DWORD()
    user32.GetWindowThreadProcessId(root, ctypes.byref(pid))
    return nome_processo(pid.value)


_IUIA = None


def _uia():
    global _IUIA
    if _IUIA is None:
        from pywinauto.uia_defines import IUIA
        _IUIA = IUIA()
    return _IUIA


def elementos_da_janela(hwnd: int, limite_tela: tuple[int, int, int, int]) -> list[Elemento]:
    """Botões, campos, links, abas... visíveis na janela da frente (cache de uma vez só: rápido)."""
    if not hwnd:
        return []
    try:
        ia = _uia()
        iuia, ui = ia.iuia, ia.UIA_dll
        cache = iuia.CreateCacheRequest()
        for prop in (ui.UIA_NamePropertyId, ui.UIA_ControlTypePropertyId, ui.UIA_BoundingRectanglePropertyId,
                     ui.UIA_IsOffscreenPropertyId, ui.UIA_IsEnabledPropertyId):
            cache.AddProperty(prop)
        root = iuia.ElementFromHandleBuildCache(hwnd, cache)
        cond = iuia.CreateAndCondition(iuia.ControlViewCondition,
                                       iuia.CreatePropertyCondition(ui.UIA_IsOffscreenPropertyId, False))
        arr = root.FindAllBuildCache(ui.TreeScope_Descendants, cond, cache)
    except Exception:
        return []
    l, t, r, b = limite_tela
    out: list[Elemento] = []
    vistos: set[tuple[int, int]] = set()
    for i in range(min(arr.Length, 1500)):
        try:
            el = arr.GetElement(i)
            ct = int(el.CachedControlType)
            if ct not in _CLICKABLE or not el.CachedIsEnabled:
                continue
            rc = el.CachedBoundingRectangle
            w, h = rc.right - rc.left, rc.bottom - rc.top
            if w < 4 or h < 4 or w * h > (r - l) * (b - t) * 0.6:
                continue
            cx, cy = (rc.left + rc.right) // 2, (rc.top + rc.bottom) // 2
            if not (l <= cx < r and t <= cy < b):
                continue
            chave = (cx // 6, cy // 6)
            if chave in vistos:
                continue
            nome = "".join(ch for ch in str(el.CachedName or "") if not 0xE000 <= ord(ch) <= 0xF8FF).strip().replace("\n", " ")
            if not nome and ct not in (50004, 50030):
                continue
            vistos.add(chave)
            out.append(Elemento(0, _CLICKABLE[ct], nome[:60], cx, cy, w, h))
        except Exception:
            continue
    out.sort(key=lambda e: (e.y // 20, e.x))
    out = out[:MAX_ELEMENTS]
    for k, e in enumerate(out, 1):
        e.n = k
    return out


def _fonte():
    for nome in ("segoeuib.ttf", "arialbd.ttf"):
        try:
            return ImageFont.truetype(nome, 13)
        except Exception:
            continue
    return ImageFont.load_default()


def _monitor_da_janela(sct, hwnd: int) -> dict:
    """O monitor onde está a janela da frente (o usuário tem dois); sem janela, o principal."""
    rc = wintypes.RECT()
    if hwnd and user32.GetWindowRect(hwnd, ctypes.byref(rc)):
        cx, cy = (rc.left + rc.right) // 2, (rc.top + rc.bottom) // 2
        for mon in sct.monitors[1:]:
            if mon["left"] <= cx < mon["left"] + mon["width"] and mon["top"] <= cy < mon["top"] + mon["height"]:
                return mon
    return sct.monitors[1]


def _regua(img: Image.Image) -> None:
    """2026-12-22: régua nas bordas na MESMA escala das coordenadas (0-1000): marca a cada 100, com número, e marquinhas
    a cada 50 — para o modelo acertar x,y ao clicar, desenhar e arrastar."""
    d = ImageDraw.Draw(img)
    f = _fonte()
    W, H = img.width, img.height
    for v in range(50, 1000, 50):
        x, y = round(v * W / 1000), round(v * H / 1000)
        big = v % 100 == 0
        L = 9 if big else 4
        d.line([x, 0, x, L], fill=(0, 200, 255), width=2)
        d.line([x, H - L, x, H], fill=(0, 200, 255), width=2)
        d.line([0, y, L, y], fill=(0, 200, 255), width=2)
        d.line([W - L, y, W, y], fill=(0, 200, 255), width=2)
        if big:
            d.text((x + 2, H - 20), str(v), fill=(0, 200, 255), font=f)
            d.text((W - 34, y + 1), str(v), fill=(0, 200, 255), font=f)


def ver(marcar: bool = True) -> Visao:
    hwnd, titulo, proc = janela_da_frente()
    with mss.mss() as sct:
        mon = _monitor_da_janela(sct, hwnd)
        shot = sct.grab(mon)
    img = Image.frombytes("RGB", shot.size, shot.rgb)
    origem = (mon["left"], mon["top"])
    try:  # 2026-12-23: janela mudando no meio da leitura = "NULL COM pointer" derrubava a missão; segue só com a imagem
        els = [] if proc in KIRA_PROCS else elementos_da_janela(
            hwnd, (mon["left"], mon["top"], mon["left"] + mon["width"], mon["top"] + mon["height"]))
    except Exception:  # noqa: BLE001
        els = []
    escala = max(img.width, img.height) / MAX_EDGE if max(img.width, img.height) > MAX_EDGE else 1.0
    if escala != 1.0:
        img = img.resize((round(img.width / escala), round(img.height / escala)), Image.BILINEAR)
    if marcar and els:
        d = ImageDraw.Draw(img)
        f = _fonte()
        for e in els:
            x, y = (e.x - origem[0]) / escala, (e.y - origem[1]) / escala
            hw, hh = e.w / escala / 2, e.h / escala / 2
            d.rectangle([x - hw, y - hh, x + hw, y + hh], outline=(255, 0, 200), width=1)
            tag = str(e.n)
            tw = 8 * len(tag) + 4
            d.rectangle([x - hw, y - hh, x - hw + tw, y - hh + 15], fill=(255, 0, 200))
            d.text((x - hw + 2, y - hh), tag, fill=(255, 255, 255), font=f)
    if marcar:
        _regua(img)
    buf = io.BytesIO()
    img.save(buf, "JPEG", quality=62)
    return Visao(base64.b64encode(buf.getvalue()).decode(), img.width, img.height, escala, origem, titulo, proc, els)
