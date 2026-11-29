"""A Kira enxergando a TV: tira foto da tela, o Gemini (visão) escolhe os botões, ela aperta e olha de novo.

"Coloca Como Eu Conheci Sua Mãe no Prime IPTV, continua de onde parei" vira passos como os de uma pessoa com o controle:
abrir o app, ir em Séries, achar o pôster, Assistir, "Continuar de S7 E2". Testado em 2026-11-01 (a série tocou).
"""
from __future__ import annotations
from services.kira_user import kira_user_name  # instalador: nome escolhido pelo usuário
from services.kira_user import kira_user_name  # instalador: nome do usuário (antes 'o usuário' fixo)

import asyncio
import json
import logging
import os
import re
import unicodedata
from typing import Any

import httpx

logger = logging.getLogger(__name__)
MODEL = os.getenv("KIRA_TV_VISION_MODEL", "gemini-2.5-flash")
MAX_STEPS = 25
ROUTES_FILE = __import__("pathlib").Path(__file__).resolve().parents[1] / "data" / "tv_rotas_ensinadas.json"
BUTTONS = {"UP", "DOWN", "LEFT", "RIGHT", "ENTER", "BACK", "HOME", "EXIT", "CHANNELUP", "CHANNELDOWN", *"0123456789"}
PROMPT = f"""Você controla uma TV LG pelo controle remoto, olhando a foto da tela. Objetivo do {kira_user_name()}: {{goal}}
Já feito: {{history}}
Responda só JSON: {{{{"tela": "", "botoes": ["DOWN", "RIGHT", "ENTER"], "abrir": "", "texto": "", "pronto": false, "fala": "", "serie": "", "temporada": 0, "episodio": 0}}}}
- serie/temporada/episodio: se a tela mostrar o nome da série e a temporada/episódio (ex.: "T7 E2", "S07E02",
  "Temporada 7 Episódio 2", "Continuar de T7:E2"), preencha; senão deixe vazio/0.
- tela: descreva em 1 frase o que vê e ONDE está o destaque (ex.: "menu do app; destaque em Filmes na 1ª linha; a
  linha Continuar assistindo está 2 linhas abaixo com 3 séries; Como Eu Conheci Sua Mãe é a 2ª").
- botoes: até 6 de UP, DOWN, LEFT, RIGHT, ENTER, BACK, HOME, EXIT, CHANNELUP, CHANNELDOWN, 0-9. ANTES de ENTER o destaque
  tem que estar NO ALVO: ache o destaque (item maior, mais claro, com borda ou sublinhado), conte as linhas (DOWN/UP) e as
  colunas (RIGHT/LEFT) até o alvo e só então ENTER. Nunca aperte ENTER num item que não é o pedido.
- "Continuar assistindo"/"Continue assistindo"/"Recentes" é uma LINHA de capas: desça até ela e ande para o lado até a
  série pedida. Se a série pedida não aparece, role mais (DOWN) antes de desistir.
- Siga o CAMINHO ENSINADO PELO ALAN (se houver no "Já feito"): é o jeito certo daquele app.
- abrir: nome de um app instalado para abrir direto (ex.: "Prime IPTV"). Se o app do objetivo não está na tela, use
  abrir primeiro (nunca navegue pela tela inicial da TV).
- texto: o que digitar se houver um campo de busca aberto e selecionado.
- Prefira "Continue assistindo"/"Continuar de onde parou" quando o {kira_user_name()} pedir para continuar.
- Player com o vídeo pedido na tela (com ou sem barra de tempo): pronto=true e botoes vazio — a Kira confere sozinha se
  está pausado. Nunca LEFT/RIGHT ali (adiantam o vídeo).
- pronto: true quando o objetivo estiver na tela (o vídeo pedido aberto no player); a Kira confere se está andando.
  Com pronto=true, botoes vazio. fala: frase curta do resultado.
- Se travar ou não achar, pronto=true e fala explicando."""


