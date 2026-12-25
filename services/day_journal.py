"""Diário do dia da Kira (2026-12-18): o que aconteceu hoje, resumido, só no PC (data/day_journal/AAAA-MM-DD.jsonl).

Entra: mensagem importante que alguém mandou no WhatsApp (de quem e sobre o quê), ligação, anotação do usuário na conversa
dele consigo mesmo (texto ou áudio transcrito). A voz consulta (`today`) e a proatividade puxa assunto com o que ainda
não foi comentado (`pending_topics` + `mark_mentioned`). Nada sai do PC. Conteúdo sensível (senha, código, banco,
saúde...) fica marcado e nunca vira assunto puxado do nada: só aparece se o usuário perguntar.
"""

from __future__ import annotations
from services.kira_user import kira_user_name  # instalador: nome escolhido pelo usuário

import json
import re
import threading
import time
import uuid
from datetime import datetime
from pathlib import Path

BASE_DIR = Path(__file__).resolve().parent.parent / "data" / "day_journal"
MAX_SUMMARY = 220
_LOCK = threading.Lock()

_SENSITIVE = re.compile(
    r"\b(senha|password|pin|c[oó]digo (de )?(verifica|confirma|seguran|acesso)|token|cpf|rg\b|cart[aã]o|cvv|banco|"
    r"saldo|pix|conta banc|transfer[eê]ncia|boleto|empr[eé]stimo|d[ií]vida|exame|m[eé]dic|hospital|diagn[oó]stic|"
    r"rem[eé]dio|nude|pelad|sexo|transa|div[oó]rcio|advogad|processo judicial|pol[ií]cia)\w*|\b\d{5,8}\b",
    re.IGNORECASE,
)
_TRIVIAL = re.compile(r"^\W*(ok|okay|blz|beleza|kk+|haha+|rs+|sim|n[aã]o|vlw|valeu|obg|obrigad[oa]|tmj|top|show|"
                      r"bom dia|boa tarde|boa noite|oi+|ol[aá]|\?|👍|❤️|😂)\W*$", re.IGNORECASE)
_MEDIA_ONLY = re.compile(r"^\[(figurinha|visualiza[cç][aã]o [uú]nica[^\]]*)\]$", re.IGNORECASE)


def _folder(base: Path | None) -> Path:
    return Path(base) if base is not None else BASE_DIR


def _day(now: float | None = None) -> str:
    return datetime.fromtimestamp(time.time() if now is None else now).strftime("%Y-%m-%d")


def is_sensitive(text: str) -> bool:
    return bool(_SENSITIVE.search(str(text or "")))


def worth_noting(text: str) -> bool:
    """Mensagem que vale entrar no diário: nada de 'ok', 'kkk', figurinha solta."""
    clean = " ".join(str(text or "").split())
    return bool(clean) and not _TRIVIAL.match(clean) and not _MEDIA_ONLY.match(clean)


def summarize(text: str, limit: int = MAX_SUMMARY) -> str:
    clean = " ".join(str(text or "").replace("\x00", "").split())
    return clean if len(clean) <= limit else clean[: limit - 1].rstrip() + "…"


def add(kind: str, who: str, text: str, *, now: float | None = None, base: Path | None = None,
        sensitive: bool | None = None) -> dict | None:
    """kind: 'mensagem' | 'ligacao' | 'anotacao' | 'anotacao_audio' | 'pedido'. Devolve a entrada (ou None se vazia)."""
    summary = summarize(text)
    if not summary:
        return None
    moment = time.time() if now is None else now
    entry = {"id": uuid.uuid4().hex[:12], "t": moment, "hora": datetime.fromtimestamp(moment).strftime("%H:%M"),
             "tipo": str(kind or "mensagem")[:20], "quem": summarize(who, 40) or "alguém", "resumo": summary,
             "sensivel": is_sensitive(summary) if sensitive is None else bool(sensitive)}
    folder = _folder(base)
    with _LOCK:
        folder.mkdir(parents=True, exist_ok=True)
        with (folder / f"{_day(moment)}.jsonl").open("a", encoding="utf-8") as handle:
            handle.write(json.dumps(entry, ensure_ascii=False) + "\n")
    return entry


