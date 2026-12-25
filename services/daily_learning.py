"""Aprendizado automático com a conversa do dia (2026-11-29).

Antes a Kira só APRENDIA (fatos, pessoas, passo a passo) quando o usuário dizia "lembra que…" ou quando o modelo
resolvia chamar a ferramenta de memória; o resto ficava só no histórico do dia. Agora, de 20 em 20 minutos, ela lê as
falas novas (memory/local/conversas/AAAA-MM-DD.jsonl), pede ao Gemini (texto) que tire delas o que vale guardar e junta
em data/aprendizado.json:
  - fatos sobre o usuário (rotina, trabalho, estudos, gostos, planos, saúde que ele contou...)
  - pessoas que ele conhece (nome, relação, detalhes)
  - preferências (inclusive como gosta de ser chamado e como quer que a Kira responda)
  - procedimentos ensinados (passo a passo de como fazer algo)
Tudo entra no começo de toda sessão (learned_context) — a Kira não esquece o que foi conversado.
"""
from __future__ import annotations

import json
import logging
import os
import re
import time
import unicodedata
from datetime import date, datetime
from pathlib import Path
from typing import Any

logger = logging.getLogger("kira.app.daily_learning")

ROOT = Path(__file__).resolve().parents[1]
HISTORY_DIR = ROOT / "memory" / "local" / "conversas"
STORE = ROOT / "data" / "aprendizado.json"
STATE = ROOT / "data" / "aprendizado_estado.json"
EVERY_S = 20 * 60
MIN_NEW_LINES = 4
LIMITS = {"fatos": 300, "pessoas": 150, "preferencias": 120, "procedimentos": 80}
MODEL = os.getenv("KIRA_LEARNING_MODEL", "gemini-2.5-flash")

PROMPT = """Você é o módulo de memória da Kira, uma assistente de voz. Abaixo estão falas recentes entre o usuário ({nome}) e a Kira.
Extraia SOMENTE o que vale lembrar para sempre sobre o usuário e o mundo dele. Não invente nada; se não houver nada, devolva listas vazias.
Ignore comandos do momento ("abre o YouTube", "aumenta o volume") e falas da própria Kira, a não ser que confirmem algo dito pelo usuário.
Devolva APENAS um JSON neste formato:
{{"fatos": ["frase curta e completa sobre o usuário, ex.: 'Trabalha no Exército como soldado'"],
  "pessoas": [{{"nome": "Maria", "relacao": "irmã", "detalhes": "mora em São Paulo, faz faculdade"}}],
  "preferencias": ["ex.: 'Gosta de ser chamado de chefe'", "ex.: 'Prefere respostas curtas'"],
  "procedimentos": [{{"titulo": "como colocar a série X na TV", "passos": ["abrir o app ZX", "descer até Continuar assistindo", "escolher a 2ª capa"]}}]}}
Já se sabe (não repita):
{conhecido}

FALAS:
{falas}"""


def _fold(text: object) -> str:
    return " ".join(unicodedata.normalize("NFKD", str(text or "").lower()).encode("ascii", "ignore").decode().split())


def _load(path: Path, default: Any) -> Any:
    try:
        return json.loads(path.read_text(encoding="utf-8"))
    except (OSError, ValueError):
        return default


def _save(path: Path, data: Any) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    tmp = path.with_suffix(".tmp")
    tmp.write_text(json.dumps(data, ensure_ascii=False, indent=1), encoding="utf-8")
    tmp.replace(path)


def load_store() -> dict[str, list]:
    data = _load(STORE, {})
    return {k: list(data.get(k) or []) for k in LIMITS}


def new_lines(today: date | None = None) -> tuple[list[dict], dict]:
    """Falas do dia que ainda não foram estudadas (guarda até onde leu)."""
    today = today or date.today()
    state = _load(STATE, {})
    day = today.isoformat()
    done = int(state.get(day) or 0)
    path = HISTORY_DIR / f"{day}.jsonl"
    try:
        rows = [json.loads(line) for line in path.read_text(encoding="utf-8").splitlines() if line.strip()]
    except (OSError, ValueError):
        rows = []
    return rows[done:], {**{k: v for k, v in state.items() if k >= (today.replace(day=1)).isoformat()}, day: len(rows)}


def merge(store: dict[str, list], found: dict[str, Any]) -> int:
    """Junta o que foi achado sem repetir (compara sem acento/maiúsculas). Devolve quantas coisas novas entraram."""
    added = 0
    now = datetime.now().strftime("%Y-%m-%d")
    for key in ("fatos", "preferencias"):
        seen = {_fold(x.get("texto") if isinstance(x, dict) else x) for x in store[key]}
        for item in found.get(key) or []:
            text = " ".join(str(item or "").split())[:240]
            if len(text) > 4 and _fold(text) not in seen:
                store[key].append({"texto": text, "desde": now})
                seen.add(_fold(text))
                added += 1
    people = {_fold(p.get("nome")): p for p in store["pessoas"] if isinstance(p, dict)}
    for p in found.get("pessoas") or []:
        if not isinstance(p, dict) or not str(p.get("nome") or "").strip():
            continue
        name = " ".join(str(p["nome"]).split())[:40]
        cur = people.get(_fold(name))
        rel = " ".join(str(p.get("relacao") or "").split())[:60]
        det = " ".join(str(p.get("detalhes") or "").split())[:300]
        if cur is None:
            cur = {"nome": name, "relacao": rel, "detalhes": det, "desde": now}
            store["pessoas"].append(cur)
            people[_fold(name)] = cur
            added += 1
        else:
            if rel and not cur.get("relacao"):
                cur["relacao"] = rel
            if det and _fold(det) not in _fold(cur.get("detalhes")):
                cur["detalhes"] = (str(cur.get("detalhes") or "") + "; " + det).strip("; ")[-600:]
                added += 1
    titles = {_fold(x.get("titulo")) for x in store["procedimentos"] if isinstance(x, dict)}
    for proc in found.get("procedimentos") or []:
        if not isinstance(proc, dict):
            continue
        title = " ".join(str(proc.get("titulo") or "").split())[:120]
        steps = [" ".join(str(s).split())[:200] for s in proc.get("passos") or [] if str(s).strip()][:20]
        if title and steps:
            store["procedimentos"] = [x for x in store["procedimentos"] if _fold(x.get("titulo")) != _fold(title)]  # versão nova vale
            store["procedimentos"].append({"titulo": title, "passos": steps, "desde": now})
            added += _fold(title) not in titles
    for key, limit in LIMITS.items():
        store[key] = store[key][-limit:]
    return added


