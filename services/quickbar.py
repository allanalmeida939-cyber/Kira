"""Barra Rápida da Kira (2026-11-15): pílula neon grudada na borda do monitor, por cima de qualquer programa.

A janela é criada pelo kira_app (pywebview, sem borda, sempre na frente, fora da barra de tarefas). Aqui ficam:
- a configuração (configs/quickbar.json): borda, posição, botões escolhidos, iniciar com o Windows;
- o encaixe na borda (a página pede o tamanho; o Python move/redimensiona a janela);
- as janelas abertas do Windows (lista e ações conferidas) e ações simples do PC (mudo, bloquear, área de trabalho).
"""
from __future__ import annotations
from services.kira_user import kira_user_name  # instalador: nome escolhido pelo usuário
from services.kira_user import kira_user_name  # instalador: nome do usuário (antes 'o usuário' fixo)

import ctypes
import json
import threading
import winreg
from ctypes import wintypes
from pathlib import Path
from typing import Any, Callable

from fastapi import Body, FastAPI, HTTPException, Request

ROOT = Path(__file__).resolve().parents[1]
CONFIG_PATH = ROOT / "configs" / "quickbar.json"
RUN_KEY = r"Software\Microsoft\Windows\CurrentVersion\Run"
RUN_NAME = "KiraAssistente"
# 2026-11-24: a WPF e a interface padrao (o Kira WPF.bat sobe a Kira escondida e abre a WPF)
RUN_VALUE = f'cmd /c start "Kira" /min "{ROOT / "Kira WPF.bat"}" --autostart'
EDGES = ("top", "bottom", "left", "right")
ALL_BUTTONS = ("mic", "screen", "webcam", "music", "mute", "animations", "transcription", "tv", "desktop", "lock", "godseye")
DEFAULTS: dict[str, Any] = {"edge": "top", "pos": 0.5, "start_with_kira": True, "buttons": ["mic", "screen", "webcam"], "size": [600, 380],
                            "over_kira": False, "no_overlap": [],
                            # 2026-11-16: aba "Barra rápida" nas configurações da Kira
                            "tabs": ["conversa", "lembretes", "casa", "musica", "whatsapp", "instagram", "janelas", "olho", "ajustes"],
                            "first_tab": "conversa", "scale": "m", "neon": "#a26bff", "rainbow": True, "fox": True,
                            "autohide": 0, "hover_open": False, "close_outside": False, "hide_fullscreen": True,
                            "hotkey": "ctrl+alt+k", "badges": True, "show_clock": False, "show_music": False,
                            "show_voice": True, "monitor": 0}
ALL_TABS = ("conversa", "lembretes", "casa", "musica", "whatsapp", "instagram", "janelas", "olho", "ajustes")
HOTKEYS = {"off": None, "ctrl+alt+k": (0x0001 | 0x0002, 0x4B), "ctrl+space": (0x0002, 0x20),
           "win+alt+k": (0x0008 | 0x0001, 0x4B), "ctrl+shift+q": (0x0002 | 0x0004, 0x51)}
SCALES = ("p", "m", "g")
# 2026-11-16 (o usuário): fechada é uma faixa fina, da altura de um cabeçalho de janela
COLLAPSED = (200, 30)  # comprimento ao longo da borda x espessura
RADIUS_SMALL, RADIUS_BIG = 14, 16
EXPANDED = (600, 380)
SIZE_MIN, SIZE_MAX = (420, 280), (1200, 860)
_lock = threading.RLock()
user32 = ctypes.windll.user32
_u32 = ctypes.WinDLL("user32", use_last_error=True)  # cópia própria com tipos certos (não mexe no windll compartilhado)
_u32.SetWindowPos.argtypes = [wintypes.HWND, wintypes.HWND, ctypes.c_int, ctypes.c_int, ctypes.c_int, ctypes.c_int, wintypes.UINT]
_u32.SetWindowPos.restype = wintypes.BOOL
_u32.SetWindowRgn.argtypes = [wintypes.HWND, wintypes.HANDLE, wintypes.BOOL]
_gdi = ctypes.WinDLL("gdi32", use_last_error=True)
_gdi.CreateRoundRectRgn.argtypes = [ctypes.c_int] * 6
_gdi.CreateRoundRectRgn.restype = wintypes.HANDLE


