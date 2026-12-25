"""Executa UMA missão e sai. Iniciado pelo servidor (services/missao_api.py) como processo próprio:

    python -m services.missao.runner --id <id>          (objetivo em runtime/missoes/<id>.json)
    python -m services.missao.runner --objetivo "..." --sem-servidor   (teste direto, sem a Kira aberta)

Fala com o servidor da Kira por HTTP local: manda eventos (passo, pergunta, fim) e busca comandos (parar,
orientações e respostas do usuário). Esc duas vezes em menos de 0,7 s para tudo na hora.
"""

from __future__ import annotations
from services.kira_user import kira_user_name  # instalador: nome escolhido pelo usuário

import argparse
import ctypes
import hashlib
import json
import os
import re
import sys
import threading
import time
import traceback
from pathlib import Path

BASE = Path(__file__).resolve().parents[2]
if str(BASE) not in sys.path:
    sys.path.insert(0, str(BASE))

from services.missao import agir, tela  # noqa: E402  (tela liga o DPI certo antes de tudo)
from services.missao.cerebro import Cerebro, Memoria, Passo  # noqa: E402

PASTA = BASE / "runtime" / "missoes"
MAX_PASSOS = int(os.getenv("KIRA_MISSAO_MAX_PASSOS", "150"))
MAX_MINUTOS = float(os.getenv("KIRA_MISSAO_MAX_MINUTOS", "45"))
user32 = ctypes.WinDLL("user32", use_last_error=True)


PROPRIA = False  # 2026-12-24: atividade que a própria Kira escolheu (services/vida.py)


class Parar(Exception):
    pass


class Ligacao:
    """Eventos e comandos com o servidor da Kira (ou nada, no modo de teste)."""

    def __init__(self, mid: str, com_servidor: bool) -> None:
        self.mid = mid
        self.on = com_servidor
        self.parar = False
        self.orientacoes: list[str] = []
        self.respostas: list[str] = []
        if self.on:
            import httpx
            port = os.getenv("KIRA_BACKEND_PORT") or "3000"
            self.http = httpx.Client(base_url=f"http://127.0.0.1:{port}", timeout=5,
                                     headers={"X-Kira-Internal": str(os.getenv("KIRA_INTERNAL_TOKEN") or "")})

    def evento(self, tipo: str, **dados) -> None:
        linha = {"t": time.time(), "tipo": tipo, **dados}
        with (PASTA / f"{self.mid}.log.jsonl").open("a", encoding="utf-8") as f:
            f.write(json.dumps(linha, ensure_ascii=False) + "\n")
        if self.on:
            try:
                self.http.post("/api/missao/evento", json={"id": self.mid, **linha})
            except Exception:
                pass
        else:
            print(f"[{tipo}] {json.dumps(dados, ensure_ascii=False)[:300]}", flush=True)

    def buscar(self) -> None:
        if not self.on:
            return
        try:
            d = self.http.get("/api/missao/comandos", params={"id": self.mid}).json()
        except Exception:
            return
        self.parar = self.parar or bool(d.get("parar"))
        self.orientacoes += [str(x) for x in d.get("orientacoes") or []]
        self.respostas += [str(x) for x in d.get("respostas") or []]


class VigiaEsc(threading.Thread):
    """Esc duas vezes (o usuário) = parar. Ignora o Esc que a própria missão apertou."""

    def __init__(self) -> None:
        super().__init__(daemon=True, name="missao-esc")
        self.disparou = False
        self.meu_esc_ate = 0.0

    def run(self) -> None:
        ultimo, antes = 0.0, False
        while not self.disparou:
            agora = user32.GetAsyncKeyState(0x1B) & 0x8000 != 0
            if agora and not antes and time.time() > self.meu_esc_ate:
                t = time.time()
                if t - ultimo < 0.7:
                    self.disparou = True
                ultimo = t
            antes = agora
            time.sleep(0.025)