def _fold(text: str) -> str:
    return " ".join(unicodedata.normalize("NFKD", str(text or "").lower()).encode("ascii", "ignore").decode().split())


def teach_route(text: str) -> str:
    f"""O {kira_user_name()} ensina um caminho na TV ("pra colocar minha série: abre o ZX, desce até Continuar assistindo, é a 2ª capa").
    Fica em data/tv_rotas_ensinadas.json e entra em toda tarefa parecida."""
    clean = " ".join(str(text or "").split())[:400]
    if not clean:
        return ""
    try:
        data = json.loads(ROUTES_FILE.read_text(encoding="utf-8"))
    except (OSError, ValueError):
        data = []
    data = [r for r in data if _fold(r.get("texto")) != _fold(clean)][-19:] + [{"texto": clean}]
    ROUTES_FILE.parent.mkdir(parents=True, exist_ok=True)
    ROUTES_FILE.write_text(json.dumps(data, ensure_ascii=False, indent=1), encoding="utf-8")
    return clean


def routes_for(goal: str) -> str:
    """Caminhos ensinados que têm palavras em comum com o pedido (os 2 mais parecidos)."""
    try:
        data = json.loads(ROUTES_FILE.read_text(encoding="utf-8"))
    except (OSError, ValueError):
        return ""
    words = {w for w in re.findall(r"[a-z0-9]{3,}", _fold(goal))} - {"coloca", "bota", "abre", "para", "minha", "serie", "pra", "que"}
    scored = sorted(((len(words & set(re.findall(r"[a-z0-9]{3,}", _fold(r.get("texto"))))), r["texto"]) for r in data), reverse=True)
    return " | ".join(t for score, t in scored[:2] if score) or (data[-1]["texto"] if data and "serie" in _fold(goal) else "")


async def describe_screen(client: Any, question: str = "") -> str:
    """'O que tem na TV?': foto da tela da TV e o Gemini conta o que aparece e onde está o destaque."""
    from google import genai as google_genai
    from google.genai import types

    jpeg = await _shot(client)
    if not jpeg:
        return ""
    genai = google_genai.Client(api_key=os.getenv("GOOGLE_API_KEY") or os.getenv("GEMINI_API_KEY"))
    ask = ("Descreva em português, em até 3 frases, o que aparece nesta tela de TV: qual app, o que está selecionado "
           "(destacado) e as opções/linhas visíveis (ex.: 'Continuar assistindo' com quais séries). " + (f"Pergunta do {kira_user_name()}: {question}" if question else ""))
    for model in (MODEL, "gemini-flash-latest", "gemini-2.5-flash-lite"):
        try:
            reply = await genai.aio.models.generate_content(model=model, contents=[types.Part.from_bytes(data=jpeg, mime_type="image/png"), ask])
            return (reply.text or "").strip()
        except Exception as exc:  # noqa: BLE001
            logger.info("TV_DESCRIBE_MODEL_FAILED model=%s reason=%s", model, type(exc).__name__)
    return ""


async def _shot(client: Any) -> bytes:
    for attempt in range(2):  # a TV às vezes demora a entregar a foto: mais uma vez
        try:
            found = await client.request("tv/executeOneShot", {"path": "/tmp/capture.png", "method": "DISPLAY", "format": "PNG"})
            async with httpx.AsyncClient(timeout=15, verify=False) as http:  # a TV serve a foto com certificado próprio
                return (await http.get(found["imageUri"])).content
        except httpx.HTTPError:
            if attempt:
                raise
            await asyncio.sleep(2)
    return b""


def _dark(jpeg: bytes) -> bool:
    from io import BytesIO

    from PIL import Image, ImageStat

    return ImageStat.Stat(Image.open(BytesIO(jpeg)).convert("L").resize((64, 36))).mean[0] < 10


