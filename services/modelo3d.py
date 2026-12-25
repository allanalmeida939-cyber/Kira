"""Objetos 3D que a Kira constrói (2026-12-24, pedido do usuário: "o orbe encolhe e mostra o objeto 3D que ela criou").

    pedido -> planta (Gemini escreve em Sculta-Pipe) -> sculta.exe monta (milissegundos, sem placa de vídeo)
           -> aparece na tela peça por peça -> ela olha a foto do resultado e corrige -> pronto

- O sculta.exe roda separado (GPL-3.0), sem acesso a arquivos (--no-fs), com tempo máximo, só na pasta do objeto.
- Quem desenha na tela é a cena do orbe (interface/cena/kira-3d.js), no PC e no celular: ela consulta /api/3d/estado.
- Cada objeto fica em Documentos/Kira/Modelos 3D/<nome>: planta.sculta (editável), modelo.glb e foto.png.
"""

from __future__ import annotations

import asyncio
import json
import logging
import os
import re
import shutil
import subprocess
import threading
import time
import unicodedata
from concurrent.futures import ThreadPoolExecutor
from contextlib import contextmanager
from pathlib import Path
from typing import Any, Callable

from fastapi import Body, HTTPException, Request
from fastapi.responses import FileResponse

from services import caderno

logger = logging.getLogger("kira.app.modelo3d")

SCULTA = Path(os.getenv("KIRA_SCULTA") or Path(__file__).resolve().parents[1] / "bin" / "sculta" / "sculta.exe")
PASTA = Path(os.path.expanduser("~")) / "Documents" / "Kira" / "Modelos 3D"
MAX_FACES = 120_000  # GTX 550 Ti: folgado e fluido
TENTATIVAS = 8       # contando os consertos de gramática
# cada modelo tem a sua cota grátis por dia: o forte só desenha a planta; olhar, escolher e marcar partes vai no comum
FORTES = ["gemini-4-helium", "gemini-helium", "gemini-3-flash-preview", "gemini-3.8-flash", "gemini-2.5-flash", "gemini-3.1-flash-lite"]
COMUNS = ["gemini-2.5-flash", "gemini-3.5-flash", "gemini-3.1-flash-lite"]
OLHADAS = 2          # quantas vezes ela conserta depois de olhar a foto do que fez
PECAS = Path(__file__).with_name("modelo3d_pecas.sculta")  # peças prontas e testadas, entram antes da planta dela

_S = {"type": "STRING"}
PLANTA = {"type": "OBJECT", "properties": {"nome": _S, "plano": {"type": "ARRAY", "items": _S}, "planta": _S, "comentario": _S},
          "required": ["nome", "plano", "planta"], "propertyOrdering": ["nome", "plano", "planta", "comentario"]}
OLHAR = {"type": "OBJECT", "properties": {"parece": {"type": "BOOLEAN"}, "defeitos": _S, "comentario": _S}, "required": ["parece", "defeitos"]}

REGRAS = """Regras da casa:
- Metros, Z para cima, o chão em z=0. A FRENTE do objeto fica virada para -Y. Tudo apoiado: nada flutuando nem atravessando.
- Uma variável por parte com nome em português sem acento (parede, telhado, porta, janela_vidro...), na ordem em que se constrói (chão, paredes, aberturas, telhado, detalhes): elas aparecem na tela nessa ordem. Peças auxiliares começam com _.
- TODA parte visível leva mat("nome", color=(r,g,b), roughness=..) com cor de 0 a 1, variada e bonita. Vidro: alpha=0.35. Luz: emissive.
- Porta e janela: corte o vão na parede (cut com uma caixa que atravessa a parede toda) E ponha a peça (folha, moldura, vidro) dentro do vão.
- Telhado encosta nas paredes: a parte baixa dele fica na altura do topo da parede, e o vão triangular que sobra embaixo leva parede também (p_perfil ou extrude2d); nada de telhado no ar.
- Muitas cópias iguais (janelas de prédio, árvores, cadeiras): inst(peca, at=[...]).
- Proporções de verdade (porta 0.9x2.1, pé-direito 2.7, assento a 0.45, degrau 0.17). Detalhe onde o olho procura; no máximo umas 60 mil faces.
- Capriche na forma: silhueta certa vista de lado, cantos quebrados (bevel nas quinas grandes ANTES de cortar), curvas com bastante ponto.
- RIQUEZA DE DETALHE: 35 a 70 partes num objeto rico, com os pequenos que fazem parecer de verdade. Casa: rodapé, soleira, pingadeira, caixilho e divisões da janela, dobradiças, maçaneta, calha, beiral com caibros, fiada de telhas, luminária, número, caixa de luz, vasos. Carro: frisos, grade, faróis com aro e lente, lanternas, retrovisores, limpador, maçanetas, aro com raios e porcas, placa, bancos e volante. Móvel e aparelho: puxadores, parafusos, pés, botões, frestas, costuras. Repetição com inst.
- O nome no mat diz o MATERIAL de verdade, porque a tela põe a textura por ele: tijolo_, madeira_, telha_, reboco_, concreto_, pedra_, azulejo_, metal_, vidro_, borracha_, tecido_, couro_, plastico_, grama_ (ex. mat("madeira_porta", ...)). Tijolo aparente não precisa ser modelado um a um.
- Uma parte por peça de verdade, para poder separar na tela.
- Degraus/escada em espiral: inst(degrau, at=[...], rot=[(0,0,ang),...]) com cos/sin em volta do eixo, coluna central e corrimão.
- Arma, só como enfeite de vitrine: aparência externa por peças (ferrolho, cano, armação, empunhadura, gatilho, carregador, mira), maciças; nada de mecanismo interno, câmara ou medida de fabricação.
- Só as operações do manual. Nada de load, arquivo ou texto fora da linguagem. Evite bevel em peça que já levou cut."""