class VigiaDono(threading.Thread):
    """Só nas atividades próprias: qualquer tecla/clique do usuário, ou o mouse andando, e ela solta o PC na hora.
    Os gestos dela levam a marca agir.TAG; o que chega sem a marca (inclusive por acesso remoto) é gente."""

    def __init__(self, esc: "VigiaEsc") -> None:
        super().__init__(daemon=True, name="missao-dono")
        self.esc, self.viu, self.sinal = esc, False, ""
        self._andou: list[tuple[float, float]] = []

    def gente(self, sinal: str = "") -> None:
        if not self.viu:
            self.viu, self.sinal = True, f"{time.strftime('%H:%M:%S')} {sinal}"  # só o tipo do gesto, nunca a tecla
            self.esc.disparou = True
            agir.LARGAR.set()
            threading.Thread(target=agir.soltar_tudo, daemon=True).start()

    def moveu(self, dist: float, agora: float) -> None:
        self._andou = [(t, d) for t, d in self._andou if agora - t < 1.2] + [(agora, dist)]
        if sum(d for _, d in self._andou) > 40:  # esbarrão na mesa não conta
            self.gente("mouse " + "+".join(f"{d:.0f}" for _, d in self._andou))

    def run(self) -> None:
        from ctypes import wintypes as w

        class MS(ctypes.Structure):
            _fields_ = [("pt", w.POINT), ("data", w.DWORD), ("flags", w.DWORD), ("time", w.DWORD), ("extra", ctypes.c_size_t)]

        class KB(ctypes.Structure):
            _fields_ = [("vk", w.DWORD), ("scan", w.DWORD), ("flags", w.DWORD), ("time", w.DWORD), ("extra", ctypes.c_size_t)]

        u = ctypes.WinDLL("user32", use_last_error=True)
        PROC = ctypes.WINFUNCTYPE(ctypes.c_ssize_t, ctypes.c_int, w.WPARAM, w.LPARAM)
        u.SetWindowsHookExW.argtypes, u.SetWindowsHookExW.restype = [ctypes.c_int, PROC, w.HINSTANCE, w.DWORD], w.HHOOK
        u.CallNextHookEx.argtypes, u.CallNextHookEx.restype = [w.HHOOK, ctypes.c_int, w.WPARAM, w.LPARAM], ctypes.c_ssize_t

        def mouse(n, wp, lp):
            if n >= 0:
                e = ctypes.cast(lp, ctypes.POINTER(MS)).contents
                if e.extra != agir.TAG:
                    if wp == 0x0200:
                        p = w.POINT()
                        u.GetCursorPos(ctypes.byref(p))
                        self.moveu(((e.pt.x - p.x) ** 2 + (e.pt.y - p.y) ** 2) ** 0.5, time.time())
                    else:
                        self.gente(f"clique {wp:#x} injetado={e.flags & 1} marca={e.extra:#x}")
            return u.CallNextHookEx(None, n, wp, lp)

        def tecla(n, wp, lp):
            if n >= 0 and ctypes.cast(lp, ctypes.POINTER(KB)).contents.extra != agir.TAG:
                k = ctypes.cast(lp, ctypes.POINTER(KB)).contents
                self.gente(f"tecla injetada={(k.flags >> 4) & 1} marca={k.extra:#x}")
            return u.CallNextHookEx(None, n, wp, lp)

        self._cbs = (PROC(mouse), PROC(tecla))  # guardados: o Windows chama estes ponteiros
        if not u.SetWindowsHookExW(14, self._cbs[0], None, 0) or not u.SetWindowsHookExW(13, self._cbs[1], None, 0):
            self.gente("sem vigia")  # sem conseguir vigiar, ela não usa o PC
            return
        msg = w.MSG()
        while u.GetMessageW(ctypes.byref(msg), None, 0, 0) > 0:
            pass


_ALHEIO = re.compile(r"whats\s?app|instagram|facebook|messenger|telegram|discord|gmail|outlook|hotmail|e-?mail|mercado\s?(livre|pago)|"
                     r"paypal|picpay|nubank|banco|\bpix\b|checkout|fazer login|sign in|criar conta|sign up|accounts\.google|"
                     r"visual studio code|powershell|prompt de comando|\bcmd\b|terminal|regedit|editor do registro|configura[cç][oõ]es|settings", re.I)
_DESTRUTIVO = re.compile(r"excluir|apagar|deletar|delete|formatar|desinstalar|lixeira|remover", re.I)
_SOLTOS = {"esperar", "pesquisar", "abrir_programa", "abrir_endereco", "abrir_pasta"}


