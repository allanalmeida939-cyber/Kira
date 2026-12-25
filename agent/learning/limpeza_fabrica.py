"""Tira dos dados aprendidos o que veio junto no instalador antigo (exemplos de fábrica), uma vez só.

Só sai o que é idêntico ao que veio de fábrica (mesmo carimbo de hora). O que a pessoa ensinou ou disse fica intacto.
"""
from __future__ import annotations

import hashlib
import json
import os
from pathlib import Path

AQUI = Path(__file__).resolve().parent


def _limpar(dados: dict[str, dict], fab: dict) -> None:
    conj = {k: set(v) for k, v in fab.items()}
    voc, cmd, beh = dados["vocabulary"], dados["commands"], dados["behaviors"]
    pessoais = voc.get("personal") or {}
    for palavra, item in list(pessoais.items()):
        if repr(item.get("first_seen")) not in conj["palavras"]:
            continue
        if repr(item.get("last_seen")) in conj["ultimas"]:
            del pessoais[palavra]  # a pessoa nunca usou
        else:
            item["context"] = ""  # ela usa a palavra: fica a palavra, sai a frase de fábrica
    for alvo in (voc.get("taught") or {}, cmd.get("commands") or {}):
        for nome, item in list(alvo.items()):
            if isinstance(item, dict) and repr(item.get("learned_at")) in conj["ensinadas"]:
                del alvo[nome]
    pend = cmd.get("pending") or {}
    for nome, lista in list(pend.items()):
        fica = [i for i in lista if repr(i.get("ts")) not in conj["pendentes"]]
        if fica:
            pend[nome] = fica
        else:
            del pend[nome]
    for item in (beh.get("frequent_requests") or {}).values():
        item["contexts"] = [t for t in item.get("contexts") or []
                            if hashlib.sha256(str(t).encode()).hexdigest()[:16] not in conj["frases"]]


def limpar(pasta: Path | None = None) -> bool:
    pasta = pasta or AQUI / "data"
    marca = pasta / ".fabrica_limpa"
    if marca.exists() or not pasta.exists():
        return False
    try:
        fab = json.loads((AQUI / "fabrica.json").read_text(encoding="utf-8"))
        dados = {}
        for nome in ("vocabulary", "commands", "behaviors"):
            p = pasta / f"{nome}.json"
            dados[nome] = json.loads(p.read_text(encoding="utf-8")) if p.exists() else {}
        antes = json.dumps(dados, sort_keys=True)
        _limpar(dados, fab)
        if json.dumps(dados, sort_keys=True) != antes:
            for nome, d in dados.items():
                if d:
                    tmp = pasta / f"{nome}.json.tmp"
                    tmp.write_text(json.dumps(d, ensure_ascii=False, indent=2), encoding="utf-8")
                    os.replace(tmp, pasta / f"{nome}.json")
        marca.write_text("ok", encoding="ascii")
        return True
    except Exception:  # noqa: BLE001 - nunca impede a Kira de abrir; tenta de novo na próxima
        return False
