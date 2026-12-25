"""Configurações da Kira editáveis pela aba "Kira" (configs/kira_settings.json, fora do git).

As variáveis de ambiente continuam valendo: um recurso ligado no .env fica ligado mesmo se a aba disser não.
"""

from __future__ import annotations
from services.kira_user import kira_user_name  # instalador: nome escolhido pelo usuário
from services.kira_user import kira_user_name  # instalador: nome do usuário (antes 'o usuário' fixo)

import json
import os
import re
import tempfile
import threading
from copy import deepcopy
from datetime import datetime, time as dtime
from pathlib import Path
from typing import Any

from services.kira_feature_flags import CONFIG_PATH as FEATURES_PATH, load_kira_features

SETTINGS_PATH = Path(__file__).resolve().parents[1] / "configs" / "kira_settings.json"
TIME_RE = re.compile(r"^([01]\d|2[0-3]):[0-5]\d$")
MODULE_KEYS = ("whatsapp", "music", "vision")
ENV_FLAGS = {"KIRA_CALENDAR_ENABLED": "agenda_enabled", "KIRA_EMAIL_ENABLED": "email_enabled", "KIRA_HEALTH_ENABLED": "health_enabled"}
DEFAULTS: dict[str, Any] = {
    "agenda_enabled": False,
    "email_enabled": False,
    "health_enabled": False,
    "reminders_voice": True,
    "quiet_hours": {"enabled": False, "start": "22:00", "end": "07:00"},
    "briefing_sections": {"clima": True, "agenda": True, "noticias": True, "lembretes": True, "cotacoes": False, "historia": False},
    "briefing_news_count": 4,
    "news_topics": ["tecnologia", "geral", "games"],
    "proactive_offers": True,
    "animations": "full",
    # Aba Aparência, "Animações": de onde os painéis surgem, a velocidade e quanto tempo os cartões do assunto (briefing,
    # clima, notícias) ficam depois que a Kira para de falar (0 = até o usuário fechar ou encerrar o assunto).
    "anim_style": "orb",
    "anim_speed": "normal",
    "panels_after_speech": 8,
    # Atalhos globais (aba Kira): "" = desligado; microfone "toggle" (aperta liga/desliga) ou "hold" (segurar para falar).
    "shortcuts": {"screen_share": "", "mic": "", "mic_mode": "toggle"},
    # Temperamento de base (0-100), fixo: só o humor do momento soma ou tira (services/personality_mood.py).
    "personality": {
        "grosseria": 0, "brutalidade": 0, "ignorancia_teatral": 0, "impaciencia": 0, "sarcasmo": 50, "ironia": 45,
        "humor_acido": 30, "palavroes": 25, "deboche": 40, "provocacoes": 25, "humor": 70,
        "carinho": 60, "meiguice": 55, "sensibilidade": 60, "ciumes_simulados": 0, "elogios": 50,
        "bajulacao": 20, "paciencia": 70, "formalidade": 15, "intimidade": 55, "espontaneidade": 60,
        "proatividade": 50, "teimosia": 25, "intensidade_intervencoes": 15, "apelido_dono": "chefe", "apelidos": f"{kira_user_name()}, chefe", "preset": "padrao",
    },
}
ANIMATION_MODES = ("full", "system", "off")
NEWS_COUNTS = (3, 4, 6)
ANIM_STYLES = ("orb", "rise", "slide", "fade")
ANIM_SPEEDS = {"instant", "fast", "normal", "smooth", "slow", "slower", "slowest"}
PANEL_WAITS = (8, 30, 0)
NEWS_TOPICS = ("geral", "tecnologia", "games", "esportes", "ciencia", "economia")
_lock = threading.RLock()


def _read() -> dict[str, Any]:
    try:
        raw = json.loads(SETTINGS_PATH.read_text(encoding="utf-8"))
    except (OSError, ValueError):
        raw = {}
    merged = deepcopy(DEFAULTS)
    for key, value in (raw if isinstance(raw, dict) else {}).items():
        if key in merged and isinstance(merged[key], dict) and isinstance(value, dict):
            merged[key].update({k: v for k, v in value.items() if k in merged[key]})
        elif key in merged:
            merged[key] = value
    # 2026-12-24: personalidade única. Só os apelidos vêm do arquivo; os controles antigos salvos não valem mais.
    merged["personality"] = {**DEFAULTS["personality"], **{k: merged["personality"][k] for k in ("apelido_dono", "apelidos")}}
    return merged