def _barrado(acao: dict, visao) -> str:
    """Atividade própria: o que é dos outros fica de fora, por mais que ela queira. Devolve o motivo ou ''."""
    tipo = str(acao.get("tipo") or "")
    if tipo in _SOLTOS:
        if tipo != "pesquisar" and _ALHEIO.search(str(acao.get("texto") or "")):
            return "isso não é seu nem é para as suas atividades próprias; escolha outra coisa"
        return ""
    if tipo == "tecla" and str(acao.get("teclas") or acao.get("texto") or "").lower().replace(" ", "") in {"alt+f4", "win", "alt+tab", "ctrl+w", "win+d"}:
        return ""  # sair de um lugar proibido pode
    if _ALHEIO.search(f"{visao.janela} {visao.processo}"):
        return f"essa janela é do {kira_user_name()} (conversa, conta, compra ou sistema); saia dela sem mexer"
    if visao.processo.lower() == "explorer.exe" and tipo in ("digitar", "arrastar", "tecla", "clique_direito"):  # letra no menu do arquivo pode excluir
        return f"não mexa nos arquivos do {kira_user_name()}"
    alvo = next((e.nome for e in visao.elementos if e.n == acao.get("elemento")), "")
    if _DESTRUTIVO.search(alvo) and visao.processo.lower() == "explorer.exe":
        return f"não apague nada do {kira_user_name()}"
    return ""


def _xy(acao: dict, visao) -> tuple[int, int] | None:
    n = acao.get("elemento")
    if n:
        for e in visao.elementos:
            if e.n == int(n):
                return e.x, e.y
    if acao.get("x") is not None and acao.get("y") is not None:
        return visao.para_tela(float(acao["x"]), float(acao["y"]))
    return None


_CEREBRO = None


def executar(acao: dict, visao, overlay, esc: VigiaEsc) -> str:
    tipo = acao.get("tipo")
    if tipo == "pesquisar":
        if _CEREBRO is None:
            return "FALHOU: pesquisa indisponível"
        return "PESQUISA: " + _CEREBRO.pesquisar(str(acao.get("texto") or ""))
    if tipo in ("clicar", "clique_duplo", "clique_direito"):
        p = _xy(acao, visao)
        if not p:
            return "FALHOU: sem alvo (elemento inexistente)"
        if overlay:
            overlay.clique(*p)
        segurar = float(acao.get("segurar") or 0.06)  # 2026-12-23: pressão/tempo do toque ajustável (long-press)
        agir.clicar(*p, botao="right" if tipo == "clique_direito" else "left", vezes=2 if tipo == "clique_duplo" else 1, segurar=segurar)
        return "ok"
    if tipo == "digitar":
        p = _xy(acao, visao)
        if p:
            if overlay:
                overlay.clique(*p)
            agir.clicar(*p)
            time.sleep(0.15)
        # 2026-12-23: limpar:true (ou campo com alvo) seleciona tudo e substitui — evita colar e-mails/textos juntos
        if acao.get("limpar") or (p and acao.get("limpar") is not False):
            agir.tecla("ctrl+a")
            time.sleep(0.05)
            agir.tecla("delete")
            time.sleep(0.05)
        agir.digitar(str(acao.get("texto") or ""))
        return "ok"
    if tipo == "tecla":
        teclas = str(acao.get("teclas") or acao.get("texto") or "")
        if "esc" in teclas.lower():
            esc.meu_esc_ate = time.time() + 2.0
        agir.tecla(teclas)
        return "ok"
    if tipo == "rolar":
        p = _xy(acao, visao) or visao.para_tela(500, 500)
        agir.rolar(*p, int(acao.get("passos") or 3))
        return "ok"
    if tipo == "arrastar":
        p1 = _xy(acao, visao)
        # 2026-12-22: o modelo às vezes manda só y2 (linha vertical) ou só x2: o que faltar repete o ponto de saída
        if acao.get("x2") is None and acao.get("y2") is None:
            return "FALHOU: arrastar sem destino (mande x2 e y2)"
        if not p1:
            return "FALHOU: arrastar sem ponto de saída"
        m0 = visao.para_mil(*p1)
        x0 = float(acao.get("x") if acao.get("x") is not None else m0[0])
        y0 = float(acao.get("y") if acao.get("y") is not None else m0[1])
        p2 = visao.para_tela(float(acao["x2"]) if acao.get("x2") is not None else x0,
                             float(acao["y2"]) if acao.get("y2") is not None else y0)
        agir.arrastar(*p1, *p2)
        return "ok"
    if tipo == "tracar":
        import re as _re
        pts = [visao.para_tela(float(a), float(b)) for a, b in _re.findall(r"(-?\d+(?:\.\d+)?)\s*,\s*(-?\d+(?:\.\d+)?)", str(acao.get("texto") or ""))]
        if len(pts) < 2:
            return "FALHOU: tracar precisa de 2+ pontos em texto, ex. '300,400 600,400' (escala 0-1000)"
        agir.tracar(pts[:80])
        return f"ok ({len(pts)} pontos)"
    if tipo == "desenhar_paint":
        # 2026-12-22: desenho vetorial executado com precisão (cor exata, contorno + balde) — ver pintar.py
        from . import pintar
        return pintar.desenhar(str(acao.get("texto") or ""), verifica_esc=lambda: esc.disparou)
    if tipo == "esperar":
        time.sleep(min(max(int(acao.get("ms") or 800), 100), 5000) / 1000)
        return "ok"
    if tipo == "abrir_programa":
        agir.abrir_programa(str(acao.get("texto") or ""))
        time.sleep(1.5)
        return "ok"
    if tipo == "abrir_endereco":
        agir.abrir_endereco(str(acao.get("texto") or ""))
        time.sleep(2.0)
        return "ok"
    if tipo == "abrir_pasta":
        agir.abrir_pasta(str(acao.get("texto") or ""))
        time.sleep(1.2)
        return "ok"
    return f"tipo desconhecido: {tipo}"