AJUDA = """PEÇAS PRONTAS (já definidas, é só usar; não redefina). Largura em x, profundidade em y, altura em z; a face da frente olha para -Y:
p_escada_espiral(n,h,r,giro) escada caracol com coluna, sobe do chão até h em volta do eixo z; p_corrimao_espiral(mesmos números) o corrimão dela
p_escada_reta(n,h,larg,piso) sobe na direção +y, base em z=0
p_portao(larg,alt) duas folhas de ferro, base em z=0; p_guarda_corpo(larg,alt) base em z=0
p_grade(larg,alt,passo) e p_moldura(larg,alt,esp,prof) centradas em z: use na mesma posição da janela
p_telhado_uma_agua(larg,fundo,sobe,esp) começa em y=0 (parte baixa na frente) e sobe até y=fundo; para cair para trás: | rot(0,0,180) | move(0,fundo,0)
p_telhado_duas_aguas(larg,fundo,sobe) centrado em x e y, cumeeira ao longo de y; para cumeeira em x: | rot(0,0,90)
p_telhas(larg,fundo,passo) fileiras de telha deitadas, centradas; incline com | rot(graus,0,0)
p_arvore_copa(r) centrada; p_roda(r,larg) pneu e p_aro(r,larg) aro, eixo em y
p_perfil([(x,z),...], larg) SILHUETA vista de lado (x para a frente, z para cima) com espessura larg em y: a melhor forma de fazer carro, arma, móvel, bicho e ferramenta com a forma certa. Faça cada peça com o seu perfil de muitos pontos (10 a 25).
OBJETO DE SILHUETA (arma, carro, ferramenta, violão...): imagine UM desenho de lado, num papel com x e z, e tire TODAS as peças dele, com as coordenadas x,z já no lugar final. Assim elas se encaixam sozinhas: não gire nem mova peça por peça. Só a largura muda (larg) e detalhes laterais ganham | move(0, y, 0). Objeto em pé, de lado para a frente, NUNCA deitado. Ex. (martelo):
cabo = p_perfil([(0,0),(0.03,0),(0.028,0.26),(0.002,0.26)], larg=0.025) | mat("madeira", color=(0.6,0.4,0.2))
cabeca = p_perfil([(-0.05,0.25),(0.05,0.25),(0.06,0.258),(0.06,0.29),(0.05,0.298),(-0.03,0.298),(-0.075,0.27)], larg=0.032) | mat("aco", color=(0.5,0.5,0.55), metallic=0.8, roughness=0.3)
Curvas (guarda-mato, arco, alça): tube([(x,0,z),...], r=) no mesmo desenho. Cano, mira, eixo: cyl(r,h,axis=x, at=(x,0,z)). Preto puro some na tela: use cinza-escuro a partir de (0.13,0.13,0.15) e varie o tom entre as peças.

GRAMÁTICA QUE FUNCIONA (os erros mais comuns):
parede = box(6, 0.15, 2.8, at=(0,0,1.4)) | cut(box(0.9,1,2.1), at=[(-1.5,0,1.05)]) | cut(box(1.2,1,1), at=[(1.5,0,1.6)]) | mat("tinta", color=(0.95,0.94,0.9), roughness=0.9)
folha_porta = box(0.88, 0.05, 2.08, at=(-1.5,0,1.05)) | mat("madeira", color=(0.42,0.22,0.1))
grade_janela = p_grade(1.2,1) | move(1.5,-0.1,1.6) | mat("ferro", color=(0.08,0.08,0.08), metallic=0.6)
postes = union([cyl(0.05,2.5,at=(x,0,1.25)) for x in [-2,0,2]]) | mat("ferro", color=(0.1,0.1,0.1))
_banco = union([box(1.5,0.4,0.06,at=(0,0,0.45)), box(0.1,0.4,0.45,at=(-0.6,0,0.22)), box(0.1,0.4,0.45,at=(0.6,0,0.22))]) | mat("madeira", color=(0.5,0.3,0.15))
bancos = inst(_banco, at=[(2,3,0),(-2,3,0)], rot=[(0,0,0),(0,0,90)])
- mat() SEMPRE depois de | e no FIM da linha, com o nome entre aspas primeiro. Não use group(), materiais em variável, for solto, linhas quebradas nem listas de mesh com |: junte com union([...]) antes.
- at= é o CENTRO da peça. Faça as contas de altura: centro = base + altura/2."""


def _limpo(txt: object, n: int) -> str:
    return " ".join(str(txt or "").split())[:n]


PERFIL = {"type": "OBJECT", "properties": {
    "serve": {"type": "BOOLEAN"}, "nome": {"type": "STRING"}, "comentario": {"type": "STRING"},
    "comprimento_m": {"type": "NUMBER"}, "largura_m": {"type": "NUMBER"},
    "partes": {"type": "ARRAY", "items": {"type": "OBJECT", "properties": {
        "nome": {"type": "STRING"}, "etapa": {"type": "STRING"}, "largura": {"type": "NUMBER"}, "metal": {"type": "BOOLEAN"}, "redonda": {"type": "BOOLEAN"},
        "contorno": {"type": "ARRAY", "items": {"type": "OBJECT", "properties": {"x": {"type": "INTEGER"}, "y": {"type": "INTEGER"}}, "required": ["x", "y"]}}},
        "required": ["nome", "etapa", "largura", "metal", "redonda", "contorno"]}}},
    "required": ["serve", "nome", "comentario", "comprimento_m", "largura_m", "partes"]}


def silhueta(foto: Path):
    """(imagem BGR, máscara do objeto) quando o fundo é liso; None se não dá para separar."""
    try:
        import cv2
        import numpy as np
        im = cv2.imdecode(np.frombuffer(Path(foto).read_bytes(), np.uint8), cv2.IMREAD_COLOR)
        k = 1000 / max(im.shape[:2])
        im = cv2.resize(im, None, fx=k, fy=k, interpolation=cv2.INTER_AREA if k < 1 else cv2.INTER_CUBIC)
        c = im.astype(np.int16)
        borda = np.concatenate([c[:6].reshape(-1, 3), c[-6:].reshape(-1, 3), c[:, :6].reshape(-1, 3), c[:, -6:].reshape(-1, 3)])
        fundo = np.median(borda, axis=0)
        if np.abs(borda - fundo).max(axis=1).mean() > 14:
            return None
        m = (np.abs(c - fundo).max(axis=2) > 34).astype(np.uint8)
        m = cv2.morphologyEx(m, cv2.MORPH_CLOSE, np.ones((3, 3), np.uint8))
        _n, rot, st, _c = cv2.connectedComponentsWithStats(m)
        if _n < 2:
            return None
        i = 1 + int(np.argmax(st[1:, cv2.CC_STAT_AREA]))
        if not .05 < st[i, cv2.CC_STAT_AREA] / m.size < .9:
            return None
        return im, (rot == i).astype(np.uint8)
    except Exception:  # noqa: BLE001
        return None