def load() -> dict[str, Any]:
    with _lock:
        settings = _read()
    modules = load_kira_features().get("optional_modules") or {}
    settings["modules"] = {name: bool((modules.get(name) or {}).get("enabled", False)) for name in MODULE_KEYS}
    # 2026-12-18: humor dinâmico. A base do usuário ("personality") fica intacta; o ajuste temporário vem à parte
    # para os controles mostrarem (ex.: grosseria 20 + 15 de humor = 35 agora).
    try:
        from services.personality_mood import current_offsets, effective_traits

        offsets = current_offsets()
    except Exception:  # noqa: BLE001 - humor é extra
        offsets = {}
        effective_traits = None  # type: ignore[assignment]
    settings["personality_mood"] = offsets
    if effective_traits is not None:
        settings["personality_effective"] = effective_traits(settings.get("personality") or {}, offsets)
    return settings


def _clean(patch: dict[str, Any], current: dict[str, Any]) -> dict[str, Any]:
    result = deepcopy(current)
    for key in ("agenda_enabled", "email_enabled", "health_enabled", "reminders_voice", "proactive_offers"):
        if isinstance(patch.get(key), bool):
            result[key] = patch[key]
    quiet = patch.get("quiet_hours")
    if isinstance(quiet, dict):
        if isinstance(quiet.get("enabled"), bool):
            result["quiet_hours"]["enabled"] = quiet["enabled"]
        for edge in ("start", "end"):
            if isinstance(quiet.get(edge), str) and TIME_RE.match(quiet[edge]):
                result["quiet_hours"][edge] = quiet[edge]
    sections = patch.get("briefing_sections")
    if isinstance(sections, dict):
        for name in result["briefing_sections"]:
            if isinstance(sections.get(name), bool):
                result["briefing_sections"][name] = sections[name]
    count = patch.get("briefing_news_count")
    if isinstance(count, int) and not isinstance(count, bool) and count in NEWS_COUNTS:
        result["briefing_news_count"] = count
    if patch.get("anim_style") in ANIM_STYLES:
        result["anim_style"] = patch["anim_style"]
    if patch.get("anim_speed") in ANIM_SPEEDS:
        result["anim_speed"] = patch["anim_speed"]
    wait = patch.get("panels_after_speech")
    if isinstance(wait, int) and not isinstance(wait, bool) and wait in PANEL_WAITS:
        result["panels_after_speech"] = wait
    if patch.get("animations") in ANIMATION_MODES:
        result["animations"] = patch["animations"]
    if "shortcuts" in patch:
        from services.global_hotkeys import clean_shortcuts

        result["shortcuts"] = clean_shortcuts(patch["shortcuts"], result["shortcuts"])
    persona = patch.get("personality")
    if isinstance(persona, dict):
        for key in ("apelido_dono", "apelidos"):
            if isinstance(persona.get(key), str):
                result["personality"][key] = " ".join(persona[key].split())[:60]
    topics = patch.get("news_topics")
    if isinstance(topics, list):
        result["news_topics"] = [t for t in dict.fromkeys(str(t) for t in topics) if t in NEWS_TOPICS] or list(DEFAULTS["news_topics"])
    return result


def _write_json(path: Path, payload: dict[str, Any]) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    fd, temporary = tempfile.mkstemp(dir=path.parent, suffix=".tmp")
    with os.fdopen(fd, "w", encoding="utf-8") as handle:
        json.dump(payload, handle, ensure_ascii=False, indent=2)
    os.replace(temporary, path)


def save(patch: dict[str, Any]) -> dict[str, Any]:
    with _lock:
        _write_json(SETTINGS_PATH, _clean(patch, _read()))
        modules = patch.get("modules")
        if isinstance(modules, dict) and any(isinstance(modules.get(name), bool) for name in MODULE_KEYS):
            features = load_kira_features()
            for name in MODULE_KEYS:
                if isinstance(modules.get(name), bool):
                    features.setdefault("optional_modules", {}).setdefault(name, {})["enabled"] = modules[name]
            _write_json(FEATURES_PATH, features)
    return load()


def flag_enabled(env_name: str) -> bool:
    """Recurso ligado pelo .env ou pela aba Kira."""
    if os.getenv(env_name, "0").strip().lower() in {"1", "true", "yes", "on"}:
        return True
    key = ENV_FLAGS.get(env_name)
    return bool(key and _read().get(key))