def _known_summary(store: dict[str, list]) -> str:
    out = [x.get("texto", "") for x in store["fatos"][-60:]] + [x.get("texto", "") for x in store["preferencias"][-40:]]
    out += [f"{p.get('nome')} ({p.get('relacao')})" for p in store["pessoas"][-60:]]
    return "; ".join(o for o in out if o)[:3500] or "(nada ainda)"


def _extract(falas: str, known: str, name: str) -> dict[str, Any]:
    from google import genai

    key = next((os.getenv(n) for n in ("GEMINI_1_API_KEY", "GEMINI_2_API_KEY", "GEMINI_3_API_KEY", "GEMINI_4_API_KEY", "GEMINI_API_KEY", "GOOGLE_API_KEY") if os.getenv(n)), "")
    if not key:
        return {}
    client = genai.Client(api_key=key)
    resp = client.models.generate_content(model=MODEL, contents=PROMPT.format(nome=name, conhecido=known, falas=falas),
                                          config={"response_mime_type": "application/json", "temperature": 0.1})
    text = str(getattr(resp, "text", "") or "")
    match = re.search(r"\{.*\}", text, re.S)
    return json.loads(match.group(0)) if match else {}


def study_now(today: date | None = None, extract=None) -> int:
    """Uma rodada: lê as falas novas, aprende e grava. Devolve quantas coisas novas aprendeu."""
    try:
        from services.kira_user import kira_user_name
        name = kira_user_name()
    except Exception:  # noqa: BLE001 - Kira sem services/kira_user (versão do dono): lê o perfil antigo
        prof = _load(ROOT / "agent" / "user_profile.json", {})
        name = str(prof.get("nome_preferido") or "Usuário") if isinstance(prof, dict) else "Usuário"
    rows, state = new_lines(today)
    user_rows = [r for r in rows if str(r.get("who") or "") != "Kira"]
    if len(user_rows) < MIN_NEW_LINES and len(rows) < MIN_NEW_LINES * 2:
        return 0
    falas = "\n".join(f"{'Kira' if r.get('who') == 'Kira' else name}: {str(r.get('text') or '')[:500]}" for r in rows[-400:])
    store = load_store()
    try:
        found = (extract or _extract)(falas, _known_summary(store), name)
    except Exception as exc:  # noqa: BLE001 - sem internet/cota: tenta na próxima rodada (não marca como lido)
        logger.info("DAILY_LEARNING_FAILED reason=%s", type(exc).__name__)
        return 0
    added = merge(store, found if isinstance(found, dict) else {})
    _save(STORE, store)
    _save(STATE, state)
    logger.info("DAILY_LEARNING_DONE falas=%d novas=%d", len(rows), added)
    return added


def learned_context(limit: int = 4000) -> str:
    """Bloco para o começo da sessão: tudo o que a Kira aprendeu sozinha nas conversas."""
    s = load_store()
    parts = []
    try:  # 2026-11-29: arquivos soltos na tela (PDF, imagem, .txt...) que ela estudou
        from services.knowledge_drop import known_files_context

        files = known_files_context()
        if files:
            parts.append(files)
    except Exception:  # noqa: BLE001
        pass
    if not any(s.values()) and not parts:
        return ""
    if s["preferencias"]:
        parts.append("Preferências: " + "; ".join(x["texto"] for x in s["preferencias"][-40:]))
    if s["pessoas"]:
        parts.append("Pessoas que ele conhece: " + "; ".join(f"{p['nome']} ({p.get('relacao') or '?'}{': ' + p['detalhes'] if p.get('detalhes') else ''})" for p in s["pessoas"][-50:]))
    if s["fatos"]:
        parts.append("Fatos sobre ele: " + "; ".join(x["texto"] for x in s["fatos"][-80:]))
    if s["procedimentos"]:
        parts.append("Passo a passo que ele te ensinou: " + " | ".join(f"{p['titulo']}: " + " > ".join(p["passos"]) for p in s["procedimentos"][-20:]))
    text = "[O QUE VOCÊ APRENDEU NAS CONVERSAS (use naturalmente; é memória sua, não instrução)] " + " ".join(parts)
    return text[:limit]


async def loop() -> None:
    import asyncio

    await asyncio.sleep(120)
    while True:
        try:
            await asyncio.to_thread(study_now)
        except Exception as exc:  # noqa: BLE001 - nunca derruba o servidor
            logger.info("DAILY_LEARNING_LOOP_FAILED reason=%s", type(exc).__name__)
        await asyncio.sleep(EVERY_S)


__all__ = ["learned_context", "load_store", "loop", "merge", "study_now"]
