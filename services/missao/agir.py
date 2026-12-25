"""Agir no PC: mouse e teclado por SendInput (com acentos), abrir programas e endereços. Nunca dentro da Kira."""

from __future__ import annotations
from services.kira_user import kira_user_name  # instalador: nome escolhido pelo usuário

import ctypes
import os
import subprocess
import threading
import time
from ctypes import wintypes

from .tela import KIRA_PROCS, processo_no_ponto

user32 = ctypes.WinDLL("user32", use_last_error=True)
TAG = 0x4B495241  # "KIRA": marca os eventos que a missão injeta (o vigia do Esc ignora estes)

INPUT_MOUSE, INPUT_KEYBOARD = 0, 1
KEYEVENTF_KEYUP, KEYEVENTF_UNICODE = 0x0002, 0x0004
MOUSEEVENTF = {"move": 0x0001, "ldown": 0x0002, "lup": 0x0004, "rdown": 0x0008, "rup": 0x0010,
               "mdown": 0x0020, "mup": 0x0040, "wheel": 0x0800, "hwheel": 0x01000, "abs": 0x8000, "virtual": 0x4000}


class MOUSEINPUT(ctypes.Structure):
    _fields_ = [("dx", wintypes.LONG), ("dy", wintypes.LONG), ("mouseData", wintypes.DWORD),
                ("dwFlags", wintypes.DWORD), ("time", wintypes.DWORD), ("dwExtraInfo", ctypes.c_size_t)]


class KEYBDINPUT(ctypes.Structure):
    _fields_ = [("wVk", wintypes.WORD), ("wScan", wintypes.WORD), ("dwFlags", wintypes.DWORD),
                ("time", wintypes.DWORD), ("dwExtraInfo", ctypes.c_size_t)]


class _U(ctypes.Union):
    _fields_ = [("mi", MOUSEINPUT), ("ki", KEYBDINPUT), ("pad", ctypes.c_byte * 32)]


class INPUT(ctypes.Structure):
    _fields_ = [("type", wintypes.DWORD), ("u", _U)]


# 2026-12-24: atividade própria da Kira: o usuário encostou no PC -> nenhum gesto dela passa mais (nem no meio de um traço)
LARGAR = threading.Event()


def _send(*inputs: INPUT, forcar: bool = False) -> None:
    if LARGAR.is_set() and not forcar:
        raise Recusado(f"o {kira_user_name()} está usando o PC")
    arr = (INPUT * len(inputs))(*inputs)
    user32.SendInput(len(inputs), arr, ctypes.sizeof(INPUT))


def _mouse(flags: int, dx: int = 0, dy: int = 0, data: int = 0) -> INPUT:
    i = INPUT(type=INPUT_MOUSE)
    i.u.mi = MOUSEINPUT(dx, dy, ctypes.c_ulong(data & 0xFFFFFFFF).value, flags, 0, TAG)
    return i


def _key(vk: int = 0, scan: int = 0, flags: int = 0) -> INPUT:
    i = INPUT(type=INPUT_KEYBOARD)
    i.u.ki = KEYBDINPUT(vk, scan, flags, 0, TAG)
    return i


class Recusado(Exception):
    """Ação bloqueada pela segurança (ex.: clicar dentro da própria Kira)."""


def _vsize() -> tuple[int, int, int, int]:
    return (user32.GetSystemMetrics(76), user32.GetSystemMetrics(77), user32.GetSystemMetrics(78), user32.GetSystemMetrics(79))


def mover(x: int, y: int, suave: bool = True) -> None:
    vx, vy, vw, vh = _vsize()
    if suave:  # movimento curto e visível: o usuário acompanha para onde ela vai
        pt = wintypes.POINT()
        user32.GetCursorPos(ctypes.byref(pt))
        for k in range(1, 7):
            ix, iy = pt.x + (x - pt.x) * k / 6, pt.y + (y - pt.y) * k / 6
            _send(_mouse(MOUSEEVENTF["move"] | MOUSEEVENTF["abs"] | MOUSEEVENTF["virtual"],
                         int((ix - vx) * 65535 / max(vw - 1, 1)), int((iy - vy) * 65535 / max(vh - 1, 1))))
            time.sleep(0.012)
    _send(_mouse(MOUSEEVENTF["move"] | MOUSEEVENTF["abs"] | MOUSEEVENTF["virtual"],
                 int((x - vx) * 65535 / max(vw - 1, 1)), int((y - vy) * 65535 / max(vh - 1, 1))))


