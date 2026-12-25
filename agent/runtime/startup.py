from __future__ import annotations

import json
import random
from dataclasses import dataclass
from datetime import datetime, timedelta
from pathlib import Path

from time_utils import ensure_brasilia, now_brasilia


@dataclass(frozen=True)
class StartupGreeting:
    period_label: str
    message: str


WEEKDAYS_PT = ("segunda-feira", "terça-feira", "quarta-feira", "quinta-feira", "sexta-feira", "sábado", "domingo")
LAST_CONTACT_FILE = Path(__file__).resolve().parents[2] / "configs" / "last_contact.json"


def day_period(hour: int) -> str:
    if hour < 5:
        return "madrugada"
    if hour < 12:
        return "manhã"
    if hour < 18:
        return "tarde"
    return "noite"


def _elapsed_text(delta_seconds: float) -> str:
    minutes = int(delta_seconds // 60)
    if minutes < 60:
        return f"{max(minutes, 1)} minuto(s)"
    if minutes < 48 * 60:
        return f"{minutes // 60} hora(s)"
    return f"{minutes // (24 * 60)} dia(s)"


def build_greeting_context(*, now: datetime | None = None, last_contact: datetime | None = None) -> str:
    """Contexto de horario e intervalo para uma saudacao com tom natural, sem suposicoes."""
    current = ensure_brasilia(now) or now_brasilia()
    period = day_period(current.hour)
    lines = [
        f"CONTEXTO DE TEMPO (horario local): agora sao {current:%H:%M} de {WEEKDAYS_PT[current.weekday()]}, per\u00edodo: {period}.",
        f"Cumprimente pelo periodo ({period}); nunca diga 'bom dia' fora da manh\u00e3; de madrugada prefira 'oi' ou 'boa madrugada'.",
    ]
    previous = ensure_brasilia(last_contact) if last_contact else None
    if previous and (current - previous) >= timedelta(minutes=5):
        elapsed = (current - previous).total_seconds()
        lines.append(f"O ultimo contato conhecido foi h\u00e1 cerca de {_elapsed_text(elapsed)}.")
        if elapsed >= 2 * 24 * 3600:
            lines.append(
                "Faz pelo menos dois dias desde o ultimo contato. Reconheca o intervalo de modo leve. "
                "Use um assunto anterior somente se a memoria fornecida trouxer um detalhe concreto e claramente relevante; "
                "se nao souber como foram esses dias, nao suponha trabalho, escola, compromissos ou motivos."
            )
        else:
            lines.append("O intervalo foi menor que dois dias; nao dramatize nem trate como se ele tivesse sumido por dias.")
    else:
        lines.append("Nao ha um intervalo longo confirmado; nao finja que ele esteve ausente por muito tempo.")
    lines.append(
        "Faca uma saudacao curta e pessoal, nao uma frase pronta. Retome um assunto real se estiver disponivel; "
        "se nao houver contexto util, diga algo simples ou pergunte como ele esta somente se soar natural. "
        "Nao force uma pergunta, curiosidade ou fato interessante no final."
    )
    return " ".join(lines)


def load_last_contact(path: Path = LAST_CONTACT_FILE) -> datetime | None:
    try:
        return ensure_brasilia(datetime.fromisoformat(json.loads(path.read_text(encoding="utf-8"))["at"]))
    except (OSError, ValueError, KeyError, TypeError):
        return None


def save_last_contact(now: datetime | None = None, path: Path = LAST_CONTACT_FILE) -> None:
    current = ensure_brasilia(now) or now_brasilia()
    try:
        path.write_text(json.dumps({"at": current.isoformat()}), encoding="utf-8")
    except OSError:
        return


def build_startup_greeting(
    *,
    user_name: str,
    now: datetime | None = None,
) -> StartupGreeting:
    current_time = ensure_brasilia(now) or now_brasilia()
    hour = current_time.hour
    clean_name = str(user_name or "").strip() or "Usuário"

    if hour < 5:
        period_label = "Oi"
        options = (
            f"Oi, {clean_name}. Acordado a esta hora?",
            f"Oi, {clean_name}. Madrugada produtiva?",
            "Oi, chefe.",
        )
    elif hour < 12:
        period_label = "Bom dia"
        options = (
            f"Bom dia, {clean_name}.",
            f"Oi, {clean_name}. Tudo certo por ai?",
            "Bom dia, chefe.",
            "Oi, mestre.",
        )
    elif hour < 18:
        period_label = "Boa tarde"
        options = (
            f"Boa tarde, {clean_name}.",
            "Boa tarde, chefe.",
            "Oi, mestre.",
            f"Oi, {clean_name}. Tudo certo por ai?",
        )
    else:
        period_label = "Boa noite"
        options = (
            f"Boa noite, {clean_name}.",
            "Boa noite, senhor.",
            "Oi, mestre.",
            f"Oi, {clean_name}. Tudo certo por ai?",
        )

    rng = random.Random(f"{current_time:%Y%m%d%H}:{clean_name.lower()}")
    return StartupGreeting(
        period_label=period_label,
        message=rng.choice(options),
    )