async def _still(client: Any) -> bool:
    """Duas fotos com 2 s de diferença quase iguais: a imagem não anda (vídeo pausado)."""
    from io import BytesIO

    from PIL import Image, ImageChops

    small = lambda data: Image.open(BytesIO(data)).convert("L").resize((96, 54))
    first = small(await _shot(client))
    await asyncio.sleep(2)
    diff = ImageChops.difference(first, small(await _shot(client)))
    return sum(diff.getdata()) / (96 * 54) < 2.0


async def _decide(genai: Any, jpeg: bytes, goal: str, history: list[str]) -> dict[str, Any]:
    from google.genai import types

    for model in (MODEL, "gemini-flash-latest", "gemini-2.5-flash-lite"):  # 503 "muita demanda": tenta o próximo
        try:
            reply = await genai.aio.models.generate_content(
                model=model, contents=[types.Part.from_bytes(data=jpeg, mime_type="image/jpeg"), PROMPT.format(goal=goal, history="; ".join(history[-8:]) or "nada")],
                # sem "pensar" (2026-11-07): cada passo levava vários segundos a mais e a tarefa passava de 1 min
                config=types.GenerateContentConfig(response_mime_type="application/json", temperature=0.1,
                                                   **({"thinking_config": types.ThinkingConfig(thinking_budget=0)} if model.startswith("gemini-2.5") else {})))
            break
        except Exception as exc:  # noqa: BLE001 - modelo fora do ar
            logger.info("TV_AGENT_MODEL_FAILED model=%s reason=%s", model, type(exc).__name__)
    else:
        return {"pronto": False, "falha": True, "fala": "O Gemini não respondeu agora; tente de novo em instantes."}
    try:
        plan = json.loads(reply.text or "{}")
        return plan if isinstance(plan, dict) else {"pronto": False, "falha": True, "fala": "A resposta visual da TV veio em formato inválido."}
    except ValueError:
        return {"pronto": False, "falha": True, "fala": "A resposta visual da TV veio em formato inválido."}


def _remember_show(seen: dict[str, Any], before: dict[str, Any] | None, app: dict[str, Any] | None) -> str:
    """Série confirmada tocando: grava temporada/episódio vistos na tela e devolve o comentário de progresso."""
    title = str(seen.get("serie") or (before or {}).get("titulo") or "").strip()
    if not title or not (seen.get("temporada") or seen.get("episodio") or before):
        return ""
    try:
        from services.tv_watch_history import _key, progress_comment, remember

        if before and seen.get("serie") and _key(seen["serie"]) != _key(before.get("titulo")):
            before = None  # a tela mostrou outra série: não compara episódios de séries diferentes
        item = remember(title, str((app or {}).get("title") or (before or {}).get("app") or ""),
                        seen.get("temporada") or 0, seen.get("episodio") or 0, source="tela da TV")
        return progress_comment(before, item) if (seen.get("temporada") or seen.get("episodio")) else ""
    except Exception as exc:  # noqa: BLE001
        logger.info("TV_AGENT_WATCH_SAVE_SKIPPED reason=%s", type(exc).__name__)
        return ""


