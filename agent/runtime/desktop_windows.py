"""Janelas e aplicativos do Windows: listar, focar, minimizar, maximizar, restaurar, fechar e encerrar.

"Fechar" pede ao aplicativo para fechar a janela (WM_CLOSE, o mesmo que clicar no X); "encerrar" termina o processo.
Processos do sistema e a própria Kira nunca são encerrados por aqui.
"""

from __future__ import annotations

import ctypes
import json
import logging
logger = logging.getLogger(__name__)
import subprocess
from pathlib import Path
import unicodedata
from ctypes import wintypes
from dataclasses import dataclass

import psutil

PROTECTED_PROCESSES = frozenset({
    "explorer.exe", "csrss.exe", "winlogon.exe", "lsass.exe", "services.exe", "smss.exe", "svchost.exe",
    "dwm.exe", "system", "registry", "wininit.exe", "fontdrvhost.exe", "sihost.exe", "ctfmon.exe",
    "searchhost.exe", "startmenuexperiencehost.exe", "shellexperiencehost.exe", "textinputhost.exe",
    "runtimebroker.exe", "applicationframehost.exe", "taskmgr.exe", "audiodg.exe", "conhost.exe",
})
# Janelas destes processos são do usuário (Calculadora/Configurações vivem no ApplicationFrameHost, pastas no
# explorer): podem ser listadas e minimizadas/fechadas, só o processo continua protegido.
USER_WINDOW_HOSTS = frozenset({"applicationframehost.exe", "explorer.exe", "taskmgr.exe"})
KIRA_MARKERS = ("kira v8",)
SW_MINIMIZE, SW_MAXIMIZE, SW_RESTORE = 6, 3, 9
WM_CLOSE = 0x0010
GWL_EXSTYLE = -20
WS_EX_TOOLWINDOW = 0x00000080
GW_OWNER = 4
DWMWA_CLOAKED = 14
CREATE_NO_WINDOW = 0x08000000

user32 = ctypes.windll.user32 if hasattr(ctypes, "windll") else None
dwmapi = ctypes.windll.dwmapi if hasattr(ctypes, "windll") else None


def fold(text: object) -> str:
    return unicodedata.normalize("NFKD", str(text or "")).encode("ascii", "ignore").decode("ascii").lower().strip()


@dataclass
class DesktopWindow:
    hwnd: int
    title: str
    pid: int
    process: str
    minimized: bool

    @property
    def app(self) -> str:
        return self.process.removesuffix(".exe")


def _is_kira(pid: int) -> bool:
    """Processos da própria Kira (Python e QtWebEngine rodando da pasta do projeto)."""
    try:
        proc = psutil.Process(pid)
        if not proc.name().lower().startswith(("python", "qtwebengine", "pythonw")):
            return False
        command = " ".join(proc.cmdline()).lower()
        try:
            folder = proc.cwd().lower()
        except (psutil.Error, OSError):
            folder = ""
    except (psutil.Error, OSError):
        return False
    # 2026-11-15: a janela é "python.exe -u kira_app.py" (sem a pasta na linha de comando): olha a pasta e o arquivo
    return any(marker in command or marker in folder for marker in KIRA_MARKERS) or "kira_app.py" in command


