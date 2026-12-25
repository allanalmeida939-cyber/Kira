"""Caderno de erros da Kira (2026-12-24): o que deu errado, o que consertou, e se o conserto ajudou de verdade.

Vale para tudo que ela faz (areas: desenho, 3d, missao, conversa). Antes de tentar de novo, só os erros PARECIDOS com o que ela vai
fazer voltam à cabeça; depois da tentativa cada lição usada ganha ou perde ponto. Lição que não ajuda some sozinha.
Arquivo local (memory/local/cerebro/erros.json), lido e gravado também pelo processo das missões.
"""

from __future__ import annotations

import json
import os
import re
import threading
import time
import unicodedata
import uuid
from pathlib import Path
from typing import Any

ARQ = Path(os.getenv("KIRA_CADERNO") or Path(__file__).resolve().parents[1] / "memory" / "local" / "cerebro" / "erros.json")
MAX = 240
_lock = threading.Lock()
_VAZIAS = set("para com uma uns umas que dos das nos nas por pelo pela mais muito isso este esta esse essa como sem ser foi estava ficou fazer faz sobre "
              "quando onde tem ter depois antes ela ele meu minha seu sua the and".split())


def _limpo(txt: object, n: int) -> str:
    return " ".join(str(txt or "").split())[:n]


def palavras(txt: object) -> set[str]:
    t = unicodedata.normalize("NFKD", str(txt or "").lower()).encode("ascii", "ignore").decode()
    return {p[:6] for p in re.findall(r"[a-z0-9]{3,}", t) if p not in _VAZIAS}


def _ler() -> list[dict[str, Any]]:
    try:
        d = json.loads(ARQ.read_text(encoding="utf-8"))
        return [i for i in d if isinstance(i, dict) and i.get("erro")] if isinstance(d, list) else []
    except (OSError, ValueError):
        return []


def _gravar(itens: list[dict[str, Any]]) -> None:
    if len(itens) > MAX:  # sai o que menos ajudou e está parado há mais tempo
        fora = {i["id"] for i in sorted(itens, key=lambda i: (_valor(i), i.get("t", 0)))[:len(itens) - MAX]}
        itens = [i for i in itens if i["id"] not in fora]
    ARQ.parent.mkdir(parents=True, exist_ok=True)
    tmp = ARQ.with_suffix(f".{os.getpid()}.tmp")
    tmp.write_text(json.dumps(itens, ensure_ascii=False, indent=1), encoding="utf-8")
    tmp.replace(ARQ)


def _valor(i: dict[str, Any]) -> float:
    """Erro que se repete pesa mais; conserto que já funcionou pesa muito mais; o que atrapalhou afunda."""
    dias = (time.time() - float(i.get("t") or 0)) / 86400
    return min(3, i.get("vezes", 1)) * .4 + min(4, i.get("ajudou", 0)) * .6 - min(4, i.get("falhou", 0)) * .7 - min(1.0, dias / 90)


def anotar(area: str, alvo: str, erro: str, correcao: str = "") -> str:
    """Guarda um erro. O mesmo erro de novo não vira outra linha: conta mais uma vez. Devolve o id ('' = não guardou)."""
    erro, correcao, area = _limpo(erro, 260), _limpo(correcao, 260), _limpo(area, 20).lower()
    if len(erro) < 6:
        return ""
    pe = palavras(erro)
    with _lock:
        itens = _ler()
        for i in itens:
            po = palavras(i["erro"])
            if i.get("area") == area and pe and len(pe & po) / max(1, len(pe | po)) >= .6:
                i.update(vezes=int(i.get("vezes", 1)) + 1, t=time.time(), alvo=_limpo(f"{alvo}, {i.get('alvo', '')}", 160))
                if correcao and (not i.get("correcao") or i.get("falhou", 0) > i.get("ajudou", 0)):  # o conserto antigo não resolvia: vale o novo
                    i.update(correcao=correcao, ajudou=0, falhou=0)
                _gravar(itens)
                return i["id"]
        novo = {"id": uuid.uuid4().hex[:8], "area": area, "alvo": _limpo(alvo, 100), "erro": erro, "correcao": correcao, "vezes": 1, "ajudou": 0, "falhou": 0, "t": time.time()}
        _gravar(itens + [novo])
        return novo["id"]


def lembrar(area: str, alvo: str = "", k: int = 5) -> list[dict[str, Any]]:
    """Erros da mesma área que servem para ESTE alvo, os que mais ajudaram primeiro."""
    pa, out = palavras(alvo), []
    for i in _ler():
        v = _valor(i)
        if i.get("area") != area or i.get("falhou", 0) >= i.get("ajudou", 0) + 3:
            continue
        perto = len(pa & palavras(f"{i.get('alvo')} {i['erro']} {i.get('correcao')}"))
        if area == "missao" and pa and not perto:  # missão de outro assunto só faria barulho
            continue
        out.append((v + 1.5 * min(3, perto), i))
    return [i for _, i in sorted(out, key=lambda x: -x[0])[:k]]


def resultado(ids: list[str], ajudou: bool) -> None:
    """Depois da tentativa: as lições que ela levou ajudaram?"""
    if not ids:
        return
    with _lock:
        itens = _ler()
        for i in itens:
            if i["id"] in ids:
                i["ajudou" if ajudou else "falhou"] = int(i.get("ajudou" if ajudou else "falhou", 0)) + 1
        _gravar(itens)


def linhas(itens: list[dict[str, Any]]) -> str:
    return "\n".join(f"- {i['erro']}" + (f" -> {i['correcao']}" if i.get("correcao") else "") + (f" (já errei isso {i['vezes']} vezes)" if i.get("vezes", 1) > 1 else "")
                     + (" (esse conserto já funcionou)" if i.get("ajudou", 0) > i.get("falhou", 0) else "") for i in itens)


def bloco(area: str, alvo: str = "", k: int = 5) -> tuple[str, list[str]]:
    """(texto para o prompt, ids usados). Vazio quando ela nunca errou nada parecido."""
    itens = lembrar(area, alvo, k)
    return (("ERROS SEUS DE OUTRAS VEZES (não repita; use o conserto):\n" + linhas(itens)) if itens else "", [i["id"] for i in itens])


def para_mente(k: int = 6) -> str:
    """Entra em toda sessão de voz: o que ela não quer repetir, principalmente com o usuário."""
    itens = sorted(_ler(), key=lambda i: -(_valor(i) + (1.5 if i.get("area") == "conversa" else 0)))[:k]
    return "ERROS QUE VOCÊ JÁ COMETEU E O QUE FAZER NO LUGAR (é seu aprendizado: aja diferente, sem recitar nem ficar se desculpando):\n" + linhas(itens) if itens else ""


__all__ = ["anotar", "lembrar", "resultado", "bloco", "para_mente", "linhas"]