def recortar(im, m, d: dict[str, Any], chanfro: bool = True) -> str:
    """Planta Sculta a partir do que ela marcou na foto: cada pixel da silhueta vai para UMA parte, com a cor de verdade."""
    import cv2
    import numpy as np
    alt, larg = m.shape
    ys, xs = np.nonzero(m)
    x0, x1, y1 = int(xs.min()), int(xs.max()), int(ys.max())
    comp = min(20.0, max(.02, float(d.get("comprimento_m") or .5)))
    esc = comp / max(1, x1 - x0)
    grossa = min(comp, max(comp * .01, float(d.get("largura_m") or comp * .1)))
    regioes = []
    for q in d["partes"][:26]:
        pt = np.array([[int(v["x"]) * larg / 1000, int(v["y"]) * alt / 1000] for v in q.get("contorno") or []], np.int32)
        if len(pt) < 3:
            continue
        r = np.zeros_like(m)
        cv2.fillPoly(r, [pt], 1)
        if int((r & m).sum()) >= 60:
            regioes.append((int((r & m).sum()), q, r & m))
    if not regioes:
        return ""
    dono = np.zeros(m.shape, np.int32)
    for k in sorted(range(len(regioes)), key=lambda k: -regioes[k][0]):  # o detalhe pequeno fica por cima do grande
        dono[regioes[k][2] > 0] = k + 1
    # o que ninguém marcou vai para a parte mais perto: nada some e nada flutua
    _d, rot = cv2.distanceTransformWithLabels((dono == 0).astype(np.uint8), cv2.DIST_L2, 5, labelType=cv2.DIST_LABEL_PIXEL)
    tabela = np.zeros(int(rot.max()) + 1, np.int32)
    tabela[rot[dono > 0]] = dono[dono > 0]
    dono = np.where(m > 0, tabela[rot], 0)

    def solido(mask, w: float, tol: float) -> list[str]:
        cs, hier = cv2.findContours(mask, cv2.RETR_CCOMP, cv2.CHAIN_APPROX_SIMPLE)
        lados = lambda c: "[" + ", ".join(f"({(a - x0) * esc:.4f}, {(y1 - b) * esc:.4f})" for a, b in c.reshape(-1, 2)) + "]"
        out = []
        for i, c in enumerate(cs):
            if hier[0][i][3] != -1 or cv2.contourArea(c) < 25:
                continue
            p = cv2.approxPolyDP(c, tol, True)
            if len(p) < 3:
                continue
            t = f"(extrude2d({lados(p)}, {-w / 2:.4f}, {w / 2:.4f}) | rot(90, 0, 0)"
            for j, f in enumerate(cs):
                if hier[0][j][3] == i and cv2.contourArea(f) > 40:
                    pf = cv2.approxPolyDP(f, tol, True)
                    if len(pf) >= 3:
                        t += f" | cut(extrude2d({lados(pf)}, {-w:.4f}, {w:.4f}) | rot(90, 0, 0))"
            out.append(t + ")")
        return out

    linhas, usados = [], set()
    for k, (_a, q, _r) in enumerate(regioes):
        mk = (dono == k + 1).astype(np.uint8)
        area = int(mk.sum())
        if area < 40:
            continue
        cor = np.percentile(im[mk > 0], 60, axis=0)[::-1] / 255  # um pouco acima da mediana: a sombra da foto escurece
        w = grossa * min(1.0, max(.06, float(q.get("largura") or .5)))
        yy, xx = np.nonzero(mk)
        a, h = int(xx.max() - xx.min()) + 1, int(yy.max() - yy.min()) + 1
        if q.get("redonda") and area > .72 * a * h and max(a, h) > 1.3 * min(a, h):  # cano, cabo, haste
            eixo, raio, compr = ("x", h / 2, a) if a > h else ("z", a / 2, h)
            corpo = f"cyl({raio * esc:.4f}, {compr * esc:.4f}, axis={eixo}, at=({((xx.min() + xx.max()) / 2 - x0) * esc:.4f}, 0, {(y1 - (yy.min() + yy.max()) / 2) * esc:.4f}))"
        else:
            gordo = cv2.dilate(mk, np.ones((3, 3), np.uint8)) & m  # 1 pixel por baixo da vizinha: sem fresta
            fino = cv2.erode(mk, cv2.getStructuringElement(cv2.MORPH_ELLIPSE, (2 * max(1, round(min(a, h) * .06)) + 1,) * 2))
            pecas = solido(gordo, w * (.78 if chanfro else 1), 1.3) + (solido(fino, w, 1.3) if chanfro and int(fino.sum()) > 60 else [])  # borda chanfrada
            if not pecas:
                continue
            corpo = pecas[0] if len(pecas) == 1 else "union([" + ", ".join(pecas) + "])"
        nome = re.sub(r"\W+", "_", _limpo(q.get("nome"), 30).lower()).strip("_") or "parte"
        nome = unicodedata.normalize("NFKD", nome).encode("ascii", "ignore").decode() or "parte"
        nome = f"v_{nome}"
        while nome in usados:
            nome += "b"
        usados.add(nome)
        linhas.append(f'{nome} = {corpo} | mat("{nome}", color=({cor[0]:.2f}, {cor[1]:.2f}, {cor[2]:.2f}), metallic={.6 if q.get("metal") else 0:.1f}, roughness={.38 if q.get("metal") else .7:.2f})')
    # base de vitrine: uma placa e duas hastes que sobem até encostar na peça
    baixo = .1 * comp
    hastes = []
    for f in (.3, .7):
        col = np.nonzero(m[:, x0 + int((x1 - x0) * f)])[0]
        topo = (y1 - int(col.max())) * esc + comp * .004 if len(col) else 0
        hastes.append(f"box({comp * .012:.4f}, {grossa * .5:.4f}, {topo + baixo:.4f}, at=({comp * f:.4f}, 0, {(topo - baixo) / 2:.4f}))")
    linhas.append(f'v_base = union([box({comp * .62:.4f}, {max(grossa * 2.4, comp * .14):.4f}, {comp * .016:.4f}, at=({comp / 2:.4f}, 0, {-baixo:.4f})), {", ".join(hastes)}]) | mat("v_base", color=(0.30, 0.31, 0.40), metallic=0.1, roughness=0.3)')
    return "\n".join(linhas) + "\n"


