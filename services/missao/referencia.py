"""Desenhar olhando uma foto (2026-12-24): a Kira aponta o que importa na imagem e o código mede.

Mesmo princípio do 3D (services/modelo3d.py): ela diz ONDE estão as partes (olhos, boca, janela...), o código copia contorno e cor
exatos. Antes de pegar no mouse ela ensaia "de cabeça" (simular), compara com a foto parte por parte, corrige onde ficou pior
e só então pinta de verdade (pintar.py). A TÉCNICA que venceu fica guardada por tipo de assunto (services/vida_fazeres.py).
"""

from __future__ import annotations

from pathlib import Path
from typing import Any

import cv2
import numpy as np

YUNET = Path(__file__).resolve().parents[2] / "models" / "vision" / "face_detection_yunet_2023mar.onnx"  # o mesmo da webcam (services/face_book.py)
TECNICA0 = {"tons": 10, "detalhe": 4, "alisar": 3, "foco": 2, "cor": True, "contorno": False}
FAIXAS = {"tons": (3, 16), "detalhe": (1, 6), "alisar": (1, 9), "foco": (0, 3)}
MAX_FORMAS = 230  # o pintar.py aceita 240


def ajeita(t: dict[str, Any] | None) -> dict[str, Any]:
    t = {**TECNICA0, **{k: v for k, v in (t or {}).items() if k in TECNICA0 and v is not None}}
    for k, (lo, hi) in FAIXAS.items():
        try:
            t[k] = max(lo, min(hi, int(float(t[k]))))
        except (TypeError, ValueError):
            t[k] = TECNICA0[k]
    return {**t, "cor": bool(t["cor"]), "contorno": bool(t["contorno"])}


def ler(p: Path):
    im = cv2.imdecode(np.frombuffer(Path(p).read_bytes(), np.uint8), cv2.IMREAD_UNCHANGED)
    if im is None:
        raise ValueError("imagem ilegível")
    if im.dtype != np.uint8:
        im = (im / 257).astype(np.uint8)
    if im.ndim == 2:
        return cv2.cvtColor(im, cv2.COLOR_GRAY2BGR)
    if im.shape[2] == 4:  # fundo transparente vira branco
        a = im[:, :, 3:].astype(np.float32) / 255
        return (im[:, :, :3] * a + 255 * (1 - a)).astype(np.uint8)
    return im


def _rosto(img):
    if not YUNET.exists():
        return None
    H, W = img.shape[:2]
    k = min(1.0, 900 / max(H, W))
    peq = cv2.resize(img, None, fx=k, fy=k, interpolation=cv2.INTER_AREA) if k < 1 else img
    d = cv2.FaceDetectorYN.create(str(YUNET), "", (peq.shape[1], peq.shape[0]), .7, .3, 20)
    _, fs = d.detect(peq)
    return None if fs is None or not len(fs) else max(fs, key=lambda f: f[2] * f[3])[:14] / k


def enquadra(img, rosto: bool = True):
    """Recorta em volta do rosto (com cabelo e ombros), se houver um só bem claro."""
    f = _rosto(img) if rosto else None
    if f is not None:
        H, W = img.shape[:2]
        x, y, w, h = (float(v) for v in f[:4])
        if w > W / 9:
            img = img[max(0, int(y - .5 * h)):min(H, int(y + 1.5 * h)), max(0, int(x - .55 * w)):min(W, int(x + 1.55 * w))]
    k = 420 / max(img.shape[:2])
    return cv2.resize(img, None, fx=k, fy=k, interpolation=cv2.INTER_AREA if k < 1 else cv2.INTER_CUBIC)


def partes_do_rosto(img) -> list[dict[str, Any]]:
    """Olhos, nariz e boca medidos na foto: [{nome, x, y, w, h}] de 0 a 1000."""
    f = _rosto(img)
    if f is None:
        return []
    H, W = img.shape[:2]
    w, p = float(f[2]), np.asarray(f[4:14], dtype=float).reshape(5, 2)
    if w < W / 9:
        return []
    boca = (p[3] + p[4]) / 2
    out = []
    for nome, (cx, cy), lw, lh in (("olho esquerdo", p[0], .34, .24), ("olho direito", p[1], .34, .24), ("nariz", p[2], .32, .28), ("boca", boca, .48, .24)):
        x0, y0 = max(0, cx - lw * w / 2), max(0, cy - lh * w / 2)
        x1, y1 = min(W, cx + lw * w / 2), min(H, cy + lh * w / 2)
        if x1 - x0 > 4 and y1 - y0 > 4:
            out.append({"nome": nome, "x": x0 * 1000 / W, "y": y0 * 1000 / H, "w": (x1 - x0) * 1000 / W, "h": (y1 - y0) * 1000 / H})
    return out


