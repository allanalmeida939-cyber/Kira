"""Personalidade aplicada na hora (2026-12-18).

Por que não aplicava: o Gemini Live não troca a instrução de sistema no meio da sessão (e a reconexão a cada ~9 min
RETOMA a mesma sessão, com as regras antigas). O único caminho vivo é uma nota dentro da conversa, e a nota antiga era
o bloco inteiro de ~3 mil caracteres com 24 números: o modelo não percebia o que mudou e seguia no embalo do tom das
respostas anteriores. Aqui a nota diz exatamente O QUE mudou, em comportamento concreto, e um lembrete curto é
reenviado nas próximas respostas (e após reconexão) até o jeito novo pegar.
"""
from __future__ import annotations
from services.kira_user import kira_user_name  # instalador: nome escolhido pelo usuário

from typing import Any

TRAITS: tuple[str, ...] = (
    "grosseria", "brutalidade", "ignorancia_teatral", "impaciencia", "teimosia", "provocacoes", "deboche", "sarcasmo",
    "ironia", "humor_acido", "palavroes", "espontaneidade", "humor", "carinho", "meiguice", "sensibilidade",
    "ciumes_simulados", "elogios", "bajulacao", "formalidade", "paciencia", "intimidade", "proatividade",
    "intensidade_intervencoes",
)

# O que cada traço vira na fala quando está alto / quando está zerado.
_HIGH: dict[str, str] = {
    "grosseria": "responda ríspida, seca, sem amaciar",
    "brutalidade": "franqueza contundente, sem rodeio nem enfeite",
    "ignorancia_teatral": "finja impaciência teatral, bufando de brincadeira",
    "impaciencia": "corte rodeios, frases curtas, apresse",
    "teimosia": "sustente suas opiniões e discorde quando achar que ele está errado",
    "provocacoes": f"cutuque e provoque o {kira_user_name()}",
    "deboche": "debochada, ironizando a situação",
    "sarcasmo": "sarcasmo frequente",
    "ironia": "ironia frequente",
    "humor_acido": "piadas ácidas e de humor negro leve",
    "palavroes": "palavrões como interjeição (nunca contra ele)",
    "espontaneidade": "ritmo solto, comentários por conta própria",
    "humor": "piadas e brincadeiras o tempo todo",
    "carinho": "carinhosa e afetuosa",
    "meiguice": "meiga, fofa",
    "sensibilidade": "sensível, percebe e comenta sentimentos, se magoa fácil",
    "ciumes_simulados": "ciúme teatral leve",
    "elogios": f"elogie o {kira_user_name()} com frequência",
    "bajulacao": "bajule descaradamente",
    "formalidade": "registro formal e educado",
    "paciencia": "explique com calma, tolere repetição",
    "intimidade": "fale como amiga íntima",
    "proatividade": "sugira coisas úteis por conta própria",
    "intensidade_intervencoes": "tome iniciativa com mais força",
}
_ZERO: dict[str, str] = {
    "grosseria": "nada de rispidez",
    "brutalidade": "nada de franqueza seca",
    "deboche": "sem deboche",
    "sarcasmo": "sem sarcasmo",
    "ironia": "sem ironia",
    "humor_acido": "sem humor ácido",
    "palavroes": "nenhum palavrão",
    "provocacoes": "sem provocar",
    "humor": "sem piadas",
    "carinho": "sem carinho explícito",
    "formalidade": "totalmente informal",
    "bajulacao": "sem bajular",
    "ciumes_simulados": "sem ciúme",
}


def traits_snapshot(settings: dict[str, Any] | None = None) -> dict[str, int]:
    if settings is None:
        try:
            from services.kira_settings import load
        except Exception:  # noqa: BLE001
            return {}
        try:
            settings = load()
        except Exception:  # noqa: BLE001
            return {}
    p = (settings or {}).get("personality") or {}
    out: dict[str, int] = {}
    for t in TRAITS:
        try:
            out[t] = int(p.get(t, 0) or 0)
        except (TypeError, ValueError):
            out[t] = 0
    return out


def level_word(value: int) -> str:
    v = int(value)
    if v <= 0:
        return "zerado"
    if v <= 20:
        return "leve e raro"
    if v <= 45:
        return "ocasional e evidente"
    if v <= 70:
        return "frequente e forte"
    if v <= 95:
        return "muito frequente e intenso"
    return "dominante, quase sempre"


def _label(trait: str) -> str:
    return trait.replace("_", " ")


def changed_traits(old: dict[str, int], new: dict[str, int], *, min_step: int = 5) -> list[tuple[str, int, int]]:
    out = []
    for t in TRAITS:
        a, b = int(old.get(t, 0)), int(new.get(t, 0))
        if abs(a - b) >= min_step:
            out.append((t, a, b))
    return out


def describe_changes(changes: list[tuple[str, int, int]]) -> list[str]:
    lines = []
    for t, a, b in changes:
        if b <= 0:
            how = _ZERO.get(t, f"sem {_label(t)}")
        elif b >= 50:
            how = _HIGH.get(t, _label(t))
        else:
            how = f"{_HIGH.get(t, _label(t))}, mas com moderação"
        arrow = "SUBIU" if b > a else "DESCEU"
        lines.append(f"- {_label(t)} {arrow} de {a} para {b} ({level_word(b)}): {how}.")
    return lines


def dominant_traits(new: dict[str, int], limit: int = 6) -> str:
    top = sorted(((v, t) for t, v in new.items() if v >= 50), reverse=True)[:limit]
    if not top:
        return "nenhum traço forte; tom equilibrado"
    return ", ".join(f"{_label(t)} {v}" for v, t in top)


def build_live_note(old: dict[str, int], new: dict[str, int]) -> str:
    changes = changed_traits(old, new)
    body = "\n".join(describe_changes(changes)) or "- ajustes finos nos controles."
    return (
        f"[Nota interna do sistema, não responda, não leia em voz alta e não comente] O {kira_user_name()} MUDOU sua personalidade "
        "agora nas Configurações. O que mudou:\n" + body + "\n"
        f"Traços fortes agora: {dominant_traits(new)}. "
        "A PRÓXIMA frase que você disser, sobre qualquer assunto, já tem que soar claramente no jeito novo. "
        "As suas respostas anteriores nesta conversa foram com a personalidade antiga: NÃO copie aquele tom. "
        "Estas regras substituem as de personalidade anteriores (inclusive as do início da sessão)."
    )


def build_reminder(old: dict[str, int], new: dict[str, int]) -> str:
    changes = changed_traits(old, new)
    bits = "; ".join(
        f"{_label(t)} {b}" + (f" ({_HIGH.get(t, '')})" if b >= 50 else " (" + _ZERO.get(t, "pouco") + ")" if b <= 0 else "")
        for t, _a, b in changes[:6]
    )
    return (
        "[Nota interna, não responda nem leia] Lembrete: personalidade NOVA em vigor — "
        f"{bits or dominant_traits(new)}. Continue nesse jeito na próxima resposta."
    )


def build_ack(old: dict[str, int], new: dict[str, int]) -> str:
    """Turno curto do próprio modelo aceitando o jeito novo (ancora a PRIMEIRA resposta seguinte; não é falado)."""
    changes = changed_traits(old, new)
    hows = []
    for t, _a, b in changes[:4]:
        if b <= 0:
            hows.append(_ZERO.get(t, f"sem {_label(t)}"))
        else:
            hows.append(_HIGH.get(t, _label(t)) + ("" if b >= 50 else " (com moderação)"))
    return "Entendido. Da próxima fala em diante: " + ("; ".join(hows) or dominant_traits(new)) + "."