def texturizar(im, m, d: dict[str, Any], destino: Path, planta: str) -> None:
    """A própria foto, recortada na medida do objeto, para vestir as peças. O fundo é preenchido com a cor mais perto."""
    import cv2
    import numpy as np
    ys, xs = np.nonzero(m)
    x0, x1, y0, y1 = int(xs.min()), int(xs.max()), int(ys.min()), int(ys.max())
    dentro = cv2.erode(m, np.ones((9, 9), np.uint8))  # a beirada da foto já vem misturada com o fundo branco
    if not dentro.any():
        return
    _d, rot = cv2.distanceTransformWithLabels((dentro == 0).astype(np.uint8), cv2.DIST_L2, 5, labelType=cv2.DIST_LABEL_PIXEL)
    cores = np.zeros((int(rot.max()) + 1, 3), np.uint8)
    cores[rot[dentro > 0]] = im[dentro > 0]
    cheia = cores[rot][y0:y1 + 1, x0:x1 + 1]
    (destino / "textura.jpg").write_bytes(cv2.imencode(".jpg", cheia, [cv2.IMWRITE_JPEG_QUALITY, 90])[1].tobytes())
    comp = min(20.0, max(.02, float(d.get("comprimento_m") or .5)))
    linhas = {ln.split(" = ", 1)[0]: ln for ln in planta.splitlines() if ln.startswith("v_") and not ln.startswith("v_base")}
    (destino / "textura.json").write_text(json.dumps({"comp": comp, "alt": comp * (y1 - y0) / max(1, x1 - x0), "linhas": linhas}), encoding="utf-8")


def soltas(saida: str) -> list[str]:
    """Partes que não encostam no resto, pelas caixas que o Sculta informa (o maior grupo é o objeto)."""
    cx = [(n, [float(v) for v in a.split(",")], [float(v) for v in b.split(",")])
          for n, a, b in re.findall(r"^- (\S+?):.*?bbox=\[([^\]]+)\]\.\.\[([^\]]+)\]", saida, re.M)]
    if len(cx) < 2:
        return []
    folga = .006 * max(max(c[2][i] for c in cx) - min(c[1][i] for c in cx) for i in range(3))
    grupo = list(range(len(cx)))
    for i in range(len(cx)):
        for j in range(i):
            if all(cx[i][1][e] <= cx[j][2][e] + folga and cx[j][1][e] <= cx[i][2][e] + folga for e in range(3)):
                a, b = grupo[i], grupo[j]
                grupo = [b if g == a else g for g in grupo]
    maior = max(set(grupo), key=grupo.count)
    return [c[0] for c, g in zip(cx, grupo) if g != maior]


def _palavras(txt: str) -> set[str]:
    return set(re.findall(r"[^\W_]{4,}", str(txt).lower()))


