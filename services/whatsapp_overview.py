"""Resumo do WhatsApp para a aba: conta, números de hoje, conversas recentes e contatos da Kira.

Só quem e quando: o texto das mensagens não sai daqui, e os números (da conta e dos contatos) vão mascarados.
"""

from __future__ import annotations

import re
import unicodedata
from datetime import datetime
from typing import Any

RECENT_LIMIT = 80
KEEP_DAYS = 7  # 2026-11-26: conversa guarda os últimos 7 dias, igual ao celular
MSGS_PER_CHAT = 400
CONTACTS_LIMIT = 60


def mask_phone(value: object) -> str:
    """5585912345678 -> "+55 85 9•••• ••78" (código do país e DDD, o resto escondido)."""
    digits = re.sub(r"\D", "", str(value or ""))
    if len(digits) < 8:
        return ""
    if digits.startswith("55") and len(digits) >= 12:
        return f"+55 {digits[2:4]} {digits[4]}•••• ••{digits[-2:]}"
    return f"+{digits[:2]} •••• ••{digits[-2:]}"


def account(me: object) -> dict[str, str]:
    """Nome do perfil quando ele diz algo; perfil "." ou vazio vira o número mascarado ("Conectado como ." antes)."""
    data = me if isinstance(me, dict) else {}
    name = " ".join(str(data.get("name") or "").split())[:40]
    label = name if re.search(r"\w", name) else mask_phone(data.get("phone"))
    return {"name": name, "label": label}


def _moment(value: object) -> datetime | None:
    try:
        moment = datetime.fromisoformat(str(value).replace("Z", "+00:00"))
    except ValueError:
        return None
    return moment.astimezone() if moment.tzinfo else moment.astimezone()


def _clean(value: object, limit: int) -> str:
    text = " ".join(str(value or "").split())
    # Old WhatsApp rows can contain UTF-8 decoded as Windows-1252. Repair only
    # when the result has fewer known mojibake markers, avoiding normal text changes.
    markers = ("Ã", "Â", "â€", "ðŸ")
    for _ in range(2):
        if not any(marker in text for marker in markers):
            break
        try:
            repaired = text.encode("cp1252").decode("utf-8")
        except (UnicodeEncodeError, UnicodeDecodeError):
            break
        score = sum(text.count(marker) for marker in markers)
        repaired_score = sum(repaired.count(marker) for marker in markers)
        if repaired_score >= score:
            break
        text = repaired
    return text[:limit]


def _fold_name(value: object) -> str:
    normalized = " ".join(str(value or "").split())
    return "".join(char for char in unicodedata.normalize("NFKD", normalized.casefold())
                   if not unicodedata.combining(char))


def _conversation_key(item: dict[str, Any], contacts: list) -> str:
    """Fold an old @lid chat into a PN only when one saved Kira contact explicitly matches its name and number."""
    jid = str(item.get("jid") or "")
    if not jid.endswith("@lid"):
        return jid or str(item.get("contact") or "")
    name = _fold_name(item.get("contact"))
    candidates: set[str] = set()
    for contact in contacts:
        if not isinstance(contact, dict):
            continue
        names = {_fold_name(contact.get(key)) for key in ("name", "whatsapp_name") if contact.get(key)}
        aliases = contact.get("aliases") or []
        if isinstance(aliases, list):
            names.update(_fold_name(alias) for alias in aliases if alias)
        if name not in names:
            continue
        phone = re.sub(r"\D", "", str(contact.get("number") or contact.get("phone") or ""))
        if len(phone) >= 8:
            candidates.add(f"{phone}@s.whatsapp.net")
    return next(iter(candidates)) if len(candidates) == 1 else jid


MEDIA_NAME = re.compile(r"^[A-Za-z0-9_-]{4,80}\.(jpg|ogg|mp4)$")


def media_ref(name: object) -> dict[str, str] | None:
    """Nome do arquivo baixado pela ponte -> tipo e rota local da mídia."""
    text = str(name or "")
    if not MEDIA_NAME.match(text):
        return None
    ext = text.rsplit(".", 1)[-1]
    kind = {"jpg": "foto", "ogg": "audio", "mp4": "video"}[ext]
    return {"tipo": kind, "url": f"/api/whatsapp/media/{text}"}