def rodar(mid: str, objetivo: str, com_servidor: bool, mostrar_overlay: bool = True) -> dict:
    PASTA.mkdir(parents=True, exist_ok=True)
    lig = Ligacao(mid, com_servidor)
    esc = VigiaEsc()
    esc.start()
    dono = VigiaDono(esc) if PROPRIA else None
    if dono:
        dono.start()
    overlay = None
    if mostrar_overlay:
        from services.missao.overlay import Overlay
        overlay = Overlay()

    resultado: dict = {"status": "erro", "resumo": ""}

    def trabalho() -> None:
        nonlocal resultado
        kira_min = _minimiza_kira()
        try:
            resultado = _ciclo(mid, objetivo, lig, esc, overlay)
            if dono and dono.viu:
                lig.evento("dono_mexeu", sinal=dono.sinal)
                resultado = {**resultado, "status": "parada", "resumo": f"o {kira_user_name()} começou a usar o PC e eu larguei na hora, no meio do que fazia."}
        except Exception as exc:  # noqa: BLE001
            resultado = {"status": "erro", "resumo": f"erro interno: {type(exc).__name__}: {exc}"}
            lig.evento("erro", detalhe=traceback.format_exc()[-1500:])
        finally:
            agir.soltar_tudo()
            _restaura_kira(kira_min)
            esc.disparou = True
            lig.evento("fim", **resultado)
            if overlay:
                overlay.fim(("Missão concluída: " if resultado.get("status") == "concluida" else "Missão encerrada: ")
                            + str(resultado.get("resumo") or "")[:90])

    th = threading.Thread(target=trabalho, name="missao", daemon=True)
    th.start()
    if overlay:
        overlay.rodar()  # tkinter no fio principal; fecha sozinho ~3,5 s depois do fim
    th.join()
    return resultado


def _salva_frame_passo(mid: str, n: int, visao) -> None:
    """2026-12-23: durante TESTES (env KIRA_MISSAO_FRAMES=<pasta>), grava o print de cada passo para revisão.
    Fora de teste não grava nada. Quem ligou apaga a pasta no fim (sem resíduo no PC)."""
    pasta = os.getenv("KIRA_MISSAO_FRAMES")
    if not pasta:
        return
    try:
        import base64
        os.makedirs(pasta, exist_ok=True)
        with open(os.path.join(pasta, f"{mid}_p{n:02d}.jpg"), "wb") as f:
            f.write(base64.b64decode(visao.imagem_b64))
    except Exception:  # noqa: BLE001
        pass


def _minimiza_kira() -> list[int]:
    """2026-12-23: a janela da Kira (WPF) por cima do navegador fazia rolagens serem recusadas ("área da Kira").
    Durante a missão ela fica minimizada (sem animação = menos GPU); volta no fim. Só as janelas que estavam à mostra."""
    feitas: list[int] = []
    try:
        import ctypes
        from ctypes import wintypes
        import psutil
        pids = {p.pid for p in psutil.process_iter(["name"]) if (p.info["name"] or "").lower() == "kirawpf.exe"}
        if not pids:
            return feitas
        u = ctypes.windll.user32
        achadas: list[int] = []

        def cb(h, _l):
            pid = wintypes.DWORD()
            u.GetWindowThreadProcessId(h, ctypes.byref(pid))
            if pid.value in pids and u.IsWindowVisible(h) and not u.IsIconic(h) and u.GetWindowTextLengthW(h) > 0:
                t = ctypes.create_unicode_buffer(80)
                u.GetWindowTextW(h, t, 80)
                if "bloque" not in t.value.lower():  # 2026-12-24: nunca tira a tela de bloqueio da frente
                    achadas.append(h)
            return True
        u.EnumWindows(ctypes.WINFUNCTYPE(ctypes.c_bool, wintypes.HWND, wintypes.LPARAM)(cb), 0)
        for h in achadas:
            u.ShowWindow(h, 6)  # SW_MINIMIZE
            feitas.append(h)
    except Exception:
        pass
    return feitas


