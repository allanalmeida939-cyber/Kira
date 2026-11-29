"""Notificações dos outros apps do celular (2026-11-10).

O app da Kira (NotificationListenerService) manda título e texto de cada notificação nova. Ficam SÓ na memória (as
últimas 200, nada em disco nem no log) para a Kira responder "o que chegou no celular?". Ela só fala sozinha quando
é algo importante: dinheiro (Pix, compra, fatura), entrega, código de segurança (sem dizer o código) e ligação perdida.
"""

from __future__ import annotations

import re
import time
import unicodedata
from collections import deque
from typing import Any

MAX_ITEMS = 200
ANNOUNCE_GAP_S = 300.0  # o mesmo app não é anunciado de novo em 5 min
SKIP_PACKAGES = ("com.kira.app", "com.whatsapp", "android", "com.android.systemui")  # WhatsApp a Kira já lê pela ponte

IMPORTANT = {
    "dinheiro": ("pix", "transferencia", "compra aprovada", "compra no", "voce recebeu", "recebeu r$", "fatura", "boleto",
                 "pagamento", "debito", "credito de", "saldo", "r$"),
    "entrega": ("saiu para entrega", "pedido", "entrega", "chegou", "entregue", "a caminho", "rastreio", "encomenda"),
    "seguranca": ("codigo", "código de verificacao", "senha", "acesso", "login", "token", "verificacao"),
    "ligacao": ("chamada perdida", "ligacao perdida", "missed call"),
}
BANK_HINT = ("nubank", "itau", "bradesco", "caixa", "bb.", "santander", "inter", "picpay", "mercadopago", "c6", "next", "pagbank")


def _fold(text: object) -> str:
    raw = unicodedata.normalize("NFKD", str(text or "").lower())
    return " ".join("".join(c for c in raw if not unicodedata.combining(c)).split())


def classify(item: dict[str, Any]) -> str:
    """'' = não importante; senão o tipo (dinheiro, entrega, seguranca, ligacao)."""
    text = _fold(f"{item.get('titulo')} {item.get('texto')}")
    pkg = _fold(item.get("pacote"))
    for kind, words in IMPORTANT.items():
        if any(word in text for word in words):
            if kind == "dinheiro" and "r$" in words and not any(w in text for w in words if w != "r$") and not any(b in pkg for b in BANK_HINT):
                continue  # "R$" solto em propaganda não conta
            return kind
    return ""


def spoken(item: dict[str, Any], kind: str) -> str:
    """Frase curta para a Kira falar no PC. Código de segurança nunca é lido em voz alta."""
    app = str(item.get("app") or "um app")[:30]
    title = str(item.get("titulo") or "")[:60]
    if kind == "seguranca":
        return f"Chegou um código de segurança no celular, do {app}."
    text = re.sub(r"\b\d{4,}\b", "…", str(item.get("texto") or ""))[:120]
    return f"No celular, {app}: {title}. {text}".strip()


class PhoneNotifications:
    def __init__(self, clock=time.time) -> None:
        self.items: deque[dict[str, Any]] = deque(maxlen=MAX_ITEMS)
        self._last_announce: dict[str, float] = {}
        self._clock = clock

    def add(self, payload: dict[str, Any]) -> str | None:
        """Guarda; devolve a frase para falar se for importante (e não repetida), senão None."""
        pkg = str(payload.get("pacote") or "")[:80]
        if not pkg or pkg in SKIP_PACKAGES:
            return None
        item = {"app": str(payload.get("app") or pkg)[:40], "pacote": pkg, "titulo": str(payload.get("titulo") or "")[:120],
                "texto": str(payload.get("texto") or "")[:400], "em": self._clock()}
        if not (item["titulo"] or item["texto"]):
            return None
        if self.items and all(self.items[-1][k] == item[k] for k in ("pacote", "titulo", "texto")):
            return None  # a mesma notificação atualizada
        kind = classify(item)
        item["tipo"] = kind
        self.items.append(item)
        if not kind:
            return None
        now = self._clock()
        if now - self._last_announce.get(pkg, 0.0) < ANNOUNCE_GAP_S:
            return None
        self._last_announce[pkg] = now
        return spoken(item, kind)

    def recent(self, filtro: str = "", limit: int = 10, only_important: bool = False) -> list[dict[str, Any]]:
        key = _fold(filtro)
        out = [i for i in reversed(self.items)
               if (not key or key in _fold(f"{i['app']} {i['titulo']} {i['texto']} {i['tipo']}")) and (not only_important or i["tipo"])]
        return [{**i, "minutos": int((self._clock() - i["em"]) // 60)} for i in out[: max(1, min(limit, 30))]]


__all__ = ["PhoneNotifications", "classify", "spoken"]
