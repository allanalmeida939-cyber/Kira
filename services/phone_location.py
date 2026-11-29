"""Localização do usuário pelo app do celular (2026-11-10).

O app manda a posição a cada 30 min (ou quando pedida) para /api/phone/location. Aqui fica a última posição e os lugares
que o usuário ensinou ("aqui é minha casa", "aqui é meu trabalho"), para a Kira saber onde ele está:
  - no WhatsApp ela diz que ele está trabalhando, em casa ou fora (só o geral, nunca o endereço);
  - em casa e longe do PC, ela chama pela TV/PC; no trabalho, não toca nada em casa.
Arquivos: runtime/phone_location.json (posição, fora do git) e runtime/lugares.json (lugares com raio em metros); os dois ficam fora do git.
"""

from __future__ import annotations

import json
import math
import time
from pathlib import Path
from typing import Any

ROOT = Path(__file__).resolve().parents[1]
LAST_FILE = ROOT / "runtime" / "phone_location.json"
PLACES_FILE = ROOT / "runtime" / "lugares.json"
FRESH_S = 45 * 60  # o app lê a posição a cada 30 min (sem GPS contínuo, 2026-11-10); mais velha que isso não vale
WANT_FILE = ROOT / "runtime" / "phone_location_want"
DEFAULT_RADIUS_M = 150
LABELS = {"casa": "em casa", "trabalho": "no trabalho"}


def distance_m(lat1: float, lon1: float, lat2: float, lon2: float) -> float:
    r = 6_371_000.0
    p1, p2 = math.radians(lat1), math.radians(lat2)
    dp, dl = p2 - p1, math.radians(lon2 - lon1)
    a = math.sin(dp / 2) ** 2 + math.cos(p1) * math.cos(p2) * math.sin(dl / 2) ** 2
    return 2 * r * math.asin(math.sqrt(a))


def _read(path: Path, default: Any) -> Any:
    try:
        return json.loads(path.read_text(encoding="utf-8"))
    except (OSError, ValueError):
        return default


def _write(path: Path, data: Any) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    tmp = path.with_suffix(".tmp")
    tmp.write_text(json.dumps(data, ensure_ascii=False, indent=2), encoding="utf-8")
    tmp.replace(path)


def save_fix(lat: float, lon: float, accuracy: float = 0.0, *, at: float | None = None,
             last_file: Path = LAST_FILE) -> dict[str, Any]:
    if not (-90 <= lat <= 90 and -180 <= lon <= 180):
        raise ValueError("coordenada inválida")
    fix = {"lat": round(lat, 6), "lon": round(lon, 6), "accuracy": round(max(accuracy, 0.0), 1), "at": at or time.time()}
    _write(last_file, fix)
    return fix


def last_fix(last_file: Path = LAST_FILE) -> dict[str, Any] | None:
    fix = _read(last_file, None)
    return fix if isinstance(fix, dict) and "lat" in fix else None


def places(places_file: Path = PLACES_FILE) -> dict[str, dict[str, Any]]:
    data = _read(places_file, {})
    return data if isinstance(data, dict) else {}


def learn_place(name: str, *, radius_m: float = DEFAULT_RADIUS_M, last_file: Path = LAST_FILE,
                places_file: Path = PLACES_FILE, now: float | None = None) -> dict[str, Any]:
    """'Aqui é minha casa': guarda a posição atual do celular com esse nome."""
    key = " ".join(str(name or "").lower().split())[:40]
    if not key:
        return {"ok": False, "error": "Diga o nome do lugar (casa, trabalho...)."}
    fix = last_fix(last_file)
    if not fix or (now or time.time()) - float(fix.get("at") or 0) > FRESH_S:
        return {"ok": False, "error": "Não tenho a localização do celular agora (o app precisa estar aberto com a localização ligada)."}
    data = places(places_file)
    data[key] = {"lat": fix["lat"], "lon": fix["lon"], "raio_m": int(max(radius_m, 50))}
    _write(places_file, data)
    return {"ok": True, "lugar": key}


def request_fix(want_file: Path = WANT_FILE) -> None:
    """Pede ao app uma leitura agora (ele vê no próximo /api/phone/inbox, em até ~30 s)."""
    try:
        want_file.parent.mkdir(parents=True, exist_ok=True)
        want_file.write_text(str(time.time()), encoding="utf-8")
    except OSError:
        pass


def take_fix_request(want_file: Path = WANT_FILE) -> bool:
    """Usado pelo /api/phone/inbox: True uma vez por pedido (pedido com mais de 5 min é ignorado)."""
    try:
        at = float(want_file.read_text(encoding="utf-8") or 0)
        want_file.unlink()
    except (OSError, ValueError):
        return False
    return time.time() - at < 300


def where(*, now: float | None = None, last_file: Path = LAST_FILE, places_file: Path = PLACES_FILE) -> dict[str, Any]:
    """{'lugar': 'casa'|'trabalho'|<outro>|'fora'|'', 'texto': 'em casa'..., 'idade_min': n}. '' = sem posição recente."""
    fix = last_fix(last_file)
    if not fix:
        return {"lugar": "", "texto": "", "idade_min": None}
    age = max((now or time.time()) - float(fix.get("at") or 0), 0.0)
    if age > 15 * 60 and last_file == LAST_FILE:
        request_fix()  # vai ficando velha: o app manda uma nova na próxima conferida
    if age > FRESH_S:
        return {"lugar": "", "texto": "", "idade_min": int(age // 60)}
    best, best_d = "", float("inf")
    for name, place in places(places_file).items():
        try:
            d = distance_m(fix["lat"], fix["lon"], float(place["lat"]), float(place["lon"]))
        except (KeyError, TypeError, ValueError):
            continue
        radius = float(place.get("raio_m") or DEFAULT_RADIUS_M) + min(float(fix.get("accuracy") or 0), 200.0)
        if d <= radius and d < best_d:
            best, best_d = name, d
    lugar = best or "fora"
    texto = LABELS.get(lugar, f"em {lugar}" if best else "fora de casa")
    return {"lugar": lugar, "texto": texto, "idade_min": int(age // 60)}


__all__ = ["distance_m", "last_fix", "learn_place", "places", "request_fix", "save_fix", "take_fix_request", "where"]
