"""Repertório da Kira (2026-12-24): formas de pensar, reflexões, humor e o que ela sabe das próprias ferramentas.

São sementes de pensamento, NÃO fatos: nada aqui conta algo que aconteceu nem diz algo sobre o usuário. Ficam separadas do
que ela mesma aprendeu (memory/local/cerebro), que sempre vale mais e nunca é apagado por este arquivo. Por conversa
entra só um punhado, que muda a cada 4 horas; o resto acende por assunto (cerebro 'pensar') e na reflexão autônoma.
Este módulo só lê JSON: não carrega modelo, então serve também dentro da missão.
"""

from __future__ import annotations

import json
import random
import unicodedata
from datetime import datetime
from functools import lru_cache
from pathlib import Path

PASTA = Path(__file__).with_name("brain_seed")
_VAZIAS = {"para", "pela", "pelo", "como", "mais", "isso", "esse", "essa", "este", "esta", "quando", "onde", "qual", "minha",
           "meu", "dele", "dela", "sobre", "fazer", "abrir", "abre", "kira", "dono", "depois", "antes", "entao", "aqui", "favor"}
# palavra do pedido -> assunto das lições
_ASSUNTO = {"discord": "discord", "servidor": "discord", "whatsapp": "whatsapp", "zap": "whatsapp", "mensagem": "whatsapp",
            "instagram": "instagram", "insta": "instagram", "seguidor": "instagram", "seguidores": "instagram", "missao": "kirasky",
            "kirasky": "kirasky", "tela": "pc", "janela": "pc", "programa": "pc", "computador": "pc", "celular": "celular",
            "tv": "casa", "site": "navegador", "navegador": "navegador", "comprar": "navegador", "preco": "navegador"}


def _dobra(texto: object) -> str:
    return "".join(c for c in unicodedata.normalize("NFKD", str(texto or "").lower()) if not unicodedata.combining(c))


def _palavras(texto: object) -> set[str]:
    limpo = "".join(c if c.isalnum() else " " for c in _dobra(texto))
    return {p for p in limpo.split() if (len(p) > 3 or p == "tv") and p not in _VAZIAS}


@lru_cache(maxsize=8)
def _ler(nome: str) -> tuple[dict, ...]:
    try:
        dados = json.loads((PASTA / nome).read_text(encoding="utf-8"))
        return tuple(i for i in dados if isinstance(i, dict) and i.get("text"))
    except (OSError, ValueError):
        return ()


def pensamentos() -> tuple[dict, ...]:
    return _ler("pensamentos.json") + sentir()


def sentir() -> tuple[dict, ...]:
    """2026-12-24: o que ela aprendeu sobre gente: ler histórias, empatia, cada sentimento, quando ouvir ou opinar."""
    return _ler("sentir.json")


def desenho() -> tuple[dict, ...]:
    return _ler("desenho.json")


def solucoes() -> tuple[dict, ...]:
    return _ler("solucoes.json")


_COMUNS = {"nao", "comigo", "ficou", "tudo", "meio", "quem", "voce", "disse", "fica", "minha", "meus", "suas", "seus", "ele", "ela", "que", "com",
           "uma", "por", "dos", "das", "foi", "era", "tem", "ser", "sua", "seu", "nos", "muito", "ainda", "agora", "hoje", "coisa", "vontade", "propria",
           "aconteceu", "fato", "achou", "valeu", "quis", "porque", "esperava", "min", "nada", "nisso", "olhando", "imagem"}


def _raiz(p: str) -> str:
    return p[:-1] if len(p) > 4 and p.endswith("s") else p


def _termos(texto: object) -> set[str]:
    limpo = "".join(c if c.isalnum() else " " for c in _dobra(texto)).split()
    return {_raiz(p) for p in limpo if len(p) > 2 and p not in _VAZIAS and p not in _COMUNS}


@lru_cache(maxsize=4)
def _fichas(nome: str) -> tuple[tuple, dict[str, float]]:
    """(assunto, chaves, palavras do texto) de cada lição e quanto cada palavra diz (rara diz mais)."""
    import math
    linhas, conta = [], {}
    for item in _ler(nome):
        ch = {_raiz(c) for c in item.get("chaves") or []} - _COMUNS
        linhas.append((_termos(item.get("sobre")), ch, _termos(item["text"]) - ch))
        for c in set().union(*linhas[-1]):
            conta[c] = conta.get(c, 0) + 1
    return tuple(linhas), {c: math.log(1 + len(linhas) / n) for c, n in conta.items()}


def _lembra(nome: str, texto: str, quantas: int) -> list[str]:
    ditas = _termos(texto)
    fichas, peso = _fichas(nome)
    notas = []
    for ordem, (item, (sobre, chaves, resto)) in enumerate(zip(_ler(nome), fichas)):
        nota = sum(1.5 * peso[c] for c in ditas & sobre) + sum(peso[c] for c in ditas & chaves) + sum(.5 * peso[c] for c in ditas & resto)
        if nota >= 3:
            notas.append((-nota, ordem, item["text"]))
    return [t for _, _, t in sorted(notas)[:quantas]]


def sentir_para(texto: str, quantas: int = 8) -> list[str]:
    """Lições de gente que o acontecimento faz lembrar (só lembrança; quem decide o que sentir é ela)."""
    return _lembra("sentir.json", texto, quantas)


def desenho_para(texto: str, quantas: int = 10) -> list[str]:
    return _lembra("desenho.json", texto, quantas)


def solucoes_para(texto: str, quantas: int = 5) -> list[str]:
    return _lembra("solucoes.json", texto, quantas)


def licoes() -> tuple[dict, ...]:
    return _ler("licoes.json")


def amostra(quantos: int = 18, *, agora: datetime | None = None) -> list[str]:
    """Pensamentos do período, espalhados pelos temas. Iguais por 4 horas (as instruções não mudam a cada chamada)."""
    agora = agora or datetime.now()
    sorteio = random.Random(f"{agora:%Y%m%d}-{agora.hour // 4}")
    por_tema: dict[str, list[str]] = {}
    for item in pensamentos():
        por_tema.setdefault(str(item.get("tema")), []).append(item["text"])
    for lista in por_tema.values():
        sorteio.shuffle(lista)
    saida: list[str] = []
    while por_tema and len(saida) < quantos:
        for tema in list(por_tema):
            if len(saida) >= quantos:
                break
            saida.append(por_tema[tema].pop())
            if not por_tema[tema]:
                del por_tema[tema]
    return saida


def licoes_base() -> list[str]:
    return [i["text"] for i in licoes() if i.get("base")]


def licoes_para(texto: str, quantas: int = 8, *, sempre: str = "") -> list[str]:
    """Lições ligadas ao pedido, por palavra (sem modelo). `sempre` = assunto que entra mesmo sem ser citado."""
    palavras = _palavras(texto)
    assuntos = {_ASSUNTO[p] for p in palavras if p in _ASSUNTO}
    notas = []
    for ordem, item in enumerate(licoes()):
        nota = 3 * (item.get("tema") in assuntos) + len(palavras & _palavras(item["text"])) + 1.5 * (item.get("tema") == sempre)
        if nota:
            notas.append((-nota, ordem, item["text"]))
    return [t for _, _, t in sorted(notas)[:quantas]]


__all__ = ["amostra", "licoes", "licoes_base", "licoes_para", "pensamentos", "sentir", "sentir_para", "desenho", "desenho_para", "solucoes", "solucoes_para"]