def list_windows() -> list[DesktopWindow]:
    """Janelas que aparecem na barra de tarefas (visíveis, com título, sem dono, não-ferramenta)."""
    if user32 is None:
        return []
    found: list[DesktopWindow] = []

    @ctypes.WINFUNCTYPE(wintypes.BOOL, wintypes.HWND, wintypes.LPARAM)
    def visit(hwnd, _lparam):
        if not user32.IsWindowVisible(hwnd) or user32.GetWindow(hwnd, GW_OWNER):
            return True
        if user32.GetWindowLongW(hwnd, GWL_EXSTYLE) & WS_EX_TOOLWINDOW:
            return True
        cloaked = wintypes.DWORD()
        if dwmapi is not None and not dwmapi.DwmGetWindowAttribute(hwnd, DWMWA_CLOAKED, ctypes.byref(cloaked), ctypes.sizeof(cloaked)) and cloaked.value:
            return True  # app UWP suspenso: "visível" para o Windows, mas fora da tela
        length = user32.GetWindowTextLengthW(hwnd)
        if length <= 0:
            return True
        buffer = ctypes.create_unicode_buffer(length + 1)
        user32.GetWindowTextW(hwnd, buffer, length + 1)
        pid = wintypes.DWORD()
        user32.GetWindowThreadProcessId(hwnd, ctypes.byref(pid))
        try:
            process = psutil.Process(pid.value).name()
        except (psutil.Error, OSError):
            process = "?"
        title = buffer.value.strip()
        shell = process.lower() in PROTECTED_PROCESSES and process.lower() not in USER_WINDOW_HOSTS
        if title and title not in {"Program Manager"} and not shell:
            found.append(DesktopWindow(int(hwnd), title, int(pid.value), process, bool(user32.IsIconic(hwnd))))
        return True

    user32.EnumWindows(visit, 0)
    return found


def background_apps() -> list[str]:
    """Aplicativos do usuário rodando sem janela na barra (em geral os ícones ocultos da bandeja)."""
    with_window = {w.pid for w in list_windows()}
    names: dict[str, None] = {}
    for proc in psutil.process_iter(["pid", "name", "exe", "username"]):
        info = proc.info
        name = str(info.get("name") or "")
        exe = fold(info.get("exe") or "")
        if not name or name.lower() in PROTECTED_PROCESSES or info.get("pid") in with_window:
            continue
        if not info.get("username") or "\\windows\\" in exe or not exe:
            continue
        if "program files" in exe or "\\appdata\\" in exe:
            names[name.removesuffix(".exe")] = None
    return sorted(names, key=str.lower)[:40]


KIRA_WORDS = {"kira", "akira", "quira"}  # como a voz costuma ouvir "Kira"
FILLER_WORDS = {"o", "a", "do", "da", "de", "janela", "app", "aplicativo", "programa", "navegador", "principal", "aba"}


def find_windows(target: str) -> list[DesktopWindow]:
    """Janelas do alvo. 2026-11-15: "janela da Kira" minimizava o VS Code (título "Kira V8 - Visual Studio Code") e
    "Opera GX" não achava o opera.exe (o título é o da página aberta)."""
    wanted = fold(target)
    if not wanted:
        return []
    words = [w for w in wanted.replace("-", " ").split() if w]
    everything = list_windows()
    if any(w in KIRA_WORDS for w in words):  # a própria Kira: só as janelas dela, nunca outras com "kira" no título
        return [w for w in everything if _is_kira(w.pid)]
    windows = [w for w in everything if not _is_kira(w.pid)]
    exact = [w for w in windows if fold(w.app) == wanted]
    if exact:
        return exact
    loose = [w for w in windows if wanted in fold(w.title) or wanted in fold(w.app)]
    if loose:
        return loose
    # palavra a palavra: "opera gx" -> opera.exe; "visual studio code" -> code.exe pelo título
    keys = [w for w in words if w not in FILLER_WORDS and len(w) >= 3]
    by_app = [w for w in windows if any(k == fold(w.app) or (len(k) >= 4 and k in fold(w.app)) for k in keys)]
    if by_app:
        return by_app
    return [w for w in windows if keys and all(k in fold(w.title) for k in keys)]


def _state(hwnd: int) -> dict[str, bool]:
    return {"minimizado": bool(user32.IsIconic(hwnd)), "maximizado": bool(user32.IsZoomed(hwnd)),
            "na_frente": int(user32.GetForegroundWindow() or 0) == int(hwnd), "existe": bool(user32.IsWindow(hwnd))}


