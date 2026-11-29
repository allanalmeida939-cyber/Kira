"""O que o usuário assiste na TV: série, aplicativo, temporada e episódio onde parou.

- Ele ensina por voz ("agora assisto Como Eu Conheci Sua Mãe no ZUXO") -> ferramenta tv_aprender (smart_home_tools).
- Toda vez que a Kira coloca a série (services/tv_agent.py), a visão da TV lê temporada/episódio na tela e atualiza aqui.
- "Kira, coloca minha série" usa a série atual, o app dela e o ponto onde parou; e a Kira comenta o progresso
  ("da última vez você estava no T7 E2").

Arquivo: configs/tv_watch_history.json
"""

from __future__ import annotations
from services.kira_user import kira_user_name  # instalador: nome escolhido pelo usuário

import json
import re
import threading
import time
import unicodedata
from pathlib import Path
from typing import Any

PATH = Path(__file__).resolve().parents[1] / "configs" / "tv_watch_history.json"
_LOCK = threading.Lock()
MY_SHOW = re.compile(r"\b(minha serie|minha série|a serie que eu (?:tava|estava) vendo|a série que eu (?:tava|estava) vendo|"
                     r"continua(?:r)? (?:a|minha) s[eé]rie|o que eu (?:tava|estava) assistindo|de onde parei|onde parei)\b", re.I)


def _key(text: object) -> str:
    folded = unicodedata.normalize("NFKD", str(text or "")).encode("ascii", "ignore").decode().lower()
    return re.sub(r"[^a-z0-9]+", " ", folded).strip()


def _load(path: Path = PATH) -> dict[str, Any]:
    try:
        data = json.loads(path.read_text(encoding="utf-8"))
        return data if isinstance(data, dict) else {}
    except (OSError, ValueError):
        return {}


def _save(data: dict[str, Any], path: Path = PATH) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    tmp = path.with_suffix(".tmp")
    tmp.write_text(json.dumps(data, ensure_ascii=False, indent=2), encoding="utf-8")
    tmp.replace(path)


def _int(value: object) -> int:
    try:
        return max(0, int(float(str(value).strip())))
    except (TypeError, ValueError):
        return 0


def current(path: Path = PATH) -> dict[str, Any] | None:
    data = _load(path)
    key = str(data.get("current") or "")
    item = (data.get("shows") or {}).get(key)
    return dict(item) if isinstance(item, dict) else None


def find(title: str, path: Path = PATH) -> dict[str, Any] | None:
    key = _key(title)
    if not key:
        return None
    shows = _load(path).get("shows") or {}
    if key in shows:
        return dict(shows[key])
    return next((dict(v) for k, v in shows.items() if key in k or k in key), None)


def remember(title: str = "", app: str = "", season: object = 0, episode: object = 0, *, source: str = "voz",
             path: Path = PATH) -> dict[str, Any]:
    """Grava/atualiza a série. Sem título, atualiza a série atual (ex.: só trocou o app). Devolve o item com 'antes'."""
    with _LOCK:
        data = _load(path)
        shows = data.setdefault("shows", {})
        key = _key(title) or str(data.get("current") or "")
        if not key:
            raise ValueError("qual série?")
        item = dict(shows.get(key) or {"titulo": str(title).strip() or key})
        before = {"temporada": item.get("temporada", 0), "episodio": item.get("episodio", 0), "app": item.get("app", "")}
        if str(title).strip():
            item["titulo"] = " ".join(str(title).split())[:80]
        if str(app).strip():
            item["app"] = " ".join(str(app).split())[:40]
        if _int(season):
            item["temporada"] = _int(season)
        if _int(episode):
            item["episodio"] = _int(episode)
        item["atualizado_em"] = time.strftime("%Y-%m-%d %H:%M")
        item["fonte"] = source
        shows[key] = item
        data["current"] = key
        _save(data, path)
    return {**item, "antes": before}


def goal_hint(goal: str, path: Path = PATH) -> tuple[str, dict[str, Any] | None]:
    """Completa o pedido da TV com a série atual/citada: (texto extra para o objetivo, item usado)."""
    item = None
    folded = _key(goal)
    for show in (_load(path).get("shows") or {}).values():
        if isinstance(show, dict) and _key(show.get("titulo")) and _key(show.get("titulo")) in folded:
            item = dict(show)
            break
    if item is None and MY_SHOW.search(str(goal or "")):
        item = current(path)
    if item is None:
        return "", None
    parts = [f"Série do {kira_user_name()}: {item.get('titulo')}"]
    if item.get("app"):
        parts.append(f"assiste no app {item['app']} (abra esse app)")
    if item.get("temporada") or item.get("episodio"):
        parts.append(f"parou na temporada {item.get('temporada') or '?'}, episódio {item.get('episodio') or '?'} — "
                     "continue de onde parou")
    return ". ".join(parts) + ".", item


def progress_comment(before: dict[str, Any] | None, after: dict[str, Any]) -> str:
    """Frase curta para a Kira comentar o progresso (vazia se não há o que dizer)."""
    season, episode = _int(after.get("temporada")), _int(after.get("episodio"))
    if not (season or episode):
        return ""
    if not before or not (_int(before.get("temporada")) or _int(before.get("episodio"))):
        return f"Anotei: você está na temporada {season or '?'}, episódio {episode or '?'}."
    b_season, b_episode = _int(before.get("temporada")), _int(before.get("episodio"))
    if (season, episode) == (b_season, b_episode):
        return f"É essa mesma: você parou na temporada {season}, episódio {episode}."
    if (season, episode) > (b_season, b_episode):
        jump = (season - b_season) * 20 + (episode - b_episode)
        extra = " Vixe, assistiu bastante, hein?" if jump >= 4 else ""
        return f"Da última vez você estava na temporada {b_season}, episódio {b_episode}; agora é o {episode} da {season}.{extra}"
    return f"Opa, voltou: antes estava na temporada {b_season}, episódio {b_episode}."


__all__ = ["current", "find", "remember", "goal_hint", "progress_comment", "MY_SHOW"]