def _restaura_kira(janelas: list[int]) -> None:
    try:
        import ctypes
        for h in janelas:
            ctypes.windll.user32.ShowWindow(h, 4)  # SW_SHOWNOACTIVATE: volta sem roubar o foco do que ela abriu
    except Exception:
        pass


_NAVEGADORES = {"opera.exe", "chrome.exe", "msedge.exe", "firefox.exe", "brave.exe", "vivaldi.exe"}


def _maximiza_navegador_pequeno() -> None:
    """2026-12-23: navegador em janela pequena (Opera GX 440x200 atrás da Kira) = ela via um pedaço da página e
    achava que a busca falhou (10 min presa no Mercado Livre). Navegador na frente e pequeno -> maximiza."""
    try:
        import ctypes
        from ctypes import wintypes
        hwnd, _titulo, proc = tela.janela_da_frente()
        if not hwnd or proc not in _NAVEGADORES:
            return
        u = ctypes.windll.user32
        if u.IsZoomed(hwnd):
            return
        r = wintypes.RECT()
        u.GetWindowRect(hwnd, ctypes.byref(r))
        if (r.right - r.left) < u.GetSystemMetrics(0) * 0.7 or (r.bottom - r.top) < u.GetSystemMetrics(1) * 0.7:
            u.ShowWindow(hwnd, 3)  # SW_MAXIMIZE
            time.sleep(0.6)
    except Exception:
        pass