class Modelos3D:
    def __init__(self, *, pasta: Path = PASTA, sculta: Path = SCULTA, pensar: Callable[..., dict] | None = None,
                 dizer: Callable[[str], Any] | None = None) -> None:
        self.pasta, self.sculta, self.dizer = pasta, sculta, dizer
        self._pensar = pensar
        self.lock = threading.Lock()
        self.trabalho: threading.Thread | None = None
        self.parar = False
        self._manual = ""
        self._soltas: list[str] = []
        self._pronto: tuple[float, set[str]] = (0.0, set())  # quando terminou o último e as palavras dele
        # o que a tela mostra: seq muda a cada novidade; modelo = qual objeto; versao = quando o arquivo mudou
        self.tela: dict[str, Any] = {"seq": 0, "visivel": False, "criando": False, "etapa": "", "passo": 0, "passos": 0,
                                     "modelo": "", "nome": "", "versao": 0, "zoom": 1.0, "girar": True, "separado": False}

    # ---------- apoio ----------
    def _muda(self, **kw: Any) -> None:
        with self.lock:
            self.tela.update(kw)
            self.tela["seq"] += 1

    def pensar(self, *a, **kw) -> dict:
        if self._pensar is not None:
            return self._pensar(*a, **kw)
        from services.vida import _gemini
        return _gemini(*a, modelos=FORTES if PLANTA in a else COMUNS, **kw)

    def _roda(self, *args: str, entrada: str | None = None, cwd: Path | None = None, tempo: int = 25) -> tuple[int, str]:
        r = subprocess.run([str(self.sculta), *args], input=entrada, capture_output=True, text=True, encoding="utf-8", errors="replace",
                           cwd=str(cwd) if cwd else None, timeout=tempo, creationflags=getattr(subprocess, "CREATE_NO_WINDOW", 0))
        return r.returncode, ((r.stdout or "") + "\n" + (r.stderr or "")).strip()

    def manual(self) -> str:
        if not self._manual:
            self._manual = self._roda("spec")[1][:7000] + "\n\n" + self._roda("spec", "--topic", "scene")[1][:1500]
        return self._manual

    def montar(self, planta: str, destino: Path) -> tuple[bool, str]:
        """Escreve modelo.glb e foto.png em destino. (deu certo, o que o programa disse)."""
        destino.mkdir(parents=True, exist_ok=True)
        glb, foto = destino / "novo.glb", destino / "nova.png"
        for p in (glb, foto, destino / "textura.jpg", destino / "textura.json"):
            p.unlink(missing_ok=True)
        pecas = PECAS.read_text(encoding="utf-8")
        planta = "\n".join(ln for ln in planta.splitlines() if not ln.startswith("def p_"))  # peça pronta não se redefine
        try:
            cod, saida = self._roda("eval", "--strict", "--no-fs", "--scene", "--out", glb.name, "--render", foto.name, "--size", "640", "-",
                                    entrada=pecas + planta, cwd=destino)
        except subprocess.TimeoutExpired:
            return False, "demorou demais: simplifique (menos cortes e menos faces)"
        if cod != 0 or not glb.exists():
            n = pecas.count("\n")  # o número da linha é o da planta dela, não o do arquivo com as peças
            return False, re.sub(r"\bline (\d+)", lambda m: f"line {int(m.group(1)) - n} ({(planta.splitlines() + [''])[min(max(0, int(m.group(1)) - n - 1), len(planta.splitlines()))][:160]})", saida)[:1800]
        faces = sum(int(x) for x in re.findall(r"\bF=(\d+)", saida))
        if faces > MAX_FACES:
            return False, f"pesado demais: {faces} faces; use no máximo 60 mil (menos segmentos, inst para cópias)"
        (destino / "planta.sculta").write_text(planta, encoding="utf-8")
        self._soltas = soltas(saida)
        glb.replace(destino / "modelo.glb")
        if foto.exists():
            foto.replace(destino / "foto.png")
        return True, saida[:1800]

    def textura(self) -> dict[str, Any] | None:
        """Medidas da foto que veste o objeto da tela. Peça que foi alterada depois perde a foto e fica com a cor nova."""
        pasta = self.pasta / self.tela["modelo"]
        try:
            if not self.tela["modelo"]:
                return None
            d = json.loads((pasta / "textura.json").read_text(encoding="utf-8"))
            linhas = set((pasta / "planta.sculta").read_text(encoding="utf-8").splitlines())
            return {"comp": d["comp"], "alt": d["alt"], "partes": [n for n, ln in d["linhas"].items() if ln in linhas]}
        except (OSError, ValueError, KeyError):
            return None

    def lista(self) -> list[dict[str, Any]]:
        if not self.pasta.is_dir():
            return []
        out = [{"id": p.name, "t": (p / "modelo.glb").stat().st_mtime} for p in self.pasta.iterdir() if (p / "modelo.glb").exists()]
        return sorted(out, key=lambda x: -x["t"])

    def achar(self, nome: str = "") -> str:
        """Pelo nome falado; vazio = o que está na tela, ou o último feito."""
        todos = self.lista()
        alvo = _limpo(nome, 80).lower()
        if alvo:
            for m in todos:
                if alvo in m["id"].lower() or m["id"].lower() in alvo:
                    return m["id"]
            palavras = {w for w in re.findall(r"\w{4,}", alvo)}
            return next((m["id"] for m in todos if palavras & set(re.findall(r"\w{4,}", m["id"].lower()))), "")
        if self.tela["modelo"] and (self.pasta / self.tela["modelo"] / "modelo.glb").exists():
            return self.tela["modelo"]
        return todos[0]["id"] if todos else ""

    # ---------- criar e alterar ----------
    def comecar(self, pedido: str, base: str = "", propria: bool = False, foto: Path | None = None, buscar: str = "") -> dict[str, Any]:
        if not self.sculta.exists():
            return {"ok": False, "erro": "o programa 3D (Sculta) não está instalado"}
        if self.trabalho is not None and self.trabalho.is_alive():
            return {"ok": False, "erro": "ja_criando", "nome": self.tela["nome"]}
        if not _limpo(pedido, 10):
            return {"ok": False, "erro": "faltou dizer o que criar"}
        # o aviso de "terminei" já fez a voz pedir o mesmo objeto de novo, em laço: repetido logo depois de pronto não vale
        if not propria and not base and time.time() - self._pronto[0] < 45 and self._pronto[1] & _palavras(f"{pedido[:200]} {buscar}"):
            return {"ok": False, "erro": "acabou_de_fazer", "nome": self.tela["nome"]}
        self.parar = False
        if not propria:
            self._muda(criando=True, visivel=bool(base), etapa="imaginando", passo=0, passos=0, nome=base or _limpo(pedido, 40),
                       modelo=base or "", plano=[], separado=False, zoom=1.0, girar=True)
        self.trabalho = threading.Thread(target=self._seguro, args=(pedido, base, propria, foto, buscar), name="kira-3d", daemon=True)
        self.trabalho.start()
        return {"ok": True}

    def _seguro(self, pedido: str, base: str, propria: bool, foto: Path | None = None, buscar: str = "") -> None:
        try:
            foto = foto or self.referencia(buscar)
            r = self.criar(pedido, base, propria, foto)
        except Exception as exc:  # noqa: BLE001
            logger.warning("3D_FALHOU reason=%s", type(exc).__name__)
            r = {"ok": False, "erro": "sem cota do Gemini agora" if type(exc).__name__ == "SemCota" else "deu um erro na construção"}
        if propria:
            return
        if not r.get("ok"):
            self._muda(criando=False, etapa="", visivel=bool(base))
        else:
            self._pronto = (time.time(), _palavras(r["nome"]))
        if self.dizer is not None and r.get("erro") != "parado":
            self.dizer(f"O objeto 3D '{r['nome']}' JÁ ESTÁ PRONTO e na tela, no lugar do seu orbe. Não chame nenhuma ferramenta agora: só conte que terminou, comente do seu jeito "
                       "e pergunte se ele quer mudar alguma coisa." if r.get("ok") else f"Não consegui construir o 3D: {r.get('erro')}. Seja sincera.")

    def criar(self, pedido: str, base: str = "", propria: bool = False, foto: Path | None = None) -> dict[str, Any]:
        """BLOQUEANTE. Devolve {ok, nome, comentario, foto}."""
        mostra = (lambda **kw: None) if propria else self._muda
        antiga = ""
        if base:
            antiga = (self.pasta / base / "planta.sculta").read_text(encoding="utf-8")
        if foto and not base:
            feito = self._de_lado(pedido, foto, mostra)
            if feito:
                return feito
        prompt = ("Você é a Kira e vai construir um objeto 3D em Sculta-Pipe. MANUAL DA LINGUAGEM:\n" + self.manual() + "\n\n" + REGRAS + "\n\n" + AJUDA + "\n\n"
                  + (f"PLANTA ATUAL ('{base}'):\n{antiga}\n\nMUDANÇA PEDIDA: {pedido[:1500]}\nMantenha todo o resto igual e devolva a planta INTEIRA já mudada.\n"
                     if base else f"PEDIDO: {pedido[:2000]}\nSiga as medidas que ele deu; o que ele não disse, decida com bom gosto.\n")
                  + ("A foto anexada é a REFERÊNCIA: recrie o que está nela, com as mesmas proporções, posições e cores (só o objeto pedido, sem o fundo). O que não aparece, deduza.\n" if foto else "")
                  + "Responda: nome = nome curto do objeto; plano = 3 a 7 etapas curtas da construção, em português, na MESMA ordem das partes do código, com verbo na primeira pessoa ('Ergo as paredes'); "
                    "planta = o código; comentario = uma frase sua sobre a ideia.")
        lembra, usadas = caderno.bloco("3d", f"{pedido} {base}", 6)
        if lembra:
            prompt += "\n\n" + lembra
        with self._contando(mostra, "desenhando a planta"):
            r = self.pensar(prompt, PLANTA, foto, 0.5, tokens=32000)
        planta, melhor, consertos_olhar = _sem_cerca(r.get("planta")), None, 0
        recusas, visto, piorou = [], "", False
        nome = base or self._nome(r.get("nome") or pedido)
        plano = [_limpo(p, 60) for p in (r.get("plano") or []) if str(p).strip()][:7] or ["construo as peças"]
        temporaria = self.pasta / ".obra"
        ideia = _limpo(r.get("comentario"), 200)
        for k in range(TENTATIVAS):
            if self.parar:
                return {"ok": False, "erro": "parado"}
            if not planta:
                return {"ok": False, "erro": "não consegui desenhar a planta agora"} if melhor is None else melhor
            mostra(etapa=plano[0] if k == 0 else "acertando os detalhes", passo=1, passos=len(plano) + 1, nome=nome)
            ok, saida = self.montar(planta, temporaria)
            logger.info("3D_MONTAR nome=%s tentativa=%d ok=%s", nome, k + 1, ok)
            if not ok:
                recusas.append(_limpo(saida, 200))
                r = self.pensar(prompt + f"\n\nSUA PLANTA:\n{planta}\n\nO PROGRAMA RECUSOU:\n{saida}\nConserte e devolva tudo de novo.",
                                PLANTA, foto, 0.3, tokens=20000)
                planta = _sem_cerca(r.get("planta"))
                continue
            if melhor is not None and not self._melhorou(self.pasta / nome / "foto.png", temporaria / "foto.png", foto, pedido):
                logger.info("3D_CONSERTO_PIOROU nome=%s", nome)  # fica como estava
                piorou = True
                break
            self._guardar(temporaria, nome)
            melhor = {"ok": True, "nome": nome, "comentario": ideia, "foto": str(self.pasta / nome / "foto.png")}
            mostra(modelo=nome, visivel=True, versao=int(time.time() * 1000), etapa="olhando como ficou", passo=len(plano), plano=plano)
            if consertos_olhar >= OLHADAS or k == TENTATIVAS - 1:
                break
            olha = self._lado_a_lado(foto, self.pasta / nome / "foto.png") if foto else self.pasta / nome / "foto.png"
            v = self.pensar(("À ESQUERDA está a foto de verdade e à DIREITA o que você construiu: compare parte por parte (posição, proporção, cor, o que falta). " if foto else "") + f"Você é a Kira e acabou de construir em 3D: {pedido[:800]}. A imagem anexada mostra a MESMA peça em 4 vistas separadas (F frente, R lado direito, T de cima, ISO de quina); as vistas não são peças diferentes. Ela parece isso de verdade? "
                            "Procure defeito que uma pessoa notaria na hora: parte flutuando, telhado torto, vão sem porta, peça faltando, cor errada. "
                            "parece=false só se houver defeito claro; 'defeitos' = o que consertar, bem específico.", OLHAR, olha, 0.2)
            if self._soltas:  # medido, não é opinião
                v = {"parece": False, "defeitos": f"Estas partes estão soltas no ar, encoste-as no objeto: {', '.join(self._soltas[:8])}. {v.get('defeitos') or ''}"}
            if v.get("parece", True) or not _limpo(v.get("defeitos"), 400):
                break
            consertos_olhar += 1
            visto = _limpo(v.get("defeitos"), 260)
            with self._contando(mostra, "consertando o que vi"):
                r2 = self.pensar(prompt + f"\n\nSUA PLANTA:\n{planta}\n\nVOCÊ OLHOU A FOTO E VIU: {_limpo(v.get('defeitos'), 700)}\nConserte e devolva tudo de novo.",
                                 PLANTA, foto, 0.3, tokens=20000)
            planta = _sem_cerca(r2.get("planta"))
        # o caderno: o que o programa recusou, o que ela viu torto e se o conserto valeu
        if recusas:
            caderno.anotar("3d", nome, f"o Sculta recusou a planta: {recusas[0]}", "conferir isso na planta antes de entregar" if melhor else "")
        if visto:
            caderno.anotar("3d", nome, visto, "" if piorou else "já desenhar certo na primeira planta, conferindo cada item destes")
        caderno.resultado(usadas, melhor is not None and not recusas and not visto)
        if melhor is None:
            return {"ok": False, "erro": "a planta não fechou depois de várias tentativas"}
        mostra(criando=False, etapa="", passo=0, passos=0)
        return melhor

    @contextmanager
    def _contando(self, mostra: Callable[..., None], etapa: str):
        """Pensar leva de 10 a 60 s: a legenda conta o tempo, para dar para ver que ela está trabalhando."""
        fim, t0 = threading.Event(), time.time()
        mostra(etapa=etapa)

        def conta() -> None:
            while not fim.wait(4) and not self.parar:
                mostra(etapa=f"{etapa} · {int(time.time() - t0)} s")
        th = threading.Thread(target=conta, daemon=True)
        th.start()
        try:
            yield
        finally:
            fim.set()
            th.join(1)

    def _melhorou(self, antes: Path, depois: Path, foto: Path | None, pedido: str) -> bool:
        """Compara duas versões lado a lado. Na dúvida, vale a nova."""
        from PIL import Image
        ims = [Image.open(p).convert("RGB") for p in ([foto] if foto else []) + [antes, depois]]
        ims = [i.resize((int(i.width * 640 / i.height), 640)) for i in ims]
        w = Image.new("RGB", (sum(i.width + 12 for i in ims), 640), "red")
        x = 0
        for i in ims:
            w.paste(i, (x, 0))
            x += i.width + 12
        alvo = self.pasta / ".obra" / "escolha.png"
        w.save(alvo)
        v = self.pensar(("A imagem tem, da esquerda para a direita: a FOTO de verdade, a versão A e a versão B" if foto else "A imagem tem a versão A à esquerda e a versão B à direita")
                        + f" (separadas por faixa vermelha; cada versão aparece em 4 vistas). Pedido: {pedido[:600]}. Qual versão está mais fiel, completa e sem defeito? Olhe forma, posição das partes e peças soltas.",
                        {"type": "OBJECT", "properties": {"melhor": {"type": "STRING", "enum": ["A", "B"]}}, "required": ["melhor"]}, alvo, 0.1)
        return v.get("melhor") != "A"

    def _de_lado(self, pedido: str, foto: Path, mostra: Callable[..., None]) -> dict[str, Any] | None:
        """Objeto de perfil em foto de fundo liso: ela aponta as partes NA FOTO e o recorte é medido. None = não serve, vai pelo caminho comum."""
        sil = silhueta(foto)
        if sil is None:
            return None
        d = self.pensar(f"Você é a Kira e vai construir em 3D: {pedido[:1200]}\nA imagem é a foto de lado de um objeto. "
                        "serve=true só se o objeto for reconhecível pelo perfil e mais ou menos chato (arma de vitrine, espada, chave, ferramenta, machado, tesoura); false para casa, carro, instrumento musical, pessoa, animal, móvel, ou foto em perspectiva. "
                        "Marque de 14 a 26 PARTES em cima da foto: contorno = polígono em volta da parte, x e y de 0 a 1000 (x da esquerda para a direita, y de cima para baixo, na imagem inteira), justo nas divisas entre as partes. "
                        "As partes grandes juntas cobrem o objeto todo; depois marque os detalhes por cima delas (botões, ranhuras uma a uma, parafusos, cordas, miras, gatilho, emblemas). "
                        "largura = espessura da parte de 0 a 1 em relação à mais grossa (detalhe em relevo um pouco MAIS grosso que a parte onde está). redonda = é um cilindro comprido (cano, cabo). metal = é de metal. "
                        "comprimento_m e largura_m = tamanho real em metros (largura = espessura da parte mais grossa). etapa = frase curta na primeira pessoa ('Encaixo o cabo'). "
                        "Só aparência externa. nome = nome curto do objeto; comentario = uma frase sua sobre ele.", PERFIL, foto, 0.2, tokens=20000)
        if not d.get("serve") or len(d.get("partes") or []) < 2:
            return None
        planta = recortar(*sil, d)
        nome, obra = self._nome(d.get("nome") or pedido), self.pasta / ".obra"
        if not planta or self.parar:
            return None
        plano = list(dict.fromkeys(_limpo(q.get("etapa"), 60) for q in d["partes"] if q.get("etapa")))[:7]
        mostra(etapa="recortando as partes", passo=1, passos=len(plano) + 1, nome=nome)
        ok, saida = self.montar(planta, obra)
        if not ok:  # algum canto não fechou com a borda chanfrada: vai reto
            ok, saida = self.montar(recortar(*sil, d, chanfro=False), obra)
        if ok:
            texturizar(*sil, d, obra, (obra / "planta.sculta").read_text(encoding="utf-8"))
        logger.info("3D_DE_LADO nome=%s partes=%d ok=%s %s", nome, len(d["partes"]), ok, "" if ok else saida[:300])
        if not ok:
            return None
        self._guardar(obra, nome)
        mostra(modelo=nome, visivel=True, versao=int(time.time() * 1000), plano=plano, criando=False, etapa="", passo=0, passos=0)
        return {"ok": True, "nome": nome, "comentario": _limpo(d.get("comentario"), 200), "foto": str(self.pasta / nome / "foto.png")}

    def _lado_a_lado(self, a: Path, b: Path) -> Path:
        from PIL import Image
        ia, ib = Image.open(a).convert("RGB"), Image.open(b).convert("RGB")
        ia = ia.resize((int(ia.width * ib.height / ia.height), ib.height))
        w = Image.new("RGB", (ia.width + ib.width + 12, ib.height), "white")
        w.paste(ia, (0, 0))
        w.paste(ib, (ia.width + 12, 0))
        alvo = self.pasta / ".obra" / "compara.png"
        w.save(alvo)
        return alvo

    def _nome(self, txt: object) -> str:
        base = re.sub(r"[^\w \-]", "", _limpo(txt, 50), flags=re.UNICODE).strip(" -_") or f"Objeto {time.strftime('%d-%m %Hh%M')}"
        nome, k = base, 2
        while (self.pasta / nome).exists():
            nome, k = f"{base} {k}", k + 1
        return nome

    def _guardar(self, de: Path, nome: str) -> None:
        alvo = self.pasta / nome
        alvo.mkdir(parents=True, exist_ok=True)
        atual = alvo / "planta.sculta"
        if atual.exists():  # "volta como estava"
            shutil.copy2(atual, alvo / "planta anterior.sculta")
        for arq in ("planta.sculta", "modelo.glb", "foto.png", "textura.jpg", "textura.json"):
            if (de / arq).exists():
                shutil.copy2(de / arq, alvo / arq)

    def desfazer(self, nome: str = "") -> dict[str, Any]:
        mid = self.achar(nome)
        ant = self.pasta / mid / "planta anterior.sculta" if mid else None
        if ant is None or not ant.exists():
            return {"ok": False, "erro": "não tem versão anterior"}
        ok, _saida = self.montar(ant.read_text(encoding="utf-8"), self.pasta / ".obra")
        if not ok:
            return {"ok": False, "erro": "a versão anterior não abriu"}
        self._guardar(self.pasta / ".obra", mid)
        self._muda(modelo=mid, nome=mid, visivel=True, versao=int(time.time() * 1000))
        return {"ok": True, "nome": mid}

    # ---------- tela ----------
    def mostrar(self, nome: str = "") -> dict[str, Any]:
        mid = self.achar(nome)
        if not mid:
            return {"ok": False, "erro": "não achei esse objeto"}
        self._muda(modelo=mid, nome=mid, visivel=True, separado=False, plano=[], versao=int((self.pasta / mid / "modelo.glb").stat().st_mtime * 1000), zoom=1.0)
        return {"ok": True, "nome": mid}

    def esconder(self) -> dict[str, Any]:
        self._muda(visivel=False)
        return {"ok": True}

    def referencia(self, nome: str, para: str = "construir em 3D") -> Path | None:
        """Foto de um objeto que existe de verdade (Wikipédia e Commons). Ela olha as candidatas e escolhe: a primeira
        pode ser um logotipo ou outra coisa. Sem foto boa, vai de cabeça."""
        nome = _limpo(nome, 80)
        if not nome:
            return None
        try:
            import httpx
            from PIL import Image, ImageDraw
            from services.vida_fazeres import _UA
            links: list[str] = []
            with httpx.Client(timeout=12, headers=_UA, follow_redirects=True) as c:
                def busca(site: str, **kw: Any) -> list[str]:
                    q = c.get(f"https://{site}/w/api.php", params={"action": "query", "format": "json", "generator": "search", **kw}).json()
                    pgs = sorted((q.get("query") or {}).get("pages", {}).values(), key=lambda p: p.get("index", 9))
                    return [(p.get("thumbnail") or (p.get("imageinfo") or [{}])[0]).get("thumburl") or (p.get("thumbnail") or {}).get("source") or "" for p in pgs]
                for site, kw in (("en.wikipedia.org", {"gsrsearch": nome, "gsrlimit": 3, "prop": "pageimages", "piprop": "thumbnail", "pithumbsize": 800}),
                                 ("commons.wikimedia.org", {"gsrsearch": f"{nome} filetype:bitmap", "gsrnamespace": 6, "gsrlimit": 6, "prop": "imageinfo", "iiprop": "url", "iiurlwidth": 800})):
                    for _vez in range(2):  # o Commons às vezes responde "ocupado"
                        try:
                            achados = busca(site, **kw)
                        except Exception:  # noqa: BLE001
                            achados = []
                        links += achados
                        if achados:
                            break
                        time.sleep(1.5)
                links = [u for u in dict.fromkeys(links) if u.startswith("https://") and ".wikimedia.org/" in u][:8]
                pasta = self.pasta / ".obra"
                pasta.mkdir(parents=True, exist_ok=True)

                def baixa(iu: tuple[int, str]) -> Path | None:
                    try:
                        d = c.get(iu[1])
                        alvo = pasta / f"candidata{iu[0]}.jpg"
                        if d.status_code != 200 or len(d.content) > 8_000_000:
                            return None
                        alvo.write_bytes(d.content)
                        im = Image.open(alvo)
                        im.convert("RGBA")
                        branco = Image.new("RGB", im.size, "white")
                        branco.paste(im.convert("RGB"), mask=im.convert("RGBA").getchannel("A"))
                        branco.save(alvo, "JPEG", quality=92)
                        return alvo
                    except Exception:  # noqa: BLE001
                        return None
                with ThreadPoolExecutor(3) as ex:
                    fotos = [f for f in ex.map(baixa, enumerate(links)) if f]
            if not fotos:
                return None
            folha = Image.new("RGB", (4 * 360, 2 * 300), "gray")
            for i, f in enumerate(fotos):
                im = Image.open(f).convert("RGB")
                im.thumbnail((350, 290))
                folha.paste(im, (360 * (i % 4), 300 * (i // 4)))
                ImageDraw.Draw(folha).text((360 * (i % 4) + 6, 300 * (i // 4) + 4), str(i + 1), fill="red", font_size=44)
            folha.save(pasta / "candidatas.png")
            serve = ("Ela tem que mostrar O OBJETO de verdade, INTEIRO, de preferência de lado, com fundo branco ou bem liso. Logotipo, pedaço, desenho, caixa ou outra coisa não serve." if para != "desenhar" else
                     "Ela tem que mostrar bem o assunto: grande no quadro, nítido, bem iluminado, com luz e sombra claras e fundo simples; pessoa ou bicho, de preferência com o rosto de frente e grande. Logotipo, mapa, assinatura ou outra coisa não serve.")
            v = self.pensar(f"Vou {para}: {nome}. Qual destas fotos numeradas serve melhor de referência? {serve} numero = 0 se nenhuma serve.",
                            {"type": "OBJECT", "properties": {"numero": {"type": "INTEGER"}}, "required": ["numero"]}, pasta / "candidatas.png", 0.1)
            n = int(v.get("numero") or 0)
            if not 1 <= n <= len(fotos):
                return None
            alvo = pasta / "referencia.jpg"
            shutil.copy2(fotos[n - 1], alvo)
            return alvo
        except Exception as exc:  # noqa: BLE001
            logger.info("3D_SEM_REFERENCIA reason=%s", type(exc).__name__)
            return None

    def _tela(self) -> Path | None:
        """Foto da tela do PC agora ("faz em 3D isso que está na tela")."""
        try:
            import mss
            from PIL import Image
            self.pasta.mkdir(parents=True, exist_ok=True)
            with mss.mss() as s:
                g = s.grab(s.monitors[1])
            alvo = self.pasta / ".referencia.jpg"
            Image.frombytes("RGB", g.size, g.rgb).save(alvo, quality=88)
            return alvo
        except Exception:  # noqa: BLE001
            return None

    def acao(self, acao: str, texto: str = "", nome: str = "") -> dict[str, Any]:
        a = _limpo(acao, 20).lower()
        if a in ("criar", "criar_da_tela"):
            foto = self._tela() if a == "criar_da_tela" else None
            if a == "criar_da_tela" and foto is None:
                return {"ok": False, "erro": "não consegui ver a tela"}
            return self.comecar(texto or "o que está na foto", foto=foto, buscar=nome if foto is None else "")
        if a == "alterar":
            mid = self.achar(nome)
            return self.comecar(texto, base=mid) if mid else {"ok": False, "erro": "não tem objeto para alterar"}
        if a == "mostrar":
            return self.mostrar(nome or texto)
        if a == "esconder":
            return self.esconder()
        if a == "desfazer":
            return self.desfazer(nome)
        if a == "parar":
            self.parar = True
            self._muda(criando=False, etapa="", visivel=False)
            return {"ok": True}
        if a in ("aproximar", "afastar"):
            self._muda(zoom=max(.5, min(2.6, self.tela["zoom"] * (1.35 if a == "aproximar" else 1 / 1.35))))
            return {"ok": True}
        if a == "girar":
            self._muda(girar=not self.tela["girar"])
            return {"ok": True, "girando": self.tela["girar"]}
        if a in ("separar", "juntar"):
            self._muda(separado=a == "separar")
            return {"ok": True}
        if a == "lista":
            return {"ok": True, "modelos": [m["id"] for m in self.lista()[:30]]}
        return {"ok": False, "erro": f"ação desconhecida: {a}"}


def _sem_cerca(txt: object) -> str:
    t = str(txt or "").strip()
    m = re.search(r"```\w*\n(.*?)```", t, re.S)
    return (m.group(1) if m else t).strip()[:60_000]


def register(app, *, only_kira: Callable[[Any], bool], modelos: Modelos3D) -> Modelos3D:
    app.state.modelos3d = modelos

    @app.get("/api/3d/estado")
    async def estado_3d():
        """A cena do orbe (PC e celular) consulta a cada segundo e pouco; sem dado pessoal."""
        return {"ok": True, **modelos.tela, "textura": modelos.textura()}

    @app.get("/api/3d/modelo")
    async def arquivo_3d(nome: str = ""):
        if nome not in {m["id"] for m in modelos.lista()}:  # só nomes que existem na pasta: nada de caminho livre
            raise HTTPException(status_code=404)
        return FileResponse(modelos.pasta / nome / "modelo.glb", media_type="model/gltf-binary", headers={"Cache-Control": "no-cache"})

    @app.get("/api/3d/textura")
    async def textura_3d(nome: str = ""):
        if nome not in {m["id"] for m in modelos.lista()} or not (modelos.pasta / nome / "textura.jpg").exists():
            raise HTTPException(status_code=404)
        return FileResponse(modelos.pasta / nome / "textura.jpg", media_type="image/jpeg", headers={"Cache-Control": "no-cache"})

    @app.post("/api/3d/acao")
    async def acao_3d(request: Request, payload: dict = Body(default={})):
        if not only_kira(request):
            raise HTTPException(status_code=403)
        return await asyncio.to_thread(modelos.acao, payload.get("acao"), str(payload.get("texto") or "")[:2500], str(payload.get("nome") or "")[:80])

    return modelos


__all__ = ["Modelos3D", "register"]