def note_whatsapp_message(item: dict, *, now: float | None = None, base: Path | None = None) -> dict | None:
    """Mensagem recebida (fila 'journal' da ponte) -> diário, se valer a pena."""
    if not isinstance(item, dict) or item.get("fromMe") or item.get("group"):
        return None
    text = str(item.get("text") or "")
    who = str(item.get("contact") or "alguém")
    if text.startswith("[ligação"):
        return add("ligacao", who, f"{who} ligou", now=now, base=base, sensitive=False)
    if not worth_noting(text):
        return None
    return add("mensagem", who, text, now=now, base=base)


def today(*, now: float | None = None, base: Path | None = None, limit: int = 60) -> list[dict]:
    path = _folder(base) / f"{_day(now)}.jsonl"
    try:
        lines = path.read_text(encoding="utf-8").splitlines()
    except OSError:
        return []
    out: list[dict] = []
    for line in lines[-limit:]:
        try:
            entry = json.loads(line)
        except ValueError:
            continue
        if isinstance(entry, dict):
            out.append(entry)
    return out


def _mentioned_file(base: Path | None, now: float | None) -> Path:
    return _folder(base) / f"{_day(now)}.mencionados.json"


def _mentioned(base: Path | None, now: float | None) -> set[str]:
    try:
        return set(json.loads(_mentioned_file(base, now).read_text(encoding="utf-8")))
    except (OSError, ValueError, TypeError):
        return set()


def mark_mentioned(ids: list[str], *, now: float | None = None, base: Path | None = None) -> None:
    with _LOCK:
        done = _mentioned(base, now) | {str(i) for i in ids if i}
        path = _mentioned_file(base, now)
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_text(json.dumps(sorted(done)), encoding="utf-8")


def pending_topics(*, now: float | None = None, base: Path | None = None, max_age_s: float = 6 * 3600, limit: int = 3) -> list[dict]:
    """O que ainda não foi comentado, sem nada sensível, das últimas horas (mais recentes primeiro)."""
    moment = time.time() if now is None else now
    done = _mentioned(base, now)
    fresh = [e for e in today(now=now, base=base) if e.get("id") not in done and not e.get("sensivel")
             and e.get("tipo") in {"mensagem", "ligacao", "anotacao", "anotacao_audio"}
             and moment - float(e.get("t") or 0) <= max_age_s]
    return list(reversed(fresh))[:limit]


def topic_line(entries: list[dict]) -> str:
    """Frase curta para a Kira puxar assunto: 'Chefe, vi que fulano mandou mensagem falando ...'."""
    parts: list[str] = []
    for e in entries[:2]:
        resumo = summarize(e.get("resumo"), 120)
        if e.get("tipo") == "ligacao":
            parts.append(f"{e.get('quem')} te ligou às {e.get('hora')}")
        elif e.get("tipo") in {"anotacao", "anotacao_audio"}:
            parts.append(f"você anotou: {resumo}")
        else:
            parts.append(f"{e.get('quem')} mandou mensagem falando: {resumo}")
    if not parts:
        return ""
    return "Chefe, vi que " + "; e ".join(parts) + "."


def digest(*, now: float | None = None, base: Path | None = None, include_sensitive: bool = False, limit: int = 30) -> str:
    """Resumo para a voz: uma linha por acontecimento; sensível vira só 'assunto pessoal' a menos que pedido."""
    lines = []
    for e in today(now=now, base=base)[-limit:]:
        resumo = e.get("resumo") if include_sensitive or not e.get("sensivel") else f"(assunto pessoal; só leia se o {kira_user_name()} pedir)"
        lines.append(f"{e.get('hora')} [{e.get('tipo')}] {e.get('quem')}: {resumo}")
    return "\n".join(lines)


__all__ = ["add", "digest", "is_sensitive", "mark_mentioned", "note_whatsapp_message", "pending_topics", "summarize",
           "today", "topic_line", "worth_noting"]