def _ciclo(mid: str, objetivo: str, lig: Ligacao, esc: VigiaEsc, overlay) -> dict:
    from services.missao.donas import Donas, no_x_da_janela
    donas = Donas(objetivo, PROPRIA)  # o que já estava aberto não é dela para fechar
    cerebro = Cerebro()
    global _CEREBRO
    _CEREBRO = cerebro
    mem = Memoria(objetivo=objetivo)
    mem.propria = PROPRIA
    inicio = time.time()
    hashes: list[str] = []
    assinaturas: list[str] = []
    recusas = 0
    avisou_tempo = False
    ultima_reflexao = 0  # 2026-12-23: em que passo ela parou para pensar por último (metacognição)

    def _fecho(r: dict) -> dict:
        """No fim da missão a Kira tira lições (cresce) — roda uma vez, com o resultado real, antes de fechar o cérebro."""
        try:
            _consolidar_aprendizado(cerebro, mem, r, lig)
        except Exception as exc:  # noqa: BLE001
            lig.evento("consolidar_falhou", erro=str(exc)[:120])
        return r

    lig.evento("inicio", objetivo=objetivo)
    try:
        for n in range(1, MAX_PASSOS + 1):
            lig.buscar()
            if esc.disparou or lig.parar:
                return _fecho({"status": "parada", "resumo": "parei porque você mandou (Esc Esc ou pedido)."})
            passou = (time.time() - inicio) / 60
            if PROPRIA and passou > MAX_MINUTOS and not avisou_tempo:
                avisou_tempo = True  # 2026-12-24: o tempo que ela se deu acabou: guarda o que fez em vez de perder tudo
                mem.orientacoes.append(f"(não é o {kira_user_name()}, é o seu relógio) O tempo que você se deu acabou. Não comece nada novo: se fez algo que quer "
                                       "guardar, salve AGORA na sua pasta, com nome completo (pasta e arquivo .png), e conclua no próximo passo.")
            if passou > MAX_MINUTOS + (5 if PROPRIA else 0):
                return _fecho({"status": "tempo", "resumo": f"passei de {MAX_MINUTOS:.0f} minutos e parei. {mem.notas[:200]}"})
            if lig.orientacoes:
                mem.orientacoes += lig.orientacoes
                lig.orientacoes = []
            if lig.respostas:
                mem.respostas += lig.respostas
                lig.respostas = []
            _maximiza_navegador_pequeno()
            visao = tela.ver()
            _salva_frame_passo(mid, n, visao)  # só quando KIRA_MISSAO_FRAMES está ligado (testes); apagado depois
            h = hashlib.md5(visao.imagem_b64[::97].encode()).hexdigest()
            hashes.append(h)
            if overlay:
                overlay.status("olhando a tela…")
            dec = None
            for espera in (0, 4, 10, 20):  # 2026-12-23: 503 do Gemini derrubava a missão na 2ª falha; agora insiste ~35 s
                if espera:
                    time.sleep(espera)
                    if esc.disparou or lig.parar:
                        return _fecho({"status": "parada", "resumo": "parei porque você mandou (Esc Esc ou pedido)."})
                try:
                    dec = cerebro.decidir(mem, visao)
                    break
                except RuntimeError as exc:
                    lig.evento("cerebro_falhou", motivo=str(exc))
                    ultimo_erro = exc
                    cerebro.lento.clear() if hasattr(cerebro, "lento") else None  # 503 passa: volta a tentar todos
            if dec is None:
                return _fecho({"status": "erro", "resumo": f"o Gemini não respondeu ({ultimo_erro})."})
            mem.plano = str(dec.get("plano") or mem.plano)[:1200]
            mem.notas = str(dec.get("notas") or mem.notas)[:1500]
            mem.reflexao = ""  # a reflexão já entrou no contexto desta decisão; não repete nos próximos passos
            mem.ultima_hipotese = str(dec.get("hipotese") or "")[:300]
            if dec.get("licao"):  # 2026-12-23: aprendeu algo sobre ESTE app -> guarda para as próximas missões neste app
                try:
                    from services.missao import aprendizado
                    aprendizado.guardar(visao.processo or visao.janela, str(dec["licao"]))
                except Exception:  # noqa: BLE001
                    pass
            # 2026-12-23: aprendizado que atravessa missões (a mente dela) — estratégia geral, o que sabe do usuário, curiosidade
            try:
                from services.missao import mente
                if dec.get("estrategia"):
                    mente.aprender_estrategia(str(dec["estrategia"]))
                    mem.aprendi_geral.append(str(dec["estrategia"])[:200])
                if dec.get("sobre_dono"):
                    mente.anotar_sobre_dono(str(dec["sobre_dono"]))
                if dec.get("curiosidade"):
                    mente.anotar_curiosidade(str(dec["curiosidade"]))
            except Exception:  # noqa: BLE001
                pass
            if dec.get("curiosidade"):
                lig.evento("curiosidade", texto=str(dec["curiosidade"])[:200])
            if dec.get("iniciativa"):
                lig.evento("iniciativa", texto=str(dec["iniciativa"])[:200])
            try:
                conf = float(dec.get("confianca")) if dec.get("confianca") is not None else None
            except (TypeError, ValueError):
                conf = None
            pens = str(dec.get("pensamento") or "")
            if overlay:
                overlay.status(pens[:110] or "pensando…")
            status = dec.get("status") or "continuar"
            acoes = list(dec.get("acoes") or [])[:4]
            lig.evento("passo", n=n, pensamento=pens[:300], acoes=acoes, status=status, janela=visao.janela[:80],
                       modelo=dec.get("_modelo"), elementos=len(visao.elementos),
                       hipotese=mem.ultima_hipotese[:200], confianca=conf)
            if dec.get("falar"):
                lig.evento("falar", texto=str(dec["falar"])[:200])

            if status in ("perguntar", "confirmar"):
                pergunta = str(dec.get("pergunta") or "Posso continuar?")[:300]
                if PROPRIA:  # ninguém pediu isto: não incomoda o usuário; o que exigiria um sim dele simplesmente não acontece
                    mem.passos.append(Passo(n, pens, [], f"Você ia perguntar '{pergunta}', mas isto é coisa sua. Decida sozinha; se era algo que "
                                            f"precisa da autorização do {kira_user_name()} (conta, dinheiro, mensagem, apagar), NÃO faça: escolha outro caminho ou encerre."))
                    continue
                lig.evento("pergunta", texto=pergunta, confirmar=status == "confirmar")
                if overlay:
                    overlay.status("esperando você: " + pergunta[:90])
                resp = _esperar_resposta(lig, esc)
                if resp is None:
                    return _fecho({"status": "parada", "resumo": "fiquei esperando sua resposta e parei."})
                mem.respostas.append(f"P: {pergunta} -> R: {resp}")
                mem.passos.append(Passo(n, pens, [], f"perguntei e o {kira_user_name()} respondeu: {resp}"))
                continue
            if status == "concluida" and not acoes:
                # 2026-12-22: conferente independente antes de aceitar (ela dizia "pronto" com o Paint vazio)
                veredito = {"cumprido": True, "falta": ""}
                try:
                    if not PROPRIA:  # coisa dela: quem diz se está pronto é ela (a conferência a deixava frustrada à toa)
                        veredito = cerebro.verificar(mem, visao)
                except Exception as exc:  # noqa: BLE001 - sem conferente (rede) não trava a missão
                    lig.evento("conferencia_falhou", erro=str(exc)[:120])
                if veredito.get("cumprido") is False:
                    recusas += 1
                    falta = str(veredito.get("falta") or "")[:300]
                    lig.evento("conferencia", cumprido=False, falta=falta, vez=recusas)
                    if recusas >= 3:
                        return _fecho({"status": "impossivel", "passos": n, "tokens": cerebro.tokens,
                                "resumo": f"tentei, mas não consegui deixar como pedido. Faltou: {falta}"})
                    mem.passos.append(Passo(n, pens, [], f"CONFERÊNCIA REPROVOU: a tela NÃO mostra o objetivo cumprido. Falta: {falta}. Continue e faça o que falta."))
                    continue
                return _fecho({"status": "concluida", "resumo": str(dec.get("resumo") or "pronto.")[:600], "passos": n,
                        "tokens": cerebro.tokens})
            if status == "impossivel":
                return _fecho({"status": "impossivel", "resumo": str(dec.get("resumo") or "não consegui.")[:600], "passos": n})

            resultados = []
            for a in acoes:
                if esc.disparou:
                    break
                motivo_barrado = _barrado(a, visao) if PROPRIA else ""
                if not motivo_barrado and a.get("tipo") in ("tecla", "clicar"):
                    frente = tela.janela_da_frente()[0]
                    ponto = _xy(a, visao) if a["tipo"] == "clicar" else None
                    motivo_barrado = donas.recusa(a, frente, bool(ponto) and no_x_da_janela(frente, *ponto))
                if motivo_barrado:
                    resultados.append(f"RECUSADO: {motivo_barrado}")
                    continue
                try:
                    donas.antes_de(a)
                    resultados.append(executar(a, visao, overlay, esc))
                    donas.depois_de(a)
                except agir.Recusado as exc:
                    resultados.append(f"RECUSADO pela segurança: {exc}")
                except Exception as exc:  # noqa: BLE001
                    resultados.append(f"falhou: {type(exc).__name__}: {exc}")
                time.sleep(0.25)
            res = ", ".join(resultados) or "sem ações"
            if len(hashes) >= 4 and len(set(hashes[-4:])) == 1:
                res += " | ATENÇÃO: a tela não mudou nos últimos 4 passos; tente outro caminho."
            # 2026-12-22: repetindo as mesmas ações (calculadora: 25 passos clicando quase igual) = muda de estratégia
            assin = json.dumps([(x.get("tipo"), x.get("elemento"), x.get("texto"), x.get("teclas")) for x in acoes], ensure_ascii=False)
            assinaturas.append(assin)
            if acoes and assinaturas.count(assin) >= 3:
                res += (" | ATENÇÃO: você já repetiu exatamente estas ações 3 vezes sem resolver. MUDE de estratégia agora"
                        " (use o teclado: digite o texto/expressão inteira; ou outro caminho). Não repita de novo.")
            if len(assinaturas) >= 12 and len(set(assinaturas[-12:])) <= 4:
                res += " | ATENÇÃO: você está andando em círculos nos últimos 12 passos; pare, pense e tente um caminho bem diferente."
            # 2026-12-22: "concluída" junto com ações = ainda não conferiu; olha a tela mais uma vez antes de encerrar
            if status == "concluida":
                res += " | Você marcou concluída junto com ações: CONFIRA na captura nova se ficou tudo certo e só então conclua (sem ações)."
            mem.passos.append(Passo(n, pens, acoes, res))

            # 2026-12-23: METACOGNIÇÃO — quando empaca (tela/ações repetidas, pouca confiança) ou de tempos em tempos,
            # ela PARA e pensa sobre o próprio raciocínio, com uma chamada separada, e muda de abordagem sozinha.
            travada = ("ATENÇÃO:" in res) or (conf is not None and conf < 0.35 and n - ultima_reflexao >= 2)
            periodica = (n - ultima_reflexao) >= 14
            if (travada or periodica) and n >= 3 and not esc.disparou:
                motivo = "você está empacada (repetindo ou sem avançar)" if travada else "faz um tempo que não para para pensar"
                try:
                    if overlay:
                        overlay.status("pensando no caminho…")
                    ref = cerebro.refletir(mem, visao, motivo)
                    partes = []
                    if ref.get("rumo_certo") is False:
                        partes.append("você reconheceu que NÃO está no caminho certo.")
                    if ref.get("suposicao_errada"):
                        partes.append("suposição que estava errada: " + str(ref["suposicao_errada"]))
                    if ref.get("nova_abordagem"):
                        partes.append("caminho novo para tentar AGORA: " + str(ref["nova_abordagem"]))
                    mem.reflexao = " ".join(partes)[:700]
                    if ref.get("plano"):
                        mem.plano = str(ref["plano"])[:1200]
                    ultima_reflexao = n
                    lig.evento("reflexao", rumo_certo=ref.get("rumo_certo"), nova_abordagem=str(ref.get("nova_abordagem") or "")[:200])
                except Exception as exc:  # noqa: BLE001 - sem reflexão (rede) não trava a missão
                    lig.evento("reflexao_falhou", erro=str(exc)[:120])

            time.sleep(0.7)  # a tela assenta antes de olhar de novo
        return _fecho({"status": "limite", "resumo": f"cheguei a {MAX_PASSOS} passos e parei. {mem.notas[:200]}"})
    finally:
        cerebro.fechar()