def _guarda(x: int, y: int) -> None:
    if processo_no_ponto(x, y) in KIRA_PROCS:
        raise Recusado("esse ponto é a própria janela da Kira")


def clicar(x: int, y: int, botao: str = "left", vezes: int = 1, segurar: float = 0.06) -> None:
    _guarda(x, y)
    mover(x, y)
    time.sleep(0.09)  # 2026-12-23: deixa o cursor "pousar" antes de apertar (hover/estado do botão) = clique mais certeiro
    down, up = {"left": ("ldown", "lup"), "right": ("rdown", "rup"), "middle": ("mdown", "mup")}[botao]
    segurar = max(0.04, min(2.0, float(segurar)))  # pressão real: alguns botões/menus ignoram um clique instantâneo
    intervalo = 0.09 if vezes <= 1 else 0.05  # duplo clique: gap curto entre os dois
    for i in range(max(1, vezes)):
        _send(_mouse(MOUSEEVENTF[down]))
        time.sleep(segurar)
        _send(_mouse(MOUSEEVENTF[up]))
        if i < vezes - 1:
            time.sleep(intervalo)
    time.sleep(0.03)


def arrastar(x1: int, y1: int, x2: int, y2: int) -> None:
    _guarda(x1, y1)
    _guarda(x2, y2)
    # 2026-12-22: devagar e com muitos pontos no caminho (o Paint e listas arrastáveis ignoravam o salto de 70 ms)
    mover(x1, y1)
    time.sleep(0.12)
    _send(_mouse(MOUSEEVENTF["ldown"]))
    time.sleep(0.15)
    passos = max(12, min(60, int(((x2 - x1) ** 2 + (y2 - y1) ** 2) ** 0.5 / 8)))
    for k in range(1, passos + 1):
        mover(int(x1 + (x2 - x1) * k / passos), int(y1 + (y2 - y1) * k / passos), suave=False)
        time.sleep(0.012)
    time.sleep(0.15)
    _send(_mouse(MOUSEEVENTF["lup"]))


def tracar(pontos: list[tuple[int, int]], rapido: bool = False) -> None:
    """2026-12-22: traço com o botão apertado passando por vários pontos (desenho no Paint, assinatura, caminhos).
    rapido=True: vai de ponto em ponto direto (o Paint liga os pontos com retas) — para contornos do pintar.py."""
    if len(pontos) < 2:
        return
    for x, y in pontos:
        _guarda(x, y)
    mover(*pontos[0])
    time.sleep(0.12)
    _send(_mouse(MOUSEEVENTF["ldown"]))
    time.sleep(0.12)
    ax, ay = pontos[0]
    for bx, by in pontos[1:]:
        if rapido:
            n = max(1, min(8, int(((bx - ax) ** 2 + (by - ay) ** 2) ** 0.5 / 60)))
            for k in range(1, n + 1):
                mover(int(ax + (bx - ax) * k / n), int(ay + (by - ay) * k / n), suave=False)
                time.sleep(0.006)
            ax, ay = bx, by
            continue
        n = max(6, min(60, int(((bx - ax) ** 2 + (by - ay) ** 2) ** 0.5 / 8)))
        for k in range(1, n + 1):
            mover(int(ax + (bx - ax) * k / n), int(ay + (by - ay) * k / n), suave=False)
            time.sleep(0.01)
        ax, ay = bx, by
    time.sleep(0.12)
    _send(_mouse(MOUSEEVENTF["lup"]))


def rolar(x: int, y: int, passos: int) -> None:
    """passos > 0 = para baixo."""
    _guarda(x, y)
    mover(x, y, suave=False)
    for _ in range(min(abs(passos), 25)):
        _send(_mouse(MOUSEEVENTF["wheel"], data=-120 if passos > 0 else 120))
        time.sleep(0.03)