def _caixa(p: dict[str, Any], W: int, H: int) -> tuple[int, int, int, int] | None:
    try:
        x, y, w, h = (float(p[k]) for k in "xywh")
    except (KeyError, TypeError, ValueError):
        return None
    x0, y0, x1, y1 = (int(max(0, min(L, v * L / 1000))) for v, L in ((x, W), (y, H), (x + w, W), (y + h, H)))
    return (x0, y0, x1, y1) if x1 - x0 >= 8 and y1 - y0 >= 8 else None


def plano(img, tecnica: dict[str, Any], partes: list[dict[str, Any]] | None = None, atencao=None, maximo: int = MAX_FORMAS) -> dict[str, Any]:
    """Foto enquadrada -> {"proporcao", "formas"} do pintar.py: manchas de cor da maior para a menor, mais finas nas partes que importam."""
    from scipy import ndimage
    t = ajeita(tecnica)
    H, W = img.shape[:2]
    foco = np.zeros((H, W), np.float32) if atencao is None else atencao.astype(np.float32).copy()
    for p in partes or []:
        c = _caixa(p, W, H)
        if c:
            cv2.ellipse(foco, ((c[0] + c[2]) // 2, (c[1] + c[3]) // 2), ((c[2] - c[0]) // 2, (c[3] - c[1]) // 2), 0, 0, 360, 1.0, -1)
    foco = cv2.GaussianBlur(foco, (0, 0), 5) if t["foco"] else foco * 0
    fundo = img
    for _ in range(1 + t["alisar"] // 3):
        fundo = cv2.bilateralFilter(fundo, 9, 14 + 7 * t["alisar"], 7)
    fino = cv2.bilateralFilter(img, 5, 14, 3)
    lisa = (fundo * (1 - foco[..., None]) + fino * foco[..., None]).astype(np.uint8)
    lab = cv2.cvtColor(lisa, cv2.COLOR_BGR2LAB).astype(np.float32)
    if not t["cor"]:
        lab[..., 1:] = 128
    # paleta: as cores das partes importantes pesam mais na escolha
    rng = np.random.default_rng(7)
    pts = lab.reshape(-1, 3)
    peso = 1 + 2.0 * t["foco"] * foco.reshape(-1)
    am = pts[rng.choice(len(pts), 9000, p=peso / peso.sum())]
    cv2.setRNGSeed(7)
    _, _, cs = cv2.kmeans(am, t["tons"], None, (cv2.TERM_CRITERIA_EPS + cv2.TERM_CRITERIA_MAX_ITER, 25, .5), 2, cv2.KMEANS_PP_CENTERS)
    cs = cs[np.argsort(cs[:, 0])]
    mapa = np.argmin(((pts[:, None] - cs[None]) ** 2).sum(-1), 1).reshape(H, W).astype(np.uint8)
    mapa = np.where(foco > .35, cv2.medianBlur(mapa, 3), cv2.medianBlur(mapa, 2 * (t["alisar"] // 2) + 3)).astype(np.uint8)
    cor = ["#%02x%02x%02x" % tuple(int(v) for v in cv2.cvtColor(np.uint8([[c]]), cv2.COLOR_LAB2BGR)[0, 0][::-1]) for c in np.clip(cs, 0, 255)]
    area_min = {1: 420, 2: 230, 3: 130, 4: 75, 5: 45, 6: 28}[t["detalhe"]] * W * H / (420 * 420)

    def manchas(m):
        comp, n = np.zeros((H, W), np.int32), 0
        for k in range(len(cs)):
            q, r = cv2.connectedComponents((m == k).astype(np.uint8), connectivity=4)
            comp[r > 0] = r[r > 0] + n
            n += q - 1
        return comp, n
    # mancha pequena demais vira a vizinha; nas partes que importam o "pequena demais" é bem menor
    comp, n = manchas(mapa)
    area = np.bincount(comp.ravel(), minlength=n + 1).astype(float)
    dentro = np.bincount(comp.ravel(), weights=foco.ravel(), minlength=n + 1) / np.maximum(area, 1)
    # com partes marcadas, o fundo pede mancha maior: as formas vão para o que importa
    fora = np.clip(1 - dentro * 2, 0, 1) * (1.0 if partes and t["foco"] else 0.0)
    corte = area_min * (1 + 3 * fora) / (1 + 3.0 * t["foco"] * dentro)
    valor = area * (1 + 3.0 * t["foco"] * dentro) / (1 + 3 * fora)
    fica = area >= np.maximum(corte, 7)
    fica[0] = False
    if fica.sum() > maximo - 1 - 14 * t["contorno"]:
        lim = np.sort(valor[fica])[-(maximo - 1 - 14 * t["contorno"])]
        fica &= valor >= lim
    if not fica.any():
        fica[int(np.argmax(area[1:])) + 1] = True
    _, idx = ndimage.distance_transform_edt(~fica[comp], return_indices=True)
    mapa = mapa[idx[0], idx[1]]
    comp, n = manchas(mapa)
    # cada mancha cheia por dentro; quem está dentro de outra é pintada depois (furos saem certos)
    solto = {1: 2.6, 2: 2.0, 3: 1.5, 4: 1.1, 5: .85, 6: .65}[t["detalhe"]]
    formas: list[dict[str, Any]] = []
    caixas = ndimage.find_objects(comp)
    for i, cx in enumerate(caixas, 1):
        if cx is None:
            continue
        ys, xs = max(0, cx[0].start - 1), max(0, cx[1].start - 1)
        m = cv2.copyMakeBorder((comp[cx] == i).astype(np.uint8), 1, 1, 1, 1, cv2.BORDER_CONSTANT)
        cont, _ = cv2.findContours(m, cv2.RETR_EXTERNAL, cv2.CHAIN_APPROX_SIMPLE)
        c = max(cont, key=cv2.contourArea)
        eps = solto * (1 - .6 * min(1.0, float(foco[cx][comp[cx] == i].mean()))) if t["foco"] else solto
        p = cv2.approxPolyDP(c, eps, True).reshape(-1, 2)
        if len(p) < 3:
            continue
        cheia = np.zeros_like(m)
        cv2.drawContours(cheia, [c], -1, 1, -1)
        p = p + (cx[1].start - 1, cx[0].start - 1)
        filhos = set(np.unique(comp[cx][cheia[1:-1, 1:-1] > 0]).tolist()) - {i, 0}
        k = int(mapa[cx][comp[cx] == i][0])
        formas.append({"i": i, "k": k, "a": int(cheia.sum()), "filhos": filhos,
                       "f": {"forma": "poligono", "pontos": " ".join(f"{x * 1000 / (W - 1):.0f},{y * 1000 / (H - 1):.0f}" for x, y in np.clip(p, 0, (W - 1, H - 1))), "cor": cor[k]}})
    maior = int(np.bincount(mapa.ravel()).argmax())
    out = [{"forma": "retangulo", "x": 0, "y": 0, "w": 1000, "h": 1000, "cor": cor[maior]}]
    # ordem: respeita quem fica por cima e junta a mesma cor (trocar de cor no Paint custa uns segundos)
    pais = {f["i"]: 0 for f in formas}
    for f in formas:
        f["filhos"] &= pais.keys()
        for j in f["filhos"]:
            pais[j] += 1
    falta, k = {f["i"]: f for f in formas}, maior
    while falta:
        livres = [f for f in falta.values() if pais[f["i"]] <= 0] or [max(falta.values(), key=lambda f: f["a"])]
        mesma = [f for f in livres if f["k"] == k]
        if not mesma:
            k = max(livres, key=lambda f: sum(g["a"] for g in livres if g["k"] == f["k"]))["k"]
            mesma = [f for f in livres if f["k"] == k]
        for f in sorted(mesma, key=lambda f: -f["a"]):
            out.append(f["f"])
            falta.pop(f["i"])
            for j in f["filhos"]:
                pais[j] -= 1
    if t["contorno"]:
        e = cv2.Canny(cv2.GaussianBlur(cv2.cvtColor(img, cv2.COLOR_BGR2GRAY), (5, 5), 0), 55, 150)
        cl, _ = cv2.findContours(e, cv2.RETR_LIST, cv2.CHAIN_APPROX_NONE)
        for c in sorted(cl, key=lambda c: -cv2.arcLength(c, False))[:14]:
            if cv2.arcLength(c, False) > 70:
                p = cv2.approxPolyDP(c, 1.2, False).reshape(-1, 2)
                out.append({"forma": "linha", "espessura": 1, "cor": cor[0], "pontos": " ".join(f"{x * 1000 / W:.0f},{y * 1000 / H:.0f}" for x, y in p[:60])})
    return {"limpar": True, "proporcao": round(W / H, 3), "formas": out, "max": len(out)}


def simular(spec: dict[str, Any], W: int, H: int):
    """Como o desenho fica no Paint, sem abrir o Paint."""
    im = np.full((H, W, 3), 255, np.uint8)
    for f in spec["formas"]:
        cor = tuple(int(f["cor"][i:i + 2], 16) for i in (5, 3, 1))
        if f["forma"] == "retangulo":
            im[:] = cor
            continue
        p = np.array([[float(v) for v in q.split(",")] for q in f["pontos"].split()])
        p = np.round(p * (W - 1, H - 1) / 1000).astype(np.int32)
        if f["forma"] == "linha":
            cv2.polylines(im, [p], False, cor, 1)
        else:
            cv2.fillPoly(im, [p], cor)
            cv2.polylines(im, [p], True, cor, 1)
    return im


def tira_margem(obra: Path) -> None:
    """O Paint salva a tela inteira: fica só o desenho, com uma borda branca pequena."""
    im = ler(obra)
    ys, xs = np.where(im.min(axis=2) < 246)
    if len(xs) < 200:
        return
    y0, y1, x0, x1 = (int(v) for v in (*np.percentile(ys, (.2, 99.8)), *np.percentile(xs, (.2, 99.8))))
    im = im[max(0, y0 - 12):y1 + 13, max(0, x0 - 12):x1 + 13]
    Path(obra).write_bytes(cv2.imencode(".png", im)[1].tobytes())


def recorta_quadro(quadro, W: int, H: int):
    """O que foi pintado, do tamanho da foto (o Paint deixa margem branca). None = quadro vazio."""
    g = cv2.cvtColor(quadro, cv2.COLOR_BGR2GRAY)
    ys, xs = np.where(g < 246)
    if len(xs) < 200:
        return None
    q = quadro[np.percentile(ys, .2).astype(int):np.percentile(ys, 99.8).astype(int) + 1, np.percentile(xs, .2).astype(int):np.percentile(xs, 99.8).astype(int) + 1]
    return cv2.resize(q, (W, H), interpolation=cv2.INTER_AREA)


def comparar(q, foto, partes: list[dict[str, Any]] | None = None, cor: bool = True) -> dict[str, Any]:
    """Quadro do MESMO tamanho da foto. {nota, forma, cor, partes: {nome: nota}, pior} de 0 a 10, mais o mapa do erro."""
    from skimage.metrics import structural_similarity as ssim
    H, W = foto.shape[:2]
    cz = lambda im, s: cv2.GaussianBlur(cv2.cvtColor(im, cv2.COLOR_BGR2GRAY), (0, 0), s)
    fino = ssim(cz(q, 1.0), cz(foto, 1.0), data_range=255, full=True)[1]
    grosso = ssim(cz(q, 3.0), cz(foto, 3.0), data_range=255)
    forma = 10 * max(0.0, .5 * float(fino.mean()) + .5 * float(grosso))
    la, lb = (cv2.GaussianBlur(cv2.cvtColor(im, cv2.COLOR_BGR2LAB), (0, 0), 2).astype(np.float32) for im in (q, foto))
    if not cor:
        la[..., 1:] = lb[..., 1:] = 128
    de = np.sqrt((((la - lb) * (100 / 255, 1, 1)) ** 2).sum(-1))
    c = 10 * max(0.0, 1 - float(de.mean()) / 30)
    notas = {}
    for p in partes or []:
        b = _caixa(p, W, H)
        if b:
            s = np.s_[b[1]:b[3], b[0]:b[2]]
            notas[str(p.get("nome") or "parte")[:30]] = round(max(0.0, 10 * (.75 * float(fino[s].mean()) + .25 * max(0.0, 1 - float(de[s].mean()) / 30))), 1)
    n = .4 * forma + .2 * c + .4 * float(np.mean(list(notas.values()))) if notas else .65 * forma + .35 * c
    return {"nota": round(max(0.0, min(10.0, n)), 1), "forma": round(forma, 1), "cor": round(c, 1), "partes": notas,
            "pior": min(notas, key=notas.get) if notas else "", "erro": np.clip((1 - fino) / 1.2, 0, 1).astype(np.float32) * .6 + np.clip(de / 30, 0, 1) * .4}


def nota(quadro, foto, partes: list[dict[str, Any]] | None = None, cor: bool = True) -> float:
    q = recorta_quadro(quadro, foto.shape[1], foto.shape[0])
    return 0.0 if q is None else comparar(q, foto, partes, cor)["nota"]


def ensaiar(img, tecnica: dict[str, Any], partes: list[dict[str, Any]] | None = None, para=lambda: False) -> dict[str, Any]:
    """Desenha de cabeça várias vezes: muda uma coisa da técnica por vez, guarda o que melhora e depois retoca onde errou mais.
    {spec, tecnica, resultado, quadro, passos: [frases do que funcionou ou não]}"""
    H, W = img.shape[:2]

    def tenta(t, at=None):
        s = plano(img, t, partes, at)
        q = simular(s, W, H)
        return {"spec": s, "tecnica": t, "quadro": q, "at": at, "resultado": comparar(q, img, partes, t["cor"])}
    melhor = tenta(ajeita(tecnica))
    inicio, passos = melhor["resultado"]["nota"], []
    for campo, saltos in (("detalhe", (1, -1)), ("tons", (3, -3)), ("alisar", (-2, 2)), ("foco", (1, -1)), ("contorno", (None,))):
        for d in saltos:
            if para():
                break
            t = ajeita({**melhor["tecnica"], campo: not melhor["tecnica"][campo] if d is None else melhor["tecnica"][campo] + d})
            if t == melhor["tecnica"]:
                continue
            r = tenta(t)
            ganho = r["resultado"]["nota"] - melhor["resultado"]["nota"]
            if ganho >= .1:
                passos.append(f"{campo} de {_diz(melhor['tecnica'][campo])} para {_diz(t[campo])}: subiu {ganho:.1f}")
                melhor = r
                break
            if ganho <= -.3:
                passos.append(f"{campo} em {_diz(t[campo])}: piorou {-ganho:.1f}")
    for _ in range(2):  # olha onde ficou mais diferente e capricha ali
        if para():
            break
        e = cv2.GaussianBlur(melhor["resultado"]["erro"], (0, 0), 7)
        at = np.clip((e - np.percentile(e, 70)) / (np.percentile(e, 98) - np.percentile(e, 70) + 1e-6), 0, 1) * .8
        r = tenta(ajeita({**melhor["tecnica"], "foco": max(1, melhor["tecnica"]["foco"])}), at if melhor["at"] is None else np.maximum(at, melhor["at"]))
        ganho = r["resultado"]["nota"] - melhor["resultado"]["nota"]
        if ganho < .05:
            break
        passos.append(f"retoquei onde estava mais diferente da foto: subiu {ganho:.1f}")
        melhor = r
    return {**melhor, "inicio": inicio, "passos": passos}


def _diz(v: Any) -> str:
    return "ligado" if v is True else "desligado" if v is False else str(v)


def lado_a_lado(foto, quadro, destino: Path) -> Path:
    destino.write_bytes(cv2.imencode(".jpg", np.hstack([foto, np.full((foto.shape[0], 12, 3), 255, np.uint8), quadro]), [cv2.IMWRITE_JPEG_QUALITY, 90])[1].tobytes())
    return destino