def _consolidar_aprendizado(cerebro, mem, resultado: dict, lig: Ligacao) -> None:
    """2026-12-23: no fim de CADA missão a Kira olha para trás e tira lições — é o que a faz crescer de uma missão para
    a outra. Guarda na mente dela (estratégia geral, o que percebeu do usuário) e fecha a missão no diário com o que faria
    diferente. Nunca derruba a missão se falhar; dá no máximo uma chamada barata ao Gemini."""
    status = str(resultado.get("status") or "")
    aprendi = faria = ""
    try:
        from services.missao import mente
    except Exception:  # noqa: BLE001
        return
    try:
        c = cerebro.consolidar(mem, status)
    except Exception:  # noqa: BLE001 - sem rede: ainda registra a missão no diário com o que já tem
        c = {}
    if c.get("estrategia_geral"):
        mente.aprender_estrategia(str(c["estrategia_geral"]))
        aprendi = str(c["estrategia_geral"])
    if c.get("sobre_dono"):
        mente.anotar_sobre_dono(str(c["sobre_dono"]))
    faria = str(c.get("faria_diferente") or "")
    # se o Gemini não deu nada, aproveita o que ela já formou durante a missão
    if not aprendi and mem.aprendi_geral:
        aprendi = mem.aprendi_geral[-1]
    mente.registrar_missao(mem.objetivo, status, aprendi=aprendi, faria_diferente=faria)
    lig.evento("aprendizado", estrategia=aprendi[:200], faria_diferente=faria[:200])