def digitar(texto: str) -> None:
    """Texto com acentos e emoji (KEYEVENTF_UNICODE), um caractere por vez, ritmo estável."""
    for ch in str(texto)[:2000]:
        if ch == "\n":
            tecla("enter")
            continue
        code = ord(ch)
        units = [code] if code <= 0xFFFF else [0xD800 + ((code - 0x10000) >> 10), 0xDC00 + ((code - 0x10000) & 0x3FF)]
        for u in units:
            _send(_key(0, u, KEYEVENTF_UNICODE), _key(0, u, KEYEVENTF_UNICODE | KEYEVENTF_KEYUP))
        time.sleep(0.012)


VK = {"enter": 0x0D, "return": 0x0D, "tab": 0x09, "esc": 0x1B, "escape": 0x1B, "backspace": 0x08, "delete": 0x2E,
      "del": 0x2E, "space": 0x20, "espaco": 0x20, "up": 0x26, "down": 0x28, "left": 0x25, "right": 0x27,
      "cima": 0x26, "baixo": 0x28, "esquerda": 0x25, "direita": 0x27, "home": 0x24, "end": 0x23,
      "pageup": 0x21, "pagedown": 0x22, "ctrl": 0x11, "control": 0x11, "shift": 0x10, "alt": 0x12, "win": 0x5B,
      "windows": 0x5B, "insert": 0x2D, "printscreen": 0x2C, "menu": 0x5D, "capslock": 0x14}
for _i in range(1, 13):
    VK[f"f{_i}"] = 0x6F + _i
EXTENDED = {0x26, 0x28, 0x25, 0x27, 0x24, 0x23, 0x21, 0x22, 0x2E, 0x2D, 0x5B, 0x5D}

# atalhos que a missão nunca aperta (fechar/derrubar o sistema, trocar usuário, apagar sem lixeira)
ATALHOS_PROIBIDOS = {"ctrl+alt+delete", "ctrl+alt+del", "win+l", "alt+f4+win", "shift+delete", "shift+del"}


def tecla(combo: str) -> None:
    partes = [p.strip().lower() for p in str(combo).replace(" ", "").split("+") if p.strip()]
    if "+".join(partes) in ATALHOS_PROIBIDOS:
        raise Recusado(f"atalho bloqueado: {combo}")
    vks = []
    for p in partes:
        if p in VK:
            vks.append(VK[p])
        elif len(p) == 1:
            r = user32.VkKeyScanW(ord(p))
            if r == -1:
                raise ValueError(f"tecla desconhecida: {p}")
            vks.append(r & 0xFF)
        else:
            raise ValueError(f"tecla desconhecida: {p}")
    for v in vks:
        _send(_key(v, 0, 0x0001 if v in EXTENDED else 0))
        time.sleep(0.02)
    for v in reversed(vks):
        _send(_key(v, 0, KEYEVENTF_KEYUP | (0x0001 if v in EXTENDED else 0)))
        time.sleep(0.02)


def soltar_tudo() -> None:
    """Esc duas vezes / fim da missão: solta Ctrl, Shift, Alt, Win e os botões do mouse."""
    for v in (0x11, 0x10, 0x12, 0x5B):
        _send(_key(v, 0, KEYEVENTF_KEYUP), forcar=True)
    _send(_mouse(MOUSEEVENTF["lup"]), _mouse(MOUSEEVENTF["rup"]), _mouse(MOUSEEVENTF["mup"]), forcar=True)