def load() -> dict[str, Any]:
    try:
        data = json.loads(CONFIG_PATH.read_text(encoding="utf-8"))
    except Exception:  # noqa: BLE001
        data = {}
    cfg = {**DEFAULTS, **(data if isinstance(data, dict) else {})}
    cfg["edge"] = cfg["edge"] if cfg["edge"] in EDGES else "top"
    cfg["pos"] = min(1.0, max(0.0, float(cfg.get("pos") or 0.5)))
    cfg["buttons"] = [b for b in cfg.get("buttons") or [] if b in ALL_BUTTONS][:6]
    cfg["no_overlap"] = sorted({str(a).lower()[:60] for a in cfg.get("no_overlap") or [] if str(a).strip()})
    cfg["over_kira"] = bool(cfg.get("over_kira"))
    try:
        w, h = (int(v) for v in cfg.get("size") or EXPANDED)
    except (TypeError, ValueError):
        w, h = EXPANDED
    cfg["size"] = [min(SIZE_MAX[0], max(SIZE_MIN[0], w)), min(SIZE_MAX[1], max(SIZE_MIN[1], h))]
    cfg["tabs"] = [t for t in cfg.get("tabs") or [] if t in ALL_TABS] or list(DEFAULTS["tabs"])
    if "ajustes" not in cfg["tabs"]:
        cfg["tabs"].append("ajustes")  # sempre dá para voltar às opções
    cfg["first_tab"] = cfg["first_tab"] if cfg.get("first_tab") in cfg["tabs"] else cfg["tabs"][0]
    cfg["scale"] = cfg["scale"] if cfg.get("scale") in SCALES else "m"
    neon = str(cfg.get("neon") or "")
    cfg["neon"] = neon if len(neon) == 7 and neon.startswith("#") else "#a26bff"
    cfg["hotkey"] = cfg["hotkey"] if cfg.get("hotkey") in HOTKEYS else "ctrl+alt+k"
    try:
        cfg["autohide"] = max(0, min(60, int(cfg.get("autohide") or 0)))
        cfg["monitor"] = max(0, int(cfg.get("monitor") or 0))
    except (TypeError, ValueError):
        cfg["autohide"], cfg["monitor"] = 0, 0
    for key in ("rainbow", "fox", "hover_open", "close_outside", "hide_fullscreen", "badges", "show_clock", "show_music",
                "show_voice"):
        cfg[key] = bool(cfg.get(key))
    cfg["start_with_windows"] = kira_starts_with_windows()
    return cfg


def save(patch: dict[str, Any]) -> dict[str, Any]:
    with _lock:
        cfg = load()
        for key in ("edge", "pos", "start_with_kira", "buttons", "size", "over_kira", "no_overlap", *[k for k in DEFAULTS
                    if k not in ("edge", "pos", "start_with_kira", "buttons", "size", "over_kira", "no_overlap")]):
            if key in patch:
                cfg[key] = patch[key]
        if "start_with_windows" in patch:
            set_kira_starts_with_windows(bool(patch["start_with_windows"]))
        cfg.pop("start_with_windows", None)
        CONFIG_PATH.parent.mkdir(parents=True, exist_ok=True)
        CONFIG_PATH.write_text(json.dumps(cfg, ensure_ascii=False, indent=2), encoding="utf-8")
    return load()


def kira_starts_with_windows() -> bool:
    try:
        with winreg.OpenKey(winreg.HKEY_CURRENT_USER, RUN_KEY) as key:
            winreg.QueryValueEx(key, RUN_NAME)
            return True
    except OSError:
        return False


def set_kira_starts_with_windows(on: bool) -> None:
    with winreg.OpenKey(winreg.HKEY_CURRENT_USER, RUN_KEY, 0, winreg.KEY_SET_VALUE) as key:
        if on:
            winreg.SetValueEx(key, RUN_NAME, 0, winreg.REG_SZ, RUN_VALUE)
        else:
            try:
                winreg.DeleteValue(key, RUN_NAME)
            except OSError:
                pass


class _MonitorInfo(ctypes.Structure):
    _fields_ = [("cbSize", wintypes.DWORD), ("rcMonitor", wintypes.RECT), ("rcWork", wintypes.RECT), ("dwFlags", wintypes.DWORD)]


def monitors() -> list[tuple[int, int, int, int]]:
    """Todos os monitores (o principal primeiro)."""
    found: list[tuple[int, int, int, int, bool]] = []
    proc = ctypes.WINFUNCTYPE(ctypes.c_int, wintypes.HMONITOR, wintypes.HDC, ctypes.POINTER(wintypes.RECT), wintypes.LPARAM)

    def each(handle, _dc, _rect, _data):
        info = _MonitorInfo()
        info.cbSize = ctypes.sizeof(_MonitorInfo)
        user32.GetMonitorInfoW(handle, ctypes.byref(info))
        r = info.rcMonitor
        found.append((r.left, r.top, r.right, r.bottom, bool(info.dwFlags & 1)))
        return 1

    user32.EnumDisplayMonitors(None, None, proc(each), 0)
    found.sort(key=lambda m: (not m[4], m[0], m[1]))
    return [m[:4] for m in found] or [monitor_rect()]