def _esperar_resposta(lig: Ligacao, esc: VigiaEsc, minutos: float = 6) -> str | None:
    if not lig.on:  # teste direto: pergunta no terminal
        try:
            return input(f"Resposta do {kira_user_name()}> ").strip() or "pode continuar"
        except EOFError:
            return "pode continuar"
    fim = time.time() + minutos * 60
    while time.time() < fim:
        if esc.disparou:
            return None
        lig.buscar()
        if lig.parar:
            return None
        if lig.respostas:
            r = "; ".join(lig.respostas)
            lig.respostas = []
            return r
        if lig.orientacoes:
            r = "; ".join(lig.orientacoes)
            lig.orientacoes = []
            return r
        time.sleep(1.0)
    return None


def main() -> None:
    ap = argparse.ArgumentParser()
    ap.add_argument("--id")
    ap.add_argument("--objetivo")
    ap.add_argument("--sem-servidor", action="store_true")
    ap.add_argument("--sem-overlay", action="store_true")
    a = ap.parse_args()
    from dotenv import load_dotenv
    load_dotenv(BASE / "agent" / ".env")
    load_dotenv(BASE / ".env")
    mid = a.id or time.strftime("teste_%Y%m%d_%H%M%S")
    objetivo = a.objetivo
    if not objetivo:
        pedido = json.loads((PASTA / f"{mid}.json").read_text(encoding="utf-8"))
        objetivo = pedido["objetivo"]
        global PROPRIA, MAX_MINUTOS
        PROPRIA = bool(pedido.get("propria"))
        if PROPRIA and pedido.get("minutos"):
            MAX_MINUTOS = min(MAX_MINUTOS, float(pedido["minutos"]))
    r = rodar(mid, objetivo, com_servidor=not a.sem_servidor, mostrar_overlay=not a.sem_overlay)
    print(json.dumps(r, ensure_ascii=False), flush=True)


if __name__ == "__main__":
    main()