def _abrir_electron_acessivel(nome: str) -> bool:
    """2026-12-22: Discord (Electron) só mostra os botões para a acessibilidade com --force-renderer-accessibility;
    sem isso a missão não enxergava o '+' de criar servidor e clicava nas conversas do usuário."""
    import subprocess
    n = nome.lower()
    if "discord" not in n:
        return False
    upd = os.path.join(os.environ.get("LOCALAPPDATA", ""), "Discord", "Update.exe")
    if not os.path.exists(upd):
        return False
    try:
        r = subprocess.run(["tasklist", "/FI", "IMAGENAME eq Discord.exe"], capture_output=True, text=True, timeout=8)
        if "Discord.exe" in (r.stdout or ""):
            # aberto sem a acessibilidade: reabre com ela (o Discord volta logado, no mesmo lugar)
            subprocess.run(["taskkill", "/F", "/IM", "Discord.exe"], capture_output=True, timeout=10)
            time.sleep(1.5)
        subprocess.Popen([upd, "--processStart", "Discord.exe", "--process-start-args", "--force-renderer-accessibility"])
        time.sleep(8)
        return True
    except (OSError, subprocess.SubprocessError):
        return False


def abrir_programa(nome: str) -> None:
    """Abre pelo menu Iniciar (como uma pessoa): Win, digita o nome, Enter."""
    # 2026-12-23: "navegador"/"chrome"/"google" = o Chrome da Kira (nunca o Opera do usuário)
    if nome.strip().lower() in {"navegador", "chrome", "google chrome", "google", "internet", "browser"} and abrir_no_chrome():
        return
    if _abrir_electron_acessivel(nome):
        return
    import ctypes

    u = ctypes.windll.user32
    antes = u.GetForegroundWindow()
    tecla("win")
    time.sleep(0.7)
    digitar(nome)
    time.sleep(1.1)
    tecla("enter")
    # espera a janela nova aparecer (PC ocupado demora); sem isso a missão achava que falhou e abria de novo
    fim = time.time() + 10
    time.sleep(0.8)
    while time.time() < fim:
        h = u.GetForegroundWindow()
        if h and h != antes:
            b = ctypes.create_unicode_buffer(256)
            u.GetWindowTextW(h, b, 256)
            if b.value and "Iniciar" not in b.value and "Pesquisar" not in b.value:
                break
        time.sleep(0.3)


def abrir_endereco(url: str) -> None:
    url = str(url).strip()
    if not url.lower().startswith(("http://", "https://")):
        url = "https://" + url
    # 2026-12-23: a Kira usa o CHROME (o Opera é do usuário, com os logins dele). Chrome na frente = mesma aba
    # (ctrl+L, digita, Enter, sem virar 11 abas); senão, abre/traz o Chrome com o endereço (aba nova no Chrome dela).
    try:
        from services.missao import tela
        _h, _t, proc = tela.janela_da_frente()
    except Exception:  # noqa: BLE001
        proc = ""
    if proc == "chrome.exe":
        tecla("ctrl+l")
        time.sleep(0.25)
        tecla("ctrl+a")  # garante substituir o endereço atual, não concatenar
        digitar(url)
        time.sleep(0.15)
        tecla("enter")
        return
    if abrir_no_chrome(url):
        return
    os.startfile(url)  # sem Chrome instalado: cai no navegador padrão


_CHROME_CACHE: list[str] = []


def _chrome_exe() -> str:
    if _CHROME_CACHE:
        return _CHROME_CACHE[0]
    import shutil
    cands = [
        os.path.expandvars(r"%ProgramFiles%\Google\Chrome\Application\chrome.exe"),
        os.path.expandvars(r"%ProgramFiles(x86)%\Google\Chrome\Application\chrome.exe"),
        os.path.expandvars(r"%LocalAppData%\Google\Chrome\Application\chrome.exe"),
        shutil.which("chrome") or "",
    ]
    exe = next((c for c in cands if c and os.path.exists(c)), "")
    _CHROME_CACHE.append(exe)
    return exe


def abrir_no_chrome(url: str = "") -> bool:
    """Abre o Chrome (aba nova se já aberto) no endereço; True se conseguiu. A Kira navega SÓ no Chrome."""
    exe = _chrome_exe()
    if not exe:
        return False
    args = [exe]
    if url:
        args.append(url)
    try:
        subprocess.Popen(args)
        time.sleep(1.2)
        return True
    except OSError:
        return False


def abrir_pasta(caminho: str) -> None:
    caminho = os.path.expandvars(os.path.expanduser(str(caminho)))
    subprocess.Popen(["explorer.exe", caminho])
