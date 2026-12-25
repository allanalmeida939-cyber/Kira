"""2026-12-22: desenho caprichado no Paint (Windows 10) a partir de uma descrição vetorial.

O modelo da missão errava a paleta (os quadradinhos de cor não aparecem para a acessibilidade) e desenhava em cima da
barra de ferramentas. Aqui ele só DESCREVE o desenho (formas, pontos 0-1000 e cores #RRGGBB) e a Kira executa com
precisão: escolhe a cor exata em "Editar cores", contorna com o Lápis e pinta por dentro com o Balde.

Formato (JSON):
{"limpar": true, "proporcao": 1.43, "formas": [
  {"forma": "retangulo", "x": 0, "y": 0, "w": 1000, "h": 1000, "cor": "#009c3b"},
  {"forma": "poligono", "pontos": "500,60 940,500 500,940 60,500", "cor": "#ffdf00"},
  {"forma": "elipse", "cx": 500, "cy": 500, "rx": 250, "ry": 250, "cor": "#002776"},
  {"forma": "linha", "pontos": "100,900 900,900", "espessura": 8, "cor": "#000000"}]}
Coordenadas 0-1000 dentro da área do desenho (um quadro com a proporção pedida, centrado na tela branca do Paint).
Ordem = do fundo para a frente (sombras antes do objeto, detalhes por último).
"""

from __future__ import annotations
from services.kira_user import kira_user_name  # instalador: nome escolhido pelo usuário

import ctypes
import json
import logging
import math
import re
import time
from ctypes import wintypes
from pathlib import Path

import mss
from PIL import Image

from . import agir, tela

log = logging.getLogger("kira.missao.pintar")

_u = ctypes.windll.user32
PLANOS = Path(__file__).resolve().parents[2] / "memory" / "local" / "vida"


def _hex(c: str) -> tuple[int, int, int]:
    c = str(c or "").strip().lstrip("#")
    if len(c) == 3:
        c = "".join(ch * 2 for ch in c)
    try:
        return int(c[0:2], 16), int(c[2:4], 16), int(c[4:6], 16)
    except (ValueError, IndexError):
        return 0, 0, 0


def _pontos(txt: str) -> list[tuple[float, float]]:
    return [(float(a), float(b)) for a, b in re.findall(r"(-?\d+(?:\.\d+)?)\s*,\s*(-?\d+(?:\.\d+)?)", str(txt or ""))]


def _dentro(px: float, py: float, poly: list[tuple[float, float]]) -> bool:
    ok = False
    j = len(poly) - 1
    for i in range(len(poly)):
        xi, yi = poly[i]
        xj, yj = poly[j]
        if (yi > py) != (yj > py) and px < (xj - xi) * (py - yi) / ((yj - yi) or 1e-9) + xi:
            ok = not ok
        j = i
    return ok


def _elipse(cx, cy, rx, ry, n=96):
    return [(cx + rx * math.cos(2 * math.pi * k / n), cy + ry * math.sin(2 * math.pi * k / n)) for k in range(n)]


def _faixa(pts, esp):
    """Linha grossa como polígono (um retângulo por segmento)."""
    polys = []
    for (x1, y1), (x2, y2) in zip(pts, pts[1:]):
        dx, dy = x2 - x1, y2 - y1
        L = math.hypot(dx, dy) or 1
        nx, ny = -dy / L * esp / 2, dx / L * esp / 2
        polys.append([(x1 + nx, y1 + ny), (x2 + nx, y2 + ny), (x2 - nx, y2 - ny), (x1 - nx, y1 - ny)])
    return polys