async def run(client: Any, goal: str) -> dict[str, Any]:
    """client: WebOsClient já conectado. Devolve {ok, fala, passos}."""
    from google import genai as google_genai

    genai = google_genai.Client(api_key=os.getenv("GOOGLE_API_KEY") or os.getenv("GEMINI_API_KEY"))
    history: list[str] = []
    original_goal = " ".join(str(goal or "").split())[:500]
    effective_goal = original_goal
    learned_memory = None
    try:
        from services.experience_memory import get_experience_memory

        learned_memory = get_experience_memory()
        hints = learned_memory.recommend(original_goal, device="TV LG webOS", limit=3)
        # Preferência contextual só complementa o pedido; nunca substitui um
        # aplicativo explicitamente citado na frase atual.
        folded_goal = unicodedata.normalize("NFKD", original_goal).encode("ascii", "ignore").decode().lower()
        if not any(str(pref.get("context", {}).get("app") or "").lower() in folded_goal for pref in hints.get("preferences") or []):
            for pref in hints.get("preferences") or []:
                app_hint = str((pref.get("context") or {}).get("app") or "").strip()
                task_hint = str((pref.get("context") or {}).get("task_type") or "").strip()
                if app_hint and (not task_hint or task_hint in folded_goal or (task_hint == "series" and "serie" in folded_goal)):
                    effective_goal = f"{original_goal}. Preferência contextual do {kira_user_name()}: usar {app_hint}."
                    history.append(f"preferência contextual: {app_hint}")
                    break
        best = hints.get("best") or {}
        if best.get("success_count") and best.get("steps"):
            history.append("estratégia anterior comprovada: " + "; ".join(str(step) for step in best.get("steps", [])[:6]))
    except Exception as exc:
        logger.info("TV_AGENT_MEMORY_HINTS_SKIPPED reason=%s", type(exc).__name__)
    # O app citado no pedido ("no Prime IPTV") abre direto pelo código: o Gemini só navega dentro dele
    key = lambda text: re.sub(r"[^a-z0-9]", "", unicodedata.normalize("NFKD", str(text).lower()).encode("ascii", "ignore").decode())
    apps = [a for a in (await client.get_apps_all()) or [] if a.get("title") and a.get("visible", True)]
    named = max((a for a in apps if len(key(a["title"])) > 3 and key(a["title"]) in key(original_goal)), key=lambda a: len(a["title"]), default=None)
    # Série que o usuário ensinou ("minha série" = a atual; app e ponto onde parou): services/tv_watch_history.py
    watch_before: dict[str, Any] | None = None
    try:
        from services.tv_watch_history import goal_hint

        watch_extra, watch_before = goal_hint(original_goal)
        if watch_extra:
            effective_goal = f"{effective_goal} {watch_extra}"
            history.append("memória da série: " + watch_extra[:160])
        if named is None and watch_before and watch_before.get("app"):
            wanted_app = key(watch_before["app"])
            named = next((a for a in apps if wanted_app and (key(a["title"]) == wanted_app or wanted_app in key(a["title"]))), None)
    except Exception as exc:  # noqa: BLE001 - sem memória: segue o pedido como veio
        logger.info("TV_AGENT_WATCH_HINT_SKIPPED reason=%s", type(exc).__name__)
    taught = routes_for(original_goal)
    if taught:
        history.append("CAMINHO ENSINADO PELO ALAN: " + taught)
    seen_show: dict[str, Any] = {}
    if named and str(await client.get_current_app() or "") != named["id"]:
        await client.launch_app(named["id"])
        history.append(f"abriu {named['title']}")
        await asyncio.sleep(4)
    for step in range(MAX_STEPS):
        jpeg = await _shot(client)
        for _ in range(4):  # foto quase preta = tela carregando (app abrindo, vídeo começando): espera e olha de novo
            if not _dark(jpeg):
                break
            await asyncio.sleep(1.2)
            jpeg = await _shot(client)
        plan = await _decide(genai, jpeg, effective_goal, history)
        logger.info("TV_AGENT_STEP step=%s plan=%s", step, json.dumps(plan, ensure_ascii=False)[:300])
        try:  # 2026-11-11: os passos não ficavam em log nenhum; agora vão para logs/TV (dá para ver onde se perdeu)
            from services.channel_logs import tv_log
            tv_log("TV_AGENTE_PASSO", passo=step, tela=str(plan.get("tela") or "")[:160],
                   botoes=",".join(plan.get("botoes") or []), abrir=plan.get("abrir") or "", pronto=bool(plan.get("pronto")))
        except Exception:  # noqa: BLE001
            pass
        for field in ("serie", "temporada", "episodio"):  # o que a tela mostrou por último
            if plan.get(field):
                seen_show[field] = plan.get(field)
        if plan.get("falha"):
            result = {"ok": False, "fala": plan.get("fala") or "Não consegui interpretar a tela da TV.", "passos": step}
            if learned_memory is not None:
                learned_memory.record_attempt(
                    goal=original_goal,
                    status="failure",
                    confirmed=True,
                    app=str(named.get("title") if named else ""),
                    device="TV LG webOS",
                    context={"app": str(named.get("title") if named else ""), "device": "TV LG webOS"},
                    steps=history,
                    tools=["tv_agent", "screenshot", "gemini_vision"],
                    error=result["fala"],
                    evidence="planejamento visual indisponível; execução interrompida",
                    source="tv_agent",
                )
            return result
        if plan.get("pronto") and not plan.get("botoes"):  # "pronto" com botões: aperta e confere de novo
            for _ in range(2):  # uma foto não diz se o vídeo anda: duas fotos iguais = pausado → OK (no Prime IPTV o play
                if not await _still(client):  # geral da TV não tira do pause; o OK sim)
                    break
                await client.button("ENTER")
                await asyncio.sleep(2)
            result = {"ok": True, "fala": plan.get("fala") or "Pronto.", "passos": step}
            comment = _remember_show(seen_show, watch_before, named)
            if comment:
                result["fala"] = f"{result['fala']} {comment}".strip()
                result["memoria_serie"] = comment
            try:  # cartão da ação no chat (série, app, temporada, episódio)
                from services.tv_watch_history import current as _current_show
                show = _current_show() if (seen_show or watch_before) else None
                if show:
                    result["serie_info"] = {k: show.get(k) for k in ("titulo", "app", "temporada", "episodio")}
            except Exception:  # noqa: BLE001
                pass
            if learned_memory is not None:
                learned_memory.record_attempt(
                    goal=original_goal,
                    status="success",
                    confirmed=True,
                    app=str(named.get("title") if named else ""),
                    device="TV LG webOS",
                    context={"app": str(named.get("title") if named else ""), "device": "TV LG webOS"},
                    steps=history + [f"confirmou reprodução após {step} etapa(s)"],
                    tools=["tv_agent", "screenshot", "gemini_vision"],
                    evidence=result.get("fala") or "vídeo confirmado visualmente",
                    source="tv_agent",
                )
            return result
        if plan.get("abrir"):
            apps = [a for a in (await client.get_apps_all()) or [] if a.get("title")]
            app = next((a for a in apps if str(plan["abrir"]).lower() in a["title"].lower()), None)
            if app:
                await client.launch_app(app["id"])
                history.append(f"abriu {app['title']}")
                await asyncio.sleep(3.5)
                continue
        if plan.get("texto"):
            await client.request("com.webos.service.ime/insertText", {"text": str(plan["texto"])[:60], "replace": 0})
            history.append(f"digitou {plan['texto']}")
        pressed = [b for b in plan.get("botoes") or [] if b in BUTTONS][:6]
        for button in pressed:
            await client.button(button)
            await asyncio.sleep(0.4)
        history.append((f"[{str(plan.get('tela') or '')[:80]}] " if plan.get("tela") else "") + (" ".join(pressed) or "esperou"))
        await asyncio.sleep(1.6 if "ENTER" in pressed else 0.5)  # tela nova carregando
    result = {"ok": False, "fala": "Não consegui chegar lá na TV; parei para não ficar apertando à toa.", "passos": MAX_STEPS}
    if learned_memory is not None:
        learned_memory.record_attempt(
            goal=original_goal,
            status="failure",
            confirmed=True,
            app=str(named.get("title") if named else ""),
            device="TV LG webOS",
            context={"app": str(named.get("title") if named else ""), "device": "TV LG webOS"},
            steps=history,
            tools=["tv_agent", "screenshot", "gemini_vision"],
            error=result["fala"],
            evidence="limite de etapas atingido; execução interrompida",
            source="tv_agent",
        )
    return result


__all__ = ["run"]