def _day_label(day, today) -> str:
    diff = (today - day).days
    if diff == 0:
        return "Hoje"
    if diff == 1:
        return "Ontem"
    return day.strftime("%d/%m")


def build_overview(status: dict[str, Any], messages: object, contacts: object, *, mode: str, now: datetime, full_contact: str = "", search_query: str = "") -> dict[str, Any]:
    today = now.astimezone().date()
    received = sent = 0
    chats_today: set[str] = set()
    by_contact: dict[str, dict[str, Any]] = {}
    for item in messages if isinstance(messages, list) else []:
        if not isinstance(item, dict):
            continue
        moment = _moment(item.get("timestamp"))
        if moment is None:
            continue
        key = _conversation_key(item, contacts if isinstance(contacts, list) else []) or str(item.get("contact") or "")
        jid = str(item.get("jid") or "")
        is_phone_identity = jid.endswith("@s.whatsapp.net") and key == jid
        from_me = bool(item.get("fromMe"))
        is_today = moment.date() == today
        if is_today:
            chats_today.add(key)
            sent += from_me
            received += not from_me
        if (today - moment.date()).days >= KEEP_DAYS:
            continue
        entry = by_contact.setdefault(key, {"contact": _clean(item.get("contact"), 40) or "Contato", "received_today": 0, "last": moment, "from_me": from_me, "msgs": [], "phone_label": False})
        if moment >= entry["last"]:
            entry["last"], entry["from_me"] = moment, from_me
            if is_phone_identity or not entry["phone_label"]:
                entry["contact"] = _clean(item.get("contact"), 40) or entry["contact"]
        if is_phone_identity:
            entry["phone_label"] = True
            entry["contact"] = _clean(item.get("contact"), 40) or entry["contact"]
        msg = {"_t": moment, "dia": _day_label(moment.date(), today), "hora": moment.strftime("%H:%M"), "eu": from_me, "texto": _clean(item.get("text"), 500) + (" 🗑️ (apagada pelo contato — cópia da Kira)" if item.get("deleted") else "")}
        media = media_ref(item.get("media"))
        if media:
            msg["midia"] = media  # foto normal ou áudio (visualização única nunca é baixada)
        entry["msgs"].append(msg)
        if is_today and not from_me:
            entry["received_today"] += 1
    ordered = sorted(by_contact.values(), key=lambda entry: entry["last"], reverse=True)
    recent = ordered[:RECENT_LIMIT]
    search_results = []
    query = _fold_name(search_query.strip())
    if query:
        for entry in ordered:
            for msg in sorted(entry["msgs"], key=lambda m: m["_t"], reverse=True):
                text = str(msg.get("texto") or "")
                if query in _fold_name(entry["contact"] + " " + text):
                    search_results.append({"contact": entry["contact"], "date": msg["dia"], "time": msg["hora"], "mine": msg["eu"], "text": text})
    people = [
        {"id": _clean(contact.get("id"), 40), "name": _clean(contact.get("name"), 30), "number": _clean(contact.get("number") or contact.get("phone"), 20), "phone_masked": mask_phone(contact.get("number") or contact.get("phone")), "whatsapp_name": _clean(contact.get("whatsapp_name"), 30)}
        for contact in (contacts if isinstance(contacts, list) else [])
        if isinstance(contact, dict) and contact.get("name")
    ]
    people.sort(key=lambda person: person["name"].lower())
    return {
        "connected": bool((status or {}).get("connected")),
        "account": account((status or {}).get("me")),
        "mode": str(mode or "assistant"),
        "today": {"received": received, "sent": sent, "chats": len(chats_today)},
        "recent": [
            {
                "contact": entry["contact"],
                "received_today": entry["received_today"],
                "last": entry["last"].strftime("%H:%M") if entry["last"].date() == today else entry["last"].strftime("%d/%m"),
                "from_me": entry["from_me"],
                "mensagens": [{k: v for k, v in m.items() if k != "_t"} for m in sorted(entry["msgs"], key=lambda m: m["_t"])[-(MSGS_PER_CHAT if full_contact and entry["contact"] == full_contact else 8):]],
            }
            for entry in recent
        ],
        **({"search_results": search_results[:100], "search_total": len(search_results)} if search_query.strip() else {}),
        "contacts": {"count": len(people), "items": people[:CONTACTS_LIMIT]},
    }


__all__ = ["MEDIA_NAME", "account", "build_overview", "mask_phone", "media_ref"]