class Paint:
    def __init__(self) -> None:
        hwnd, titulo, proc = tela.janela_da_frente()
        if "paint" not in (titulo or "").lower() and "mspaint" not in (proc or "").lower():
            raise RuntimeError("o Paint precisa estar na frente (abra o Paint antes)")
        self.hwnd = hwnd
        self._cor_atual = None
        self._ferramenta = None
        self._tamanho = None
        self._atualiza()

    # --- leitura da janela -------------------------------------------------------------------------------------------
    def _els(self):
        r = wintypes.RECT()
        _u.GetWindowRect(self.hwnd, ctypes.byref(r))
        return tela.elementos_da_janela(self.hwnd, (r.left, r.top, r.right, r.bottom))

    def _el(self, nome: str):
        for e in self._els_cache:
            if e.nome == nome:
                return e
        self._els_cache = self._els()
        for e in self._els_cache:
            if e.nome == nome:
                return e
        raise RuntimeError(f"não achei '{nome}' no Paint")

    def _atualiza(self) -> None:
        self._els_cache = self._els()
        view = None
        P = ctypes.WINFUNCTYPE(ctypes.c_bool, wintypes.HWND, wintypes.LPARAM)

        def cb(h, _l):
            nonlocal view
            b = ctypes.create_unicode_buffer(64)
            _u.GetClassNameW(h, b, 64)
            if b.value == "MSPaintView" and _u.IsWindowVisible(h):
                r = wintypes.RECT()
                _u.GetWindowRect(h, ctypes.byref(r))
                view = (r.left, r.top, r.right, r.bottom)
                return False
            return True
        _u.EnumChildWindows(self.hwnd, P(cb), 0)
        if not view:
            raise RuntimeError("área de desenho do Paint não encontrada")
        l, t, r, b = view
        nomes = {e.nome for e in self._els_cache}
        if "Uma linha acima" in nomes:
            r -= 17
        if "Uma coluna à esquerda" in nomes:
            b -= 17
        # tamanho da imagem e zoom no rodapé ("1351 × 740px", "100%")
        W = H = None
        zoom = 1.0
        for e in self._els_cache:
            m = re.match(r"^\s*(\d+)\s*[×x]\s*(\d+)", e.nome.replace("\u200f", ""))
            if m and e.tipo == "texto":
                W, H = int(m.group(1)), int(m.group(2))
            m2 = re.match(r"^\s*(\d+)%\s*$", e.nome)
            if m2:
                zoom = int(m2.group(1)) / 100
        self.area = (l, t, r, b)
        cl, ct = l + 5, t + 5   # a imagem começa 5 px depois do canto da área (sem rolagem)
        cr, cb_ = r - 2, b - 2
        if W and H:
            cr, cb_ = min(cr, cl + int(W * zoom) - 1), min(cb_, ct + int(H * zoom) - 1)
        self.tela_branca = (cl, ct, cr, cb_)

    # --- ações -------------------------------------------------------------------------------------------------------
    def _clicar_el(self, nome: str) -> None:
        e = self._el(nome)
        agir.clicar(e.x, e.y)
        time.sleep(0.12)

    def ferramenta(self, nome: str) -> None:
        if self._ferramenta != nome:
            self._clicar_el(nome)
            self._ferramenta = nome

    # --- pincel/spray (pintura à mão, com degradê por sobreposição) ---------------------------------------------------
    _MAPA_PINCEL = {
        "spray": "Spray", "aerografo": "Spray", "aerógrafo": "Spray", "aerosol": "Spray",
        "pincel": "Pincel", "brush": "Pincel",
        "oleo": "Pincel a óleo", "óleo": "Pincel a óleo", "oil": "Pincel a óleo",
        "aquarela": "Pincel de aquarela", "watercolor": "Pincel de aquarela",
        "marcador": "Marcador", "marker": "Marcador",
        "giz": "Giz de Cera", "cera": "Giz de Cera", "crayon": "Giz de Cera",
        "caligrafia": "Pincel de caligrafia 1", "natural": "Pincel natural",
    }

    def _abrir_e_escolher(self, abridor: str, item: str, idx: int = 0) -> bool:
        """Abre um dropdown do Paint (Pincéis/Tamanho) e clica num item da galeria pelo nome."""
        els = [e for e in self._els() if e.nome == abridor]
        if not els:
            return False
        alvo = els[idx] if idx < len(els) else els[-1]
        agir.clicar(alvo.x, alvo.y)
        time.sleep(0.6)
        h2, _t2, _p2 = tela.janela_da_frente()
        rr = wintypes.RECT()
        _u.GetWindowRect(h2, ctypes.byref(rr))
        els2 = tela.elementos_da_janela(h2, (rr.left, rr.top, rr.right, rr.bottom))
        it = next((e for e in els2 if e.nome == item), None)
        if not it:
            agir.tecla("esc")
            return False
        agir.clicar(it.x, it.y)
        time.sleep(0.2)
        return True

    def pincel(self, tipo: str) -> None:
        item = self._MAPA_PINCEL.get(str(tipo or "pincel").lower(), "Pincel")
        chave = ("pincel", item)
        if self._ferramenta == chave:
            return
        if self._abrir_e_escolher("Pincéis", item, idx=1):
            self._ferramenta = chave

    def tamanho(self, px) -> None:
        opts = ((1, "1px"), (3, "3px"), (5, "5px"), (8, "8px"))
        nome = min(opts, key=lambda o: abs(o[0] - float(px or 3)))[1]
        if self._tamanho == nome:
            return
        if self._abrir_e_escolher("Tamanho", nome, idx=0):
            self._tamanho = nome

    def pincelar(self, pts: list[tuple[int, int]], rgb, tipo="pincel", tam=3, passes=1) -> None:
        """Pinta um traço à mão com pincel/spray. passes repete o traço (spray = acumula tinta, mistura com a cor de baixo)."""
        if not pts:
            return
        l, t, r, b = self.tela_branca
        pts = [(min(max(int(x), l), r), min(max(int(y), t), b)) for x, y in pts]
        self.cor(rgb)
        self.pincel(tipo)
        self.tamanho(tam)
        passes = int(max(1, min(6, passes)))
        for _ in range(passes):
            if len(pts) >= 2:
                agir.tracar(pts, rapido=False)
            else:
                agir.clicar(pts[0][0], pts[0][1])
            time.sleep(0.04)

    def cor(self, rgb: tuple[int, int, int]) -> None:
        if self._cor_atual == rgb:
            return
        self._clicar_el("Cor 1")
        self._clicar_el("Editar cores")
        hd = None
        for _ in range(20):
            time.sleep(0.1)
            hd, tit, _p = tela.janela_da_frente()
            if "editar cores" in (tit or "").lower():
                break
        else:
            raise RuntimeError("a janela Editar cores não abriu")
        els = tela.elementos_da_janela(hd, (0, 0, 10000, 10000))
        campos = {e.nome: e for e in els if e.tipo == "campo"}
        for nome, v in (("Vermelho:", rgb[0]), ("Verde:", rgb[1]), ("Azul:", rgb[2])):
            e = campos.get(nome)
            if not e:
                raise RuntimeError(f"campo {nome} não encontrado")
            agir.clicar(e.x, e.y, vezes=2)
            agir.tecla("ctrl+a")
            agir.digitar(str(int(v)))
        ok = next((e for e in els if e.nome == "OK"), None)
        if ok:
            agir.clicar(ok.x, ok.y)
        else:
            agir.tecla("enter")
        time.sleep(0.25)
        self._cor_atual = rgb

    def limpar(self) -> None:
        # foco na janela sem riscar nada (clique na barra de status) e: selecionar tudo + apagar = branco (Cor 2)
        r = wintypes.RECT()
        _u.GetWindowRect(self.hwnd, ctypes.byref(r))
        agir.clicar((r.left + r.right) // 2, r.bottom - 14)
        time.sleep(0.15)
        self._clicar_el("Selecionar")
        agir.tecla("ctrl+a")
        time.sleep(0.15)
        agir.tecla("delete")
        time.sleep(0.25)
        self._ferramenta = None

    def _captura(self, box):
        l, t, r, b = box
        with mss.mss() as s:
            sh = s.grab({"left": l, "top": t, "width": max(1, r - l), "height": max(1, b - t)})
        return Image.frombytes("RGB", sh.size, sh.rgb)

    def poligono_cheio(self, pts: list[tuple[int, int]], rgb) -> None:
        """Contorno fechado com o Lápis na cor e balde por dentro (vários cliques se a área tiver pedaços separados)."""
        if len(pts) < 3:
            return
        l, t, r, b = self.tela_branca
        pts = [(min(max(int(x), l), r), min(max(int(y), t), b)) for x, y in pts]
        self.cor(rgb)
        self.ferramenta("Lápis")
        agir.tracar(pts + [pts[0]], rapido=True)
        xs, ys = [p[0] for p in pts], [p[1] for p in pts]
        bx = (min(xs), min(ys), max(xs) + 1, max(ys) + 1)
        if bx[2] - bx[0] < 3 or bx[3] - bx[1] < 3:
            return
        self.ferramenta("Preencher com cor")
        passo = max(2, min(bx[2] - bx[0], bx[3] - bx[1]) // 14)
        grade = [(xx, yy) for yy in range(bx[1] + 1, bx[3] - 1, passo) for xx in range(bx[0] + 1, bx[2] - 1, passo)
                 if _dentro(xx, yy, pts)]

        def falta(img):
            out = []
            for xx, yy in grade:
                c = img.getpixel((xx - bx[0], yy - bx[1]))
                if max(abs(c[0] - rgb[0]), abs(c[1] - rgb[1]), abs(c[2] - rgb[2])) > 10:
                    out.append((xx, yy))
            return out

        # um clique de balde por pedaço ainda sem a cor; recaptura só a caixa da forma depois de cada clique
        for _ in range(30):
            alvos = falta(self._captura(bx))
            if not alvos:
                break
            # prefere o ponto mais "no meio" da área que falta (longe da borda, onde o balde não escapa)
            mx = sum(a[0] for a in alvos) / len(alvos)
            my = sum(a[1] for a in alvos) / len(alvos)
            xx, yy = min(alvos, key=lambda a: (a[0] - mx) ** 2 + (a[1] - my) ** 2)
            agir.clicar(xx, yy)
            time.sleep(0.06)

    def ajustar_tela(self) -> None:
        """Tela branca pequena (Paint recém-aberto: 281x237) = desenho minúsculo: arrasta o canto para ocupar a área."""
        l, t, r, b = self.tela_branca
        vl, vt, vr, vb = self.area
        if (vr - r) < 60 and (vb - b) < 60:
            return
        self.ferramenta("Selecionar")
        agir.arrastar(r + 3, b + 3, vr - 12, vb - 12)
        time.sleep(0.5)
        self._ferramenta = None
        self._atualiza()


def desenhar(spec_txt: str, verifica_esc=None) -> str:
    if isinstance(spec_txt, str) and spec_txt.strip().strip('"').lower().endswith(".json"):  # plano pronto (services/vida_fazeres.py)
        arq = Path(spec_txt.strip().strip('"'))
        if arq.parent != PLANOS or not arq.is_file():
            return "FALHOU: não achei o plano do desenho"
        spec_txt = arq.read_text(encoding="utf-8")
    try:
        spec = json.loads(spec_txt) if isinstance(spec_txt, str) else dict(spec_txt)
    except (TypeError, ValueError) as exc:
        return f"FALHOU: desenho em JSON inválido ({exc})"
    formas = spec.get("formas") or []
    pintura = spec.get("pintura") or []
    if not isinstance(formas, list):
        formas = []
    if not isinstance(pintura, list):
        pintura = []
    if not formas and not pintura:
        return "FALHOU: desenho sem 'formas' nem 'pintura'"
    try:
        p = Paint()
        if spec.get("limpar", True):
            p.ajustar_tela()
            p.limpar()
        l, t, r, b = p.tela_branca
        W, H = r - l, b - t
        prop = _num(spec.get("proporcao"), 0.0) or (W / max(1, H))
        margem = 0.04
        aw, ah = W * (1 - 2 * margem), H * (1 - 2 * margem)
        if aw / ah > prop:
            aw = ah * prop
        else:
            ah = aw / prop
        ox, oy = l + (W - aw) / 2, t + (H - ah) / 2

        def M(x, y):
            return ox + float(x) * aw / 1000.0, oy + float(y) * ah / 1000.0

        feitas = 0
        puladas = 0  # 2026-12-25: forma com número/tipo errado é pulada, não derruba o desenho todo
        for f in formas[:min(240, int(_num(spec.get("max"), 120.0) or 120))]:
            if verifica_esc and verifica_esc():
                return f"parado pelo {kira_user_name()} depois de {feitas} formas"
            try:
                if _forma(p, f, M, aw, ah):
                    feitas += 1
            except (TypeError, ValueError, AttributeError, KeyError, ZeroDivisionError) as exc:
                puladas += 1
                log.warning("forma pulada (%s): %r", exc, f if isinstance(f, dict) else type(f).__name__)
        pintadas = 0
        for s in pintura[:300]:
            if verifica_esc and verifica_esc():
                return f"parado pelo {kira_user_name()} ({feitas} formas, {pintadas} traços)"
            if not isinstance(s, dict):
                continue
            try:
                pts = [M(x, y) for x, y in _pontos(s.get("traco") or s.get("pontos") or "")]
                if not pts:
                    continue
                p.pincelar(
                    [(int(a), int(c)) for a, c in pts],
                    _hex(s.get("cor") or "#000000"),
                    tipo=s.get("ferramenta") or s.get("pincel") or "pincel",
                    tam=s.get("tamanho") or s.get("tam") or 3,
                    passes=s.get("passes") or s.get("repetir") or 1,
                )
            except (TypeError, ValueError, AttributeError, KeyError, ZeroDivisionError) as exc:
                puladas += 1
                log.warning("traço pulado (%s)", exc)
                continue
            pintadas += 1
        extra = f", {puladas} com erro puladas" if puladas else ""
        if pintadas and feitas:
            return f"ok ({feitas} formas + {pintadas} traços de pincel/spray{extra})"
        if pintadas:
            return f"ok ({pintadas} traços de pincel/spray{extra})"
        if not feitas and puladas:
            return f"FALHOU: todas as {puladas} formas tinham números errados"
        return f"ok ({feitas} formas desenhadas{extra})"
    except RuntimeError as exc:
        return f"FALHOU: {exc}"
    except (TypeError, ValueError, ZeroDivisionError) as exc:
        log.warning("desenho falhou: %s", exc)
        return f"FALHOU: erro de conversão no desenho ({exc})"


def _num(v, padrao: float) -> float:
    try:
        return float(v) if v not in (None, "") else padrao
    except (TypeError, ValueError):
        return padrao


def _forma(p, f, M, aw, ah) -> bool:
    """Desenha UMA forma; True se desenhou. Erros de tipo/conversão sobem para quem chamou pular só ela."""
    if True:
        if True:
            tipo = str(f.get("forma") or "").lower()
            rgb = _hex(f.get("cor") or "#000000")
            if tipo in ("retangulo", "retângulo"):
                x, y, w, h = (float(f.get(k) or 0) for k in ("x", "y", "w", "h"))
                poly = [M(x, y), M(x + w, y), M(x + w, y + h), M(x, y + h)]
                p.poligono_cheio(poly, rgb)
            elif tipo == "elipse":
                cx, cy = M(f.get("cx") or 500, f.get("cy") or 500)
                rx = float(f.get("rx") or 100) * aw / 1000.0
                ry = float(f.get("ry") or f.get("rx") or 100) * ah / 1000.0
                n = int(max(24, min(120, (rx + ry) / 3)))
                p.poligono_cheio(_elipse(cx, cy, rx, ry, n), rgb)
            elif tipo in ("poligono", "polígono"):
                pts = [M(x, y) for x, y in _pontos(f.get("pontos"))]
                p.poligono_cheio(pts, rgb)
            elif tipo in ("gradiente", "degrade", "degradê"):
                # 2026-12-23: degradê SUAVE automático num retângulo entre cor (topo/esq) e cor2 (base/dir).
                # A Kira só diz as duas cores; aqui viram ~26 faixas finas (céu, mar, fundo bonito, sem listão).
                x, y, w, h = (float(f.get(k) or 0) for k in ("x", "y", "w", "h"))
                c1, c2 = rgb, _hex(f.get("cor2") or f.get("cor") or "#ffffff")
                horizontal = str(f.get("sentido") or "vertical").lower().startswith("h")
                faixas = int(max(8, min(40, f.get("faixas") or 26)))
                for i in range(faixas):
                    t0, t1 = i / faixas, (i + 1) / faixas
                    mid = (t0 + t1) / 2
                    cor = tuple(round(c1[k] + (c2[k] - c1[k]) * mid) for k in range(3))
                    if horizontal:
                        poly = [M(x + w * t0, y), M(x + w * t1 + 0.6, y), M(x + w * t1 + 0.6, y + h), M(x + w * t0, y + h)]
                    else:
                        poly = [M(x, y + h * t0), M(x + w, y + h * t0), M(x + w, y + h * t1 + 0.6), M(x, y + h * t1 + 0.6)]
                    p.poligono_cheio(poly, cor)
            elif tipo == "linha":
                pts = [M(x, y) for x, y in _pontos(f.get("pontos"))]
                esp = max(1.0, float(f.get("espessura") or 3))
                if esp <= 2:
                    p.cor(rgb)
                    p.ferramenta("Lápis")
                    agir.tracar([(int(a), int(c)) for a, c in pts], rapido=True)
                else:
                    for poly in _faixa(pts, esp):
                        p.poligono_cheio(poly, rgb)
            else:
                return False
            return True