def monitor_rect(x: int | None = None, y: int | None = None) -> tuple[int, int, int, int]:
    """Retângulo do monitor (inteiro: a barra gruda na parede do monitor) que contém o ponto; sem ponto, o principal."""
    point = wintypes.POINT(int(x or 0), int(y or 0))
    handle = user32.MonitorFromPoint(point, 1 if x is None else 2)
    info = _MonitorInfo()
    info.cbSize = ctypes.sizeof(_MonitorInfo)
    user32.GetMonitorInfoW(handle, ctypes.byref(info))
    r = info.rcMonitor
    return r.left, r.top, r.right, r.bottom


def geometry(edge: str, pos: float, expanded: bool, monitor: tuple[int, int, int, int],
             size: tuple[int, int] | None = None, buttons: int = 3,
             measured: tuple[int, int] | None = None) -> tuple[int, int, int, int]:
    left, top, right, bottom = monitor
    big = tuple(size) if size else EXPANDED
    along, thick = big if expanded else (measured or (bar_length(buttons), COLLAPSED[1]))
    if edge in ("left", "right"):
        if expanded:
            w, h = big
        else:
            w, h = thick, along
        span = bottom - top
        y = top + int(min(max(pos * span - h / 2, 0), span - h))
        x = left if edge == "left" else right - w
    else:
        w, h = along, thick
        if expanded:
            w, h = big
        span = right - left
        x = left + int(min(max(pos * span - w / 2, 0), span - w))
        y = top if edge == "top" else bottom - h
    return x, y, w, h


def bar_length(buttons: int) -> int:
    """Comprimento da faixa fechada: cabe exatamente os botões escolhidos + raposa + setinha."""
    return 28 + 28 * (max(0, buttons) + 1) + 34


def shape(hwnd: int, edge: str, w: int, h: int, radius: int) -> None:
    """Recorta a janela no formato da pílula (o fundo transparente do Qt deixava cantos brancos). O lado grudado
    na borda fica reto: o retângulo arredondado passa da borda e só os cantos de dentro ficam redondos."""
    r = radius * 2
    box = {"top": (0, -r, w + 1, h + 1), "bottom": (0, 0, w + 1, h + r), "left": (-r, 0, w + 1, h + 1),
           "right": (0, 0, w + r, h + 1)}[edge]
    region = _gdi.CreateRoundRectRgn(*box, r, r)
    _u32.SetWindowRgn(hwnd, region, True)


def shape_rect(hwnd: int, edge: str, left: int, top: int, right: int, bottom: int, radius: int) -> None:
    """Recorte num retângulo qualquer da janela (a animação cresce o recorte; o lado grudado na borda fica reto)."""
    r = radius * 2
    if edge == "top":
        top -= r
    elif edge == "bottom":
        bottom += r
    elif edge == "left":
        left -= r
    else:
        right += r
    region = _gdi.CreateRoundRectRgn(int(left), int(top), int(right) + 1, int(bottom) + 1, r, r)
    _u32.SetWindowRgn(hwnd, region, True)


def nearest_edge(x: int, y: int) -> tuple[str, float, tuple[int, int, int, int]]:
    mon = monitor_rect(x, y)
    left, top, right, bottom = mon
    dists = {"top": y - top, "bottom": bottom - y, "left": x - left, "right": right - x}
    edge = min(dists, key=dists.get)
    pos = (y - top) / max(1, bottom - top) if edge in ("left", "right") else (x - left) / max(1, right - left)
    return edge, min(1.0, max(0.0, pos)), mon


def _desktop_windows():
    import sys

    agent_dir = str(ROOT / "agent")
    if agent_dir not in sys.path:
        sys.path.insert(0, agent_dir)
    from runtime import desktop_windows  # type: ignore

    return desktop_windows


def _key(vk: int, *mods: int) -> None:
    for m in mods:
        user32.keybd_event(m, 0, 0, 0)
    user32.keybd_event(vk, 0, 0, 0)
    user32.keybd_event(vk, 0, 2, 0)
    for m in reversed(mods):
        user32.keybd_event(m, 0, 2, 0)