def _bring_front(hwnd: int) -> None:
    """O Windows recusa SetForegroundWindow de quem não está na frente: Alt rápido libera (truque padrão)."""
    try:
        user32.keybd_event(0x12, 0, 0, 0)
        user32.keybd_event(0x12, 0, 2, 0)
    except Exception:  # noqa: BLE001
        pass
    user32.SetForegroundWindow(hwnd)


def window_action(action: str, target: str) -> str:
    """Faz a ação e CONFERE o resultado: a resposta diz o que de fato aconteceu (nunca "feito" sem ter feito)."""
    import time as _time
    matches = find_windows(target)
    if not matches:
        apps = ", ".join(dict.fromkeys(w.app for w in list_windows() if not _is_kira(w.pid)))[:300]
        return f"NÃO FEITO: não encontrei janela de {target}. Janelas abertas agora: {apps or 'nenhuma'}."
    done, failed = [], []
    for window in matches:
        if action == "minimizar":
            user32.ShowWindow(window.hwnd, SW_MINIMIZE)
        elif action == "maximizar":
            user32.ShowWindow(window.hwnd, SW_MAXIMIZE)
            _bring_front(window.hwnd)
        elif action in {"restaurar", "mostrar", "focar"}:
            user32.ShowWindow(window.hwnd, SW_RESTORE)
            _bring_front(window.hwnd)
        elif action == "fechar":
            user32.PostMessageW(window.hwnd, WM_CLOSE, 0, 0)
        else:
            return "Ação de janela inválida."
        _time.sleep(0.35)
        st = _state(window.hwnd)
        ok = {"minimizar": st["minimizado"], "maximizar": st["maximizado"] or not st["minimizado"],
              "restaurar": not st["minimizado"], "mostrar": not st["minimizado"], "focar": not st["minimizado"],
              "fechar": True}[action]
        (done if ok else failed).append(window.title[:50])
        if action not in {"fechar", "minimizar"}:
            front = "" if st["na_frente"] else " (saiu do minimizado, mas o Windows não deixou trazer para a frente)"
            break
    else:
        front = ""
    if action == "fechar":
        _time.sleep(0.6)
        still = [w.title[:50] for w in matches if user32.IsWindow(w.hwnd) and user32.IsWindowVisible(w.hwnd)]
        if still:
            return f"NÃO FEITO por completo: pedi para fechar, mas continua aberta: {', '.join(still)} (talvez esteja pedindo para salvar)."
        return f"Fechei (conferido): {', '.join(dict.fromkeys(done))}."
    if not done:
        return f"NÃO FEITO: tentei {action} {', '.join(failed)} e a janela não mudou."
    verb = {"minimizar": "Minimizei", "maximizar": "Maximizei", "restaurar": "Restaurei", "mostrar": "Mostrei", "focar": "Trouxe para frente"}[action]
    extra = f" Não mudou: {', '.join(failed)}." if failed else ""
    return f"{verb} (conferido): {', '.join(dict.fromkeys(done))}{front}.{extra}"


def end_process(target: str) -> str:
    wanted = fold(target).removesuffix(".exe")
    if not wanted:
        return "Não sei qual programa encerrar."
    victims = []
    for proc in psutil.process_iter(["pid", "name"]):
        name = str(proc.info.get("name") or "")
        if fold(name).removesuffix(".exe") == wanted or (len(wanted) >= 4 and wanted in fold(name)):
            if name.lower() in PROTECTED_PROCESSES or _is_kira(proc.info["pid"]):
                return f"{name} é do sistema ou da própria Kira; não vou encerrar."
            victims.append(proc)
    if not victims:
        return f"Não há processo de {target} rodando."
    for proc in victims:
        try:
            proc.kill()
        except psutil.Error:
            continue
    return f"Encerrei {len(victims)} processo(s) de {victims[0].info['name']}."


def _powershell(script: str, timeout: float = 15.0) -> str:
    result = subprocess.run(
        ["powershell", "-NoProfile", "-NonInteractive", "-Command", script],
        capture_output=True, text=True, timeout=timeout, creationflags=CREATE_NO_WINDOW,
    )
    return result.stdout