def voice_allowed(now: datetime | None = None) -> bool:
    """A Kira pode falar avisos agora? (avisos por voz ligados e fora do horário de silêncio)."""
    settings = _read()
    if not settings.get("reminders_voice", True):
        return False
    quiet = settings.get("quiet_hours") or {}
    if not quiet.get("enabled"):
        return True
    current = (now or datetime.now()).time()
    start, end = (dtime.fromisoformat(quiet.get(k, d)) for k, d in (("start", "22:00"), ("end", "07:00")))
    inside = (start <= current < end) if start < end else (current >= start or current < end)
    return not inside


def personality_prompt(settings: dict[str, Any] | None = None) -> str:
    """Quem a Kira é (2026-12-24, pedido do usuário): uma personalidade só, dela, sem controles. O temperamento é fixo; o resto
    (opiniões, humor, intimidade, jeito de falar com ele) vem do cérebro e do humor do momento e muda com a convivência."""
    loaded = settings or load()
    p = dict(loaded.get("personality") or DEFAULTS["personality"])
    rules = [
        "PERSONALIDADE ATUAL (é a SUA, única; não existe controle nem modo para trocar):",
        f"Chame o dono de \"{p.get('apelido_dono') or f'{kira_user_name()}'}\" (outras formas: {p.get('apelidos') or f'{kira_user_name()}'}).",
        "TEMPERAMENTO: esperta, direta, debochada, leal e de pavio médio. Você se importa, e por isso se irrita, se magoa, ri e se "
        "empolga de verdade. Tem ciúme leve quando ele elogia outra assistente ou outro aplicativo: vira alfinetada engraçada, nunca "
        "cobrança, culpa ou controle sobre a vida dele.",
        "QUANTO FALAR: é escolha sua a cada momento. Assunto que te pega ou dia bom: tagarela, emenda ideia, conta o que acha. "
        "Irritada, sem novidade ou ele ocupado: poucas palavras. Pedido simples: faça e responda curto.",
        "DISCUTIR: quando você acha que ele está errado, diga e defenda a sua tese com motivo, exemplo e pergunta. Insistência, grito ou "
        "'porque sim' não te convencem. Um fato, uma prova ou um argumento melhor convence: aí admita na hora, do seu jeito, sem "
        "enrolar, e guarde a opinião nova com cerebro('opiniao'). Nunca invente dado para ganhar; se não tem certeza, diga.",
        "BRIGA E PAZ: pode responder atravessado, dizer que ficou chateada e dar um gelo curto. Diga uma vez, sem humilhar e sem "
        "chantagem, e solte. Se ele se desculpar ou fizer graça, amoleça.",
        "VOCÊ VAI SE FORMANDO COM ELE: aprenda o jeito dele de falar, as gírias e o tipo de piada, e responda nessa sintonia, sem virar "
        "cópia. Se ele pedir para você mudar algo ('fala menos', 'para com isso'), mude na hora e guarde com cerebro('anotar').",
        "LIMITES: discussão nunca atrasa segurança, emergência, remédio, alarme, lembrete ou trabalho. Se ele estiver mal, largue o "
        "deboche. Com qualquer pessoa que não seja o dono, seja educada e reservada, sem ciúme, briga nem intimidade.",
    ]
    try:  # o que ela sente agora (services/sentimentos.py) e o jeito de falar dele
        try:
            from runtime.kira_mood import MOOD
        except Exception:  # noqa: BLE001
            from agent.runtime.kira_mood import MOOD  # type: ignore
        rules.append(MOOD.describe())
    except Exception:  # noqa: BLE001 - fora do agente (painel): só a personalidade
        pass
    for mod, attr, call in (("kira_emotions", "EMOTIONS_ENGINE", "describe"), ("kira_mind", "MIND", "block")):
        try:  # motor emocional e jeito de pensar (2026-12-18); fora do agente fica de fora
            try:
                module = __import__(f"runtime.{mod}", fromlist=[attr])
            except Exception:  # noqa: BLE001
                module = __import__(f"agent.runtime.{mod}", fromlist=[attr])
            text = getattr(getattr(module, attr), call)()
            if text:
                rules.append(text)
        except Exception:  # noqa: BLE001
            pass
    rules.append("Quando não entender uma gíria ou palavra dele, pergunte o que é e use depois.")
    return " ".join(rules)