def register(app: FastAPI, *, get_window: Callable[[], Any], open_window: Callable[[], Any], close_window: Callable[[], None],
             interface_dir: Path, is_local: Callable[[Request], bool], show_main: Callable[[], None] = lambda: None,
             voice_state: Callable[[], str] = lambda: "", lock: Callable[[], bool] | None = None) -> None:
    state: dict[str, Any] = {"expanded": False, "monitor": None}

    def guard(request: Request) -> None:
        if not is_local(request):
            raise HTTPException(status_code=403, detail="so no PC")

    def hwnd_of(win) -> int:
        hwnd = state.get("hwnd") if state.get("win") is win else None
        if not hwnd or not user32.IsWindow(hwnd):
            hwnd = int(user32.FindWindowW(None, "Kira - Barra") or 0)  # nunca win.native (espera o Qt)
            state.update(hwnd=hwnd, win=win)
        return hwnd

    def rects(cfg: dict[str, Any]) -> tuple[tuple[int, int, int, int], tuple[int, int, int, int]]:
        """Janela (sempre no tamanho ABERTO) e a faixa fina dentro dela."""
        if not state["monitor"]:
            mons = monitors()
            state["monitor"] = mons[min(cfg["monitor"], len(mons) - 1)]
        mon = state["monitor"]
        bx, by, bw, bh = geometry(cfg["edge"], cfg["pos"], True, mon, cfg["size"])
        measured = state.get("measured")
        if state.get("peek") and measured:  # escondida: só um fio de 3 px na borda; passar o mouse traz de volta
            measured = (measured[0], 3)
        sx, sy, sw, sh = geometry(cfg["edge"], cfg["pos"], False, mon, cfg["size"], len(cfg["buttons"]), measured)
        return (bx, by, bw, bh), (sx - bx, sy - by, sx - bx + sw, sy - by + sh)

    def place(animate: bool = False) -> dict[str, Any]:
        """A janela fica SEMPRE no tamanho aberto, encostada na borda; o que aparece é só o recorte (faixa fina ou painel).
        Abrir/fechar = só o recorte cresce/encolhe: a página não muda de tamanho, então a animação fica lisa
        (2026-11-16: redimensionar a página a cada passo deixava a animação travada)."""
        import time as _time
        cfg = load()
        (bx, by, bw, bh), inner = rects(cfg)
        full = (0, 0, bw, bh)
        win = get_window()
        hwnd = hwnd_of(win) if win is not None else 0
        if hwnd:
            if (bx, by, bw, bh) != state.get("last"):
                shape_rect(hwnd, cfg["edge"], *(full if state["expanded"] else inner), RADIUS_BIG if state["expanded"] else RADIUS_SMALL)
                _u32.SetWindowPos(hwnd, 0, bx, by, bw, bh, 0x0004 | 0x0010 | 0x4000)  # sem mexer na ordem (o vigia cuida)
                state["last"] = (bx, by, bw, bh)
            if animate:
                start, end = (inner, full) if state["expanded"] else (full, inner)
                frames, dur = 22, 0.2
                t0 = _time.perf_counter()
                for i in range(1, frames + 1):
                    k = i / frames
                    e = 1 - (1 - k) ** 4 if state["expanded"] else k * k * k  # abre desacelerando, fecha acelerando
                    rect = [round(a0 + (a1 - a0) * e) for a0, a1 in zip(start, end)]
                    shape_rect(hwnd, cfg["edge"], *rect, RADIUS_SMALL)
                    wait = t0 + dur * k - _time.perf_counter()
                    if wait > 0:
                        _time.sleep(wait)
            shape_rect(hwnd, cfg["edge"], *(full if state["expanded"] else inner), RADIUS_BIG if state["expanded"] else RADIUS_SMALL)
        return {"edge": cfg["edge"], "expanded": state["expanded"], "x": bx, "y": by, "w": bw, "h": bh, "size": cfg["size"]}

    _wpf_cache: dict = {"t": 0.0, "pids": set()}

    def _wpf_pids() -> set:
        """2026-11-22: a janela da interface WPF também é 'janela da Kira' (a barra não fica por cima dela)."""
        import time as _t
        if _t.monotonic() - _wpf_cache["t"] > 5:
            try:
                import psutil
                _wpf_cache["pids"] = {p.pid for p in psutil.process_iter(["name"]) if (p.info.get("name") or "").lower() == "kirawpf.exe"}
            except Exception:  # noqa: BLE001
                _wpf_cache["pids"] = set()
            _wpf_cache["t"] = _t.monotonic()
        return _wpf_cache["pids"]

    def kira_window_under(bar: int, me: int) -> int:
        """Janela da Kira (visível, não minimizada, não 'sempre na frente') que a barra cobre; a mais de baixo."""
        br = wintypes.RECT()
        if not _u32.GetWindowRect(bar, ctypes.byref(br)):
            return 0
        found: list[int] = []
        proto = ctypes.WINFUNCTYPE(wintypes.BOOL, wintypes.HWND, wintypes.LPARAM)

        def each(h, _l):
            h = int(h or 0)
            if h == bar or not user32.IsWindowVisible(h) or user32.IsIconic(h):
                return True
            pid = wintypes.DWORD()
            user32.GetWindowThreadProcessId(h, ctypes.byref(pid))
            if (pid.value != me and pid.value not in _wpf_pids()) or (user32.GetWindowLongW(h, -20) & 0x8):  # outro programa ou sempre na frente
                return True
            r = wintypes.RECT()
            _u32.GetWindowRect(h, ctypes.byref(r))
            if r.right - r.left > 40 and r.bottom - r.top > 40 and r.left < br.right and r.right > br.left                     and r.top < br.bottom and r.bottom > br.top:
                found.append(h)
            return True

        user32.EnumWindows(proto(each), 0)
        return found[-1] if found else 0

    def behind(bar: int, anchor: int) -> bool:
        """A barra está abaixo de 'anchor' na ordem das janelas?"""
        h = int(user32.GetWindow(anchor, 2) or 0)  # GW_HWNDNEXT
        for _ in range(4000):
            if not h:
                return False
            if h == bar:
                return True
            h = int(user32.GetWindow(h, 2) or 0)
        return False

    def overlap_watch() -> None:
        f"""Por cima de tudo, MENOS da janela da Kira (se não pedir) e dos programas que o {kira_user_name()} desmarcou."""
        import os
        import time as _time
        import psutil

        me, names, mode = os.getpid(), {}, None
        while True:
            _time.sleep(0.3)
            try:
                win = get_window()
                hwnd = hwnd_of(win) if win is not None else 0
                if not hwnd:
                    mode = None
                    continue
                fg = int(user32.GetForegroundWindow() or 0)
                cfg = load()
                if state.get("sky"):  # 2026-12-23: KiraSky rodando = barra por cima de tudo (até da Kira)
                    if mode != ("top", 0):
                        _u32.SetWindowPos(hwnd, -1, 0, 0, 0, 0, 0x0001 | 0x0002 | 0x0010 | 0x4000)
                        mode = ("top", 0)
                    continue
                kira_under = 0 if cfg["over_kira"] else kira_window_under(hwnd, me)
                if (not fg or fg == hwnd) and not kira_under:
                    continue
                pid = wintypes.DWORD()
                user32.GetWindowThreadProcessId(fg, ctypes.byref(pid))
                below = False
                anchor = fg
                if kira_under:  # janela da Kira aberta embaixo da barra: fica por baixo dela, com ou sem foco
                    below, anchor = True, kira_under
                elif pid.value == me or pid.value in _wpf_pids():  # 2026-11-22: a WPF também é a janela da Kira
                    below = not cfg["over_kira"]
                elif cfg["no_overlap"]:
                    name = names.get(pid.value)
                    if name is None:
                        try:
                            name = psutil.Process(pid.value).name().lower()
                        except Exception:  # noqa: BLE001
                            name = ""
                        names[pid.value] = name
                    below = name in cfg["no_overlap"]
                fg_name = names.get(pid.value)
                if fg_name is None:
                    try:
                        fg_name = psutil.Process(pid.value).name().lower()
                    except Exception:  # noqa: BLE001
                        fg_name = ""
                    names[pid.value] = fg_name
                # 2026-11-21: a interface WPF é a própria Kira (não é jogo/vídeo em tela cheia): a barra fica por cima dela
                if not below and cfg["hide_fullscreen"] and pid.value != me and fg_name != "kirawpf.exe":  # jogo/vídeo em tela cheia: a barra some atrás
                    rect = wintypes.RECT()
                    _u32.GetWindowRect(fg, ctypes.byref(rect))
                    mon = state.get("monitor") or monitor_rect()
                    cls = ctypes.create_unicode_buffer(64)
                    user32.GetClassNameW(fg, cls, 64)
                    if (rect.left <= mon[0] and rect.top <= mon[1] and rect.right >= mon[2] and rect.bottom >= mon[3]
                            and cls.value not in ("Progman", "WorkerW")):
                        below = True
                want = ("below", anchor) if below else ("top", 0)
                if want != mode or (below and not behind(hwnd, anchor)):
                    flags = 0x0001 | 0x0002 | 0x0010 | 0x4000
                    if below:  # sai do "sempre na frente" e fica logo atrás do programa da frente
                        _u32.SetWindowPos(hwnd, -2, 0, 0, 0, 0, flags)
                        _u32.SetWindowPos(hwnd, anchor, 0, 0, 0, 0, flags)
                    else:
                        _u32.SetWindowPos(hwnd, -1, 0, 0, 0, 0, flags)
                    mode = want
            except Exception:  # noqa: BLE001
                pass

    threading.Thread(target=overlap_watch, name="kira-barra-sobrepor", daemon=True).start()

    hotkey: dict[str, Any] = {"tid": 0}

    def hotkey_loop() -> None:
        """Atalho de teclado global: abre/fecha o painel da barra (e mostra a barra se estiver fechada)."""
        kernel32 = ctypes.windll.kernel32
        hotkey["tid"] = kernel32.GetCurrentThreadId()
        combo = HOTKEYS.get(load()["hotkey"])
        if not combo or not user32.RegisterHotKey(None, 0x4B1, combo[0] | 0x4000, combo[1]):
            return
        msg = wintypes.MSG()
        try:
            while user32.GetMessageW(ctypes.byref(msg), None, 0, 0) > 0:
                if msg.message != 0x0312:
                    continue
                win = get_window()
                if win is None:
                    open_window()
                    continue
                state.pop("peek", None)
                try:
                    win.evaluate_js("window.toggleFromKey&&toggleFromKey()")
                except Exception:  # noqa: BLE001
                    pass
        finally:
            user32.UnregisterHotKey(None, 0x4B1)

    def hotkey_reload() -> None:
        if hotkey["tid"]:
            user32.PostThreadMessageW(hotkey["tid"], 0x0012, 0, 0)  # WM_QUIT
            hotkey["tid"] = 0
        threading.Thread(target=hotkey_loop, name="kira-barra-atalho", daemon=True).start()

    hotkey_reload()
    app.state.quickbar_hotkey_reload = hotkey_reload

    app.state.quickbar_place = place

    @app.get("/quickbar")
    async def quickbar_page():
        from fastapi.responses import HTMLResponse

        return HTMLResponse((interface_dir / "quickbar.html").read_text(encoding="utf-8"), headers={"Cache-Control": "no-cache"})

    @app.get("/api/quickbar/config")
    async def quickbar_config(request: Request):
        guard(request)
        # 2026-12-18: "aberta" = estado real da barra (a WPF mostrava o botão sempre ligado, mesmo com a barra fechada)
        return {"ok": True, **load(), "expanded": state["expanded"], "aberta": get_window() is not None}

    @app.post("/api/quickbar/config")
    async def quickbar_config_set(request: Request, payload: dict = Body(default={})):
        guard(request)
        cfg = save(payload)
        if "monitor" in payload:
            state["monitor"] = None
        if "hotkey" in payload:
            app.state.quickbar_hotkey_reload()
        if {"buttons", "edge", "pos", "size", "monitor", "scale", "fox"} & set(payload):  # a faixa muda de tamanho/lugar
            import asyncio as _asyncio
            state["last"] = None
            await _asyncio.to_thread(place)
        if "aberta" in payload:  # configurações da Kira: mostrar/esconder a barra
            (open_window if payload["aberta"] else close_window)()
        return {"ok": True, **cfg}

    @app.post("/api/quickbar/expand")
    async def quickbar_expand(request: Request, payload: dict = Body(default={})):
        guard(request)
        state["expanded"] = bool(payload.get("expanded"))
        state.pop("peek", None)
        # 2026-11-21: recorte direto no tamanho final (sem os 22 passos daqui), e a janela sempre conferida.
        # Quem anima é a página (revela de cima para baixo); as duas animações juntas davam o "some e aparece".
        state["last"] = None
        import asyncio as _asyncio
        return {"ok": True, **(await _asyncio.to_thread(place, False))}

    @app.post("/api/quickbar/peek")
    async def quickbar_peek(request: Request, payload: dict = Body(default={})):
        """Esconder sozinha: vira um fio na borda; o mouse no fio traz a barra de volta."""
        guard(request)
        hide = bool(payload.get("hidden"))
        if bool(state.get("peek")) == hide or state["expanded"]:
            return {"ok": True}
        state["peek"] = hide
        state.pop("last", None)
        import asyncio as _asyncio
        return {"ok": True, **(await _asyncio.to_thread(place))}

    @app.get("/api/quickbar/voz")
    async def quickbar_voice(request: Request):
        guard(request)
        # 2026-11-20: fora do laço do servidor e com limite. Na inicialização a trava do estado ficava presa e esta
        # rota (perguntada a cada 0,35 s pela interface WPF) congelava o servidor inteiro.
        import asyncio as _asyncio
        try:
            estado = await _asyncio.wait_for(_asyncio.to_thread(voice_state), 1.0)
        except Exception:  # noqa: BLE001 - ocupada: responde "parada" e tenta de novo depois
            estado = ""
        from services.kira_form import get_form  # 2026-12-22: forma da Kira (orb/humanoide) vai junto
        forma = get_form()
        sky = None  # 2026-12-23: KiraSky (missão no PC) rodando aparece na barra rápida
        m = getattr(request.app.state, "missoes", None)
        if m is not None:
            try:
                a = (m.estado() or {}).get("missao") or {}
                if a.get("rodando"):
                    sky = {"passo": a.get("passos", 0), "texto": str(a.get("ultimo") or a.get("objetivo") or "")[:160],
                           "pergunta": str(a.get("pergunta") or "")[:160], "min": a.get("minutos", 0)}
            except Exception:  # noqa: BLE001
                sky = None
        state["sky"] = bool(sky)
        return {"ok": True, "estado": estado, "forma": forma["forma"], "forma_seq": forma["seq"], "sky": sky,
                "olhando": bool(getattr(getattr(request.app.state, "vida", None), "olhando", False))}  # 2026-12-24: ela ligou a webcam sozinha: o botão acende

    @app.post("/api/kira/forma")
    async def kira_set_form(request: Request, payload: dict = Body(default={})):
        """A Kira (ferramenta mudar_forma) ou o usuário trocam a forma: {"forma": "orb"|"humanoide", "motivo": ""}."""
        guard(request)
        from services.kira_form import set_form
        try:
            return {"ok": True, **set_form(payload.get("forma"), payload.get("motivo") or "", str(payload.get("por") or ""))}
        except ValueError as exc:
            return {"ok": False, "error": str(exc)}

    @app.get("/api/kira/forma")
    async def kira_get_form(request: Request):
        guard(request)
        from services.kira_form import get_form
        return {"ok": True, **get_form()}

    @app.get("/api/quickbar/monitores")
    async def quickbar_monitors(request: Request):
        guard(request)
        return {"ok": True, "monitores": [{"n": i, "w": m[2] - m[0], "h": m[3] - m[1], "principal": i == 0}
                                           for i, m in enumerate(monitors())]}

    @app.post("/api/quickbar/measure")
    async def quickbar_measure(request: Request, payload: dict = Body(default={})):
        """A página mede a pílula de verdade (comprimento ao longo da borda x espessura) e o recorte fica exato."""
        guard(request)
        along = max(60, min(900, int(payload.get("along") or 0)))
        thick = max(20, min(80, int(payload.get("thick") or 0)))
        if state.get("measured") == (along, thick):
            return {"ok": True}
        state["measured"] = (along, thick)
        state.pop("last", None)
        import asyncio as _asyncio
        return {"ok": True, **(await _asyncio.to_thread(place))}

    @app.post("/api/quickbar/size")
    async def quickbar_size(request: Request, payload: dict = Body(default={})):
        """Alça de redimensionar da barra aberta (o tamanho fica salvo)."""
        guard(request)
        save({"size": [int(payload.get("w") or 0), int(payload.get("h") or 0)]})
        state["expanded"] = True
        import asyncio as _asyncio
        return {"ok": True, **(await _asyncio.to_thread(place))}

    @app.post("/api/quickbar/drag")
    async def quickbar_drag(request: Request, payload: dict = Body(default={})):
        """Segurando a raposa: a faixa acompanha o mouse (como arrastar uma janela); soltar chama /dock."""
        guard(request)
        win = get_window()
        hwnd = hwnd_of(win) if win is not None else 0
        if not hwnd or state["expanded"]:
            return {"ok": False}
        cfg = load()
        _, (il, it, ir, ib) = rects(cfg)
        x = int(payload.get("x") or 0) - (il + ir) // 2
        y = int(payload.get("y") or 0) - (it + ib) // 2
        _u32.SetWindowPos(hwnd, 0, x, y, 0, 0, 0x0001 | 0x0004 | 0x0010 | 0x4000)  # só move, sem esperar
        state["last"] = None
        return {"ok": True}

    @app.post("/api/quickbar/dock")
    async def quickbar_dock(request: Request, payload: dict = Body(default={})):
        """Soltou a barra depois de arrastar: gruda na borda mais perto do ponto (coordenadas da tela)."""
        guard(request)
        edge, pos, mon = nearest_edge(int(payload.get("x") or 0), int(payload.get("y") or 0))
        state["monitor"] = mon
        mons = monitors()
        save({"edge": edge, "pos": round(pos, 4), "monitor": mons.index(mon) if mon in mons else 0})
        import asyncio as _asyncio
        return {"ok": True, **(await _asyncio.to_thread(place))}

    @app.post("/api/quickbar/toggle")
    async def quickbar_toggle(request: Request, payload: dict = Body(default={})):
        guard(request)
        if payload.get("open", get_window() is None):
            open_window()
            return {"ok": True, "open": True}
        close_window()
        return {"ok": True, "open": False}

    @app.post("/api/quickbar/abrir-kira")
    async def quickbar_open_kira(request: Request):
        guard(request)
        show_main()
        return {"ok": True}

    @app.get("/api/quickbar/apps")
    async def quickbar_apps(request: Request):
        """Programas abertos agora + os já desmarcados (para a seção Barra rápida das configurações)."""
        guard(request)
        import os
        import psutil

        cfg = load()
        seen: dict[str, str] = {}
        try:
            for w in _desktop_windows().list_windows():
                if w.pid == os.getpid():
                    continue
                try:
                    exe = psutil.Process(w.pid).name().lower()
                except Exception:  # noqa: BLE001
                    continue
                seen.setdefault(exe, w.app or exe)
        except Exception:  # noqa: BLE001
            pass
        for exe in cfg["no_overlap"]:
            seen.setdefault(exe, exe.replace(".exe", ""))
        apps = [{"exe": e, "nome": n, "sobrepor": e not in cfg["no_overlap"]} for e, n in sorted(seen.items(), key=lambda x: x[1].lower())]
        return {"ok": True, **cfg, "apps": apps, "aberta": get_window() is not None}

    @app.get("/api/quickbar/janelas")
    async def quickbar_windows(request: Request):
        guard(request)
        dw = _desktop_windows()
        items = [{"hwnd": int(w.hwnd), "titulo": w.title, "app": w.app, "minimizada": bool(user32.IsIconic(w.hwnd))}
                 for w in dw.list_windows() if not dw._is_kira(w.pid)]
        return {"ok": True, "janelas": items}

    @app.post("/api/quickbar/janela")
    async def quickbar_window_action(request: Request, payload: dict = Body(default={})):
        """Ação numa janela pela lista (pelo identificador, não pelo nome): resposta conferida, igual à da voz."""
        guard(request)
        import time as _time

        hwnd, action = int(payload.get("hwnd") or 0), str(payload.get("acao") or "")
        if not user32.IsWindow(hwnd):
            return {"ok": False, "fala": "NÃO FEITO: essa janela já não existe."}
        if action == "minimizar":
            user32.ShowWindow(hwnd, 6)
        elif action == "maximizar":
            user32.ShowWindow(hwnd, 3)
        elif action == "restaurar":
            user32.ShowWindow(hwnd, 9)
            _key(0x12)
            user32.SetForegroundWindow(hwnd)
        elif action == "fechar":
            user32.PostMessageW(hwnd, 0x0010, 0, 0)
        else:
            raise HTTPException(status_code=400, detail="acao invalida")
        _time.sleep(0.4)
        ok = {"minimizar": bool(user32.IsIconic(hwnd)), "maximizar": bool(user32.IsZoomed(hwnd)),
              "restaurar": not user32.IsIconic(hwnd), "fechar": not (user32.IsWindow(hwnd) and user32.IsWindowVisible(hwnd))}[action]
        return {"ok": ok, "fala": "Feito (conferido)." if ok else "NÃO FEITO: a janela não mudou."}

    @app.post("/api/quickbar/pc")
    async def quickbar_pc(request: Request, payload: dict = Body(default={})):
        guard(request)
        action = str(payload.get("acao") or "")
        if action == "mudo":
            _key(0xAD)
        elif action == "area_de_trabalho":
            _key(0x44, 0x5B)  # Win+D
        elif action == "bloquear":  # 2026-11-16: bloqueio da própria Kira (os dois monitores), não o do Windows
            import asyncio as _asyncio
            if lock is None:
                raise HTTPException(status_code=503, detail="bloqueio da Kira indisponível")
            ok = await _asyncio.to_thread(lock)
            return {"ok": True, "trancou": bool(ok), "fala": "" if ok else "Crie a senha da Kira na tela que abriu."}
        else:
            raise HTTPException(status_code=400, detail="acao invalida")
        return {"ok": True}