def installed_apps() -> list[dict[str, str]]:
    """Aplicativos do menu Iniciar (inclui os da Microsoft Store)."""
    raw = _powershell("Get-StartApps | Select-Object Name, AppID | ConvertTo-Json -Compress", timeout=20.0)
    try:
        data = json.loads(raw or "[]")
    except ValueError:
        return []
    rows = data if isinstance(data, list) else [data]
    return [{"name": str(r.get("Name") or ""), "id": str(r.get("AppID") or "")} for r in rows if isinstance(r, dict) and r.get("Name")]


ALIAS_FILE = Path(__file__).resolve().parents[2] / "data" / "apelidos_apps.json"


def app_aliases() -> dict:
    try:
        import json as _json
        data = _json.loads(ALIAS_FILE.read_text(encoding="utf-8"))
        return data if isinstance(data, dict) else {}
    except (OSError, ValueError):
        return {}


def learn_app_alias(alias: str, real_name: str) -> str:
    """'Quando eu falar VS Code é o Visual Studio Code': guarda para sempre (data/apelidos_apps.json)."""
    import json as _json
    key, target = fold(alias), str(real_name or "").strip()
    if len(key) < 2 or not target:
        return "Diga o apelido e o nome do programa."
    data = app_aliases()
    data[key] = target
    ALIAS_FILE.parent.mkdir(parents=True, exist_ok=True)
    ALIAS_FILE.write_text(_json.dumps(data, ensure_ascii=False, indent=1), encoding="utf-8")
    return f"Guardado: '{alias}' = {target}."


def _initials(text: str) -> str:
    return "".join(w[0] for w in fold(text).split() if w)


def open_installed_app(name: str) -> str:
    # 2026-11-14: apelido ensinado pelo o usuário ou sigla ("VS Code" -> Visual Studio Code) antes de procurar
    taught = app_aliases().get(fold(name))
    if taught:
        name = taught
    wanted = fold(name)
    if len(wanted) < 3:  # nome vazio/curto casava com qualquer app ("" está contido em tudo) e abria o primeiro
        return "Qual aplicativo? Diga o nome."
    apps = installed_apps()
    match = next((a for a in apps if fold(a["name"]) == wanted), None) or next(
        (a for a in apps if fold(a["name"]).startswith(wanted) or f" {wanted}" in f" {fold(a['name'])}"), None)
    if match is None:  # sigla: "vs code" = Visual Studio Code (V S + Code), "ms edge" = Microsoft Edge
        parts = wanted.split()
        for a in apps:
            words = fold(a["name"]).split()
            if len(parts) >= 2 and len(parts[0]) <= 3 and parts[-1] in words and _initials(" ".join(words[:len(parts[0])])) == parts[0]:
                match = a
                break
            if len(parts) == 1 and len(wanted) <= 4 and _initials(a["name"]) == wanted:
                match = a
                break
    logger.info("OPEN_INSTALLED_APP wanted=%r match=%r", wanted, match and match["name"])
    if match is None:
        return f"Não achei {name} entre os aplicativos instalados."
    subprocess.Popen(["explorer.exe", f"shell:AppsFolder\\{match['id']}"])
    return f"Abrindo {match['name']}."


def set_brightness(percent: int) -> str:
    level = max(0, min(100, int(percent)))
    script = (
        "$m = Get-CimInstance -Namespace root/WMI -ClassName WmiMonitorBrightnessMethods -ErrorAction SilentlyContinue; "
        f"if ($m) {{ $m | Invoke-CimMethod -MethodName WmiSetBrightness -Arguments @{{Timeout=1; Brightness={level}}} | Out-Null; 'ok' }} else {{ 'sem_suporte' }}"
    )
    out = _powershell(script).strip()
    if out.endswith("ok"):
        return f"Brilho em {level}%."
    return "Este monitor não aceita ajuste de brilho pelo Windows (comum em monitor de PC de mesa); só pelos botões do monitor."

