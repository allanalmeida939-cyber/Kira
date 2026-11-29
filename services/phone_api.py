"""Rotas do celular (passam pelo portão de services/remote_access.py, que marca o pedido com X-Kira-Remote; as rotas
/api/remote ele bloqueia, por isso o prefixo /api/phone).

- GET  /api/phone/state         qual aparelho está ativo (o celular e o PC perguntam para saber se tocam a voz)
- POST /api/phone/active        o PC avisa que voltou a ser usado (só do próprio PC)
- POST /api/phone/voice         o celular abriu/fechou o microfone (só do celular)
- POST /api/phone/voice/join    acesso do celular à sala de voz da Kira (só do celular): entra como participante
                                "Celular" na mesma sala do PC; se a voz do PC não estiver iniciada, o PC inicia
- GET  /api/phone/push/key      chave pública para o app do celular se inscrever nas notificações
- POST /api/phone/push/subscribe   inscreve este celular (só do celular)
- POST /api/phone/push/test     manda uma notificação de teste para os celulares inscritos
"""

from __future__ import annotations
from services.kira_user import kira_user_name  # instalador: nome escolhido pelo usuário
from services.kira_user import kira_user_name  # instalador: nome do usuário (antes 'o usuário' fixo)

import logging
import asyncio
import re
import secrets
import time
from pathlib import Path
from typing import Any, Awaitable, Callable

from fastapi import APIRouter, Body, HTTPException, Request

from services.local_request import is_local_request
from services.remote_devices import DeviceTracker
from services.web_push import WebPush

logger = logging.getLogger("kira.app.remote")


def _from_phone(request: Request, *, owner: bool = True) -> bool:
    f"""Pedido do celular pelo portão; owner=True: só o perfil do dono (os perfis comuns não mexem na voz do {kira_user_name()})."""
    role = str(request.headers.get("x-kira-role") or "owner")
    return is_local_request(request) and bool(request.headers.get("x-kira-remote")) and (role == "owner" or not owner)


def _from_pc(request: Request) -> bool:
    return is_local_request(request) and not request.headers.get("x-kira-remote")


UPLOAD_DIR = Path.home() / "Downloads" / "Kira do celular"
MAX_UPLOAD_BYTES = 500 * 1024 * 1024
_SAFE_NAME = re.compile(r"[^\w .()\-]+", re.UNICODE)


def safe_name(name: str) -> str:
    base = _SAFE_NAME.sub("_", Path(str(name or "")).name).strip(" .")[:120]
    return base or f"arquivo_{int(time.time())}"


def unique_path(folder: Path, name: str) -> Path:
    target = folder / name
    stem, suffix, n = target.stem, target.suffix, 1
    while target.exists():
        target = folder / f"{stem} ({n}){suffix}"
        n += 1
    return target


def create_phone_router(devices: DeviceTracker, *, voice_join: Callable[[], Awaitable[dict[str, Any]]],
                        push: WebPush | None = None, rpc: Any = None,
                        pc_mic_on: Callable[[], None] | None = None, hooks: dict[str, Callable[..., Any]] | None = None,
                        upload_dir: Path | None = None) -> APIRouter:
    router = APIRouter()
    hooks = hooks or {}
    folder = upload_dir or UPLOAD_DIR
    downloads: dict[str, tuple[Path, float]] = {}  # token -> (arquivo, expira)
    from services.phone_notifications import PhoneNotifications
    notifications = PhoneNotifications()
    router.notifications = notifications  # type: ignore[attr-defined]

    async def _hook(name: str, *args: Any) -> None:
        fn = hooks.get(name)
        if fn is None:
            return
        try:
            result = fn(*args)
            if asyncio.iscoroutine(result):
                await result
        except Exception as exc:  # noqa: BLE001 - o celular não pode cair por causa do PC
            logger.info("PHONE_HOOK_FAILED hook=%s reason=%s", name, type(exc).__name__)

    # ---------- arquivos: celular -> PC (compartilhar) e PC -> celular (download) — 2026-11-10 ----------
    @router.post("/api/phone/upload")
    async def upload(request: Request, nome: str = "") -> dict[str, Any]:
        if not _from_phone(request):
            raise HTTPException(status_code=403, detail="so pelo celular")
        folder.mkdir(parents=True, exist_ok=True)
        target = unique_path(folder, safe_name(nome))
        size = 0
        try:
            with target.open("wb") as fh:
                async for chunk in request.stream():
                    size += len(chunk)
                    if size > MAX_UPLOAD_BYTES:
                        raise HTTPException(status_code=413, detail="arquivo grande demais (máx. 500 MB)")
                    fh.write(chunk)
        except BaseException:
            target.unlink(missing_ok=True)
            raise
        logger.info("PHONE_UPLOAD bytes=%d", size)
        await _hook("uploaded", target.name, str(target))
        return {"ok": True, "nome": target.name, "pasta": str(folder)}

    @router.post("/api/phone/send-file")
    async def send_file(request: Request, payload: Any = Body(default=None)) -> dict[str, Any]:
        if not _from_pc(request) or push is None:
            raise HTTPException(status_code=403, detail="so pelo PC")
        body = payload if isinstance(payload, dict) else {}
        file = Path(str(body.get("caminho") or ""))
        if not file.is_file():
            return {"ok": False, "erro": f"Não achei o arquivo {file.name or ''}."}
        if file.stat().st_size > MAX_UPLOAD_BYTES:
            return {"ok": False, "erro": "Arquivo grande demais para mandar ao celular (máx. 500 MB)."}
        now = time.time()
        for key, (_, until) in list(downloads.items()):
            if until < now:
                downloads.pop(key, None)
        token = secrets.token_urlsafe(18)
        downloads[token] = (file, now + 24 * 3600)
        await push.send("Arquivo do PC", file.name, tag="arquivo",
                        extra={"arquivo": {"url": f"/api/phone/download/{token}", "nome": safe_name(file.name)}})
        logger.info("PHONE_SEND_FILE bytes=%d", file.stat().st_size)
        return {"ok": True, "nome": file.name, "fala": "Mandei para o celular: ele baixa sozinho em Downloads/Kira (em até 30 s com o app ligado)."}

    @router.get("/api/phone/download/{token}")
    async def download(request: Request, token: str):
        if not _from_phone(request):
            raise HTTPException(status_code=403, detail="so pelo celular")
        item = downloads.get(token)
        if not item or item[1] < time.time() or not item[0].is_file():
            raise HTTPException(status_code=404, detail="arquivo expirou")
        from fastapi.responses import FileResponse
        return FileResponse(item[0], filename=safe_name(item[0].name))

    # ---------- tela do PC ao vivo no celular (2026-11-10) ----------
    @router.get("/api/phone/pc-screen.mjpg")
    async def pc_screen(request: Request, m: int = 1, w: int = 1280):
        if not _from_phone(request):
            raise HTTPException(status_code=403, detail="so pelo celular")
        from fastapi.responses import StreamingResponse
        from services.screen_watch import grab_monitor

        await asyncio.to_thread(grab_monitor, int(m))  # monitor que não existe: erro já, não imagem quebrada
        logger.info("PHONE_PC_SCREEN_OPEN monitor=%d", m)
        from services.pc_remote_hands import set_viewing
        set_viewing(int(m))  # "clica ali" vale para o monitor que ele está vendo

        async def frames():
            # 2026-11-15: com rede lenta (celular fora do Tailscale) as fotos enfileiravam e o celular via a tela
            # segundos atrasada. Mede quanto a rede leva para aceitar cada foto: lenta -> foto menor e mais espaçada;
            # sempre a tela MAIS RECENTE (nunca uma fila de fotos velhas).
            last = b""
            started = time.time()
            top = max(640, min(int(w), 2560))
            side, quality, gap = top, 65, 0.25
            try:
                while not await request.is_disconnected() and time.time() - started < 30 * 60:
                    jpeg = await asyncio.to_thread(grab_monitor, int(m), side, quality)
                    if jpeg != last:  # tela parada: não manda de novo
                        last = jpeg
                        t0 = time.monotonic()
                        yield b"--kira\r\nContent-Type: image/jpeg\r\nContent-Length: " + str(len(jpeg)).encode() + b"\r\n\r\n" + jpeg + b"\r\n"
                        took = time.monotonic() - t0  # o gerador só volta quando a rede aceitou a foto
                        if took > 0.6:
                            quality, side = max(40, quality - 10), max(800, int(side * 0.85))
                        elif took < 0.15:
                            quality, side = min(65, quality + 5), min(top, int(side * 1.1))
                        gap = min(1.0, max(0.25, took * 1.2))
                    await asyncio.sleep(gap)
            finally:
                logger.info("PHONE_PC_SCREEN_CLOSED monitor=%d", m)

        return StreamingResponse(frames(), media_type="multipart/x-mixed-replace; boundary=kira",
                                 headers={"Cache-Control": "no-store"})

    @router.post("/api/phone/pc-screen")
    async def pc_screen_toggle(request: Request, payload: Any = Body(default=None)) -> dict[str, Any]:
        if not _from_pc(request) or rpc is None:
            raise HTTPException(status_code=403, detail="so pelo PC")
        body = payload if isinstance(payload, dict) else {}
        monitor = str(body.get("monitor") or "1").lower()
        if monitor in {"fechar", "parar", "sair"}:
            from services.pc_remote_hands import set_viewing
            set_viewing(None)
            await rpc.call("pcscreen", "hide", {}, timeout_s=4.0)
            return {"ok": True, "confirmed": True, "fala": "Fechei a tela do PC no celular."}
        monitor = "ambos" if monitor in {"ambos", "os dois", "dois", "todos", "0", "1+2"} else ("2" if monitor.startswith("2") else "1")
        result = await rpc.call("pcscreen", "show", {"monitor": monitor}, timeout_s=8.0)
        ok = bool(result and result.get("ok"))
        return {"ok": ok, "confirmed": ok, "monitor": monitor,
                "fala": "" if ok else "O app da Kira no celular não respondeu (precisa estar aberto)."}

    @router.post("/api/pc/maos")
    async def pc_hands(request: Request, payload: Any = Body(default=None)) -> dict[str, Any]:
        f"""A Kira clica/escreve/rola no monitor que o {kira_user_name()} está vendo (pedido explícito dele, pela ferramenta)."""
        if not _from_pc(request):
            raise HTTPException(status_code=403, detail="so pelo PC")
        from services.pc_remote_hands import do
        body = payload if isinstance(payload, dict) else {}
        return await do(str(body.get("pedido") or ""), int(body.get("monitor") or 0))

    # ---------- botões da notificação da Kira e notificações dos outros apps ----------
    @router.post("/api/phone/notify-action")
    async def notify_action(request: Request, payload: Any = Body(default=None)) -> dict[str, Any]:
        if not _from_phone(request):
            raise HTTPException(status_code=403, detail="so pelo celular")
        body = payload if isinstance(payload, dict) else {}
        acao, ref = str(body.get("acao") or "")[:20], str(body.get("ref") or "")[:60]
        logger.info("PHONE_NOTIFY_ACTION acao=%s", acao)
        await _hook("notify_action", acao, ref)
        return {"ok": True}

    @router.post("/api/phone/notification")
    async def notification(request: Request, payload: Any = Body(default=None)) -> dict[str, Any]:
        if not _from_phone(request):
            raise HTTPException(status_code=403, detail="so pelo celular")
        phrase = notifications.add(payload if isinstance(payload, dict) else {})
        if phrase:
            logger.info("PHONE_NOTIFICATION_IMPORTANT")  # o conteúdo nunca vai para o log
            await _hook("speak", phrase)
        return {"ok": True}

    @router.post("/api/phone/notifications/list")
    async def notifications_list(request: Request, payload: Any = Body(default=None)) -> dict[str, Any]:
        if not _from_pc(request):
            raise HTTPException(status_code=403, detail="so pelo PC")
        body = payload if isinstance(payload, dict) else {}
        items = notifications.recent(str(body.get("filtro") or ""), int(body.get("quantas") or 10), bool(body.get("importantes")))
        return {"ok": True, "itens": items, "total_guardadas": len(notifications.items)}

    @router.get("/api/phone/state")
    async def state(request: Request) -> dict[str, Any]:
        if not is_local_request(request) or request.headers.get("x-kira-role", "owner") != "owner":
            raise HTTPException(status_code=403, detail="origem nao autorizada")
        return {"ok": True, **devices.snapshot(), "me": "celular" if _from_phone(request) else "pc"}

    @router.post("/api/phone/active")
    async def active(request: Request) -> dict[str, Any]:
        if not _from_pc(request):
            raise HTTPException(status_code=403, detail="so na tela do PC")
        devices.set_active("pc", reason="pc_used")
        return {"ok": True, **devices.snapshot()}

    @router.post("/api/phone/voice")
    async def voice(request: Request, payload: Any = Body(default=None)) -> dict[str, Any]:
        if not _from_phone(request):
            raise HTTPException(status_code=403, detail="so pelo celular")
        on = bool((payload or {}).get("on")) if isinstance(payload, dict) else False
        devices.note_phone_voice(on)
        if not on and pc_mic_on is not None:  # celular soltou o microfone: o do PC volta a ouvir (2026-11-08)
            try:
                pc_mic_on()
            except Exception:  # noqa: BLE001 - tela do PC fechada
                pass
        return {"ok": True, **devices.snapshot()}

    @router.post("/api/phone/voice/join")
    async def join(request: Request) -> dict[str, Any]:
        if not _from_phone(request):
            raise HTTPException(status_code=403, detail="so pelo celular")
        devices.set_active("celular", reason="phone_join")  # entrou pelo celular: a resposta vai para lá
        try:
            result = await voice_join()
        except Exception as exc:  # a conversa por escrito continua funcionando
            logger.info("PHONE_VOICE_JOIN_FAILED reason=%s", type(exc).__name__)
            return {"ok": False, "error": "A voz pelo celular não abriu agora."}
        logger.info("PHONE_VOICE_JOIN ok=%s", str(bool(result.get("ok"))).lower())
        return result

    @router.post("/api/phone/vision")
    async def vision(request: Request, payload: Any = Body(default=None)) -> dict[str, Any]:
        """Câmera ou tela do celular na sala de voz: a Kira passa a ver (o agente pega o vídeo de quem publicar)."""
        if not _from_phone(request):
            raise HTTPException(status_code=403, detail="so pelo celular")
        from services.vision_livekit_state import start_vision_livekit, stop_vision_livekit

        body = payload if isinstance(payload, dict) else {}
        source = "screen" if body.get("source") == "screen" else "camera"
        on = bool(body.get("on"))
        if on:
            devices.set_active("celular", reason=f"phone_{source}")
            start_vision_livekit(reason=f"phone_{source}")
        else:
            stop_vision_livekit(reason="user_disabled")
        logger.info("PHONE_VISION source=%s on=%s", source, str(on).lower())
        return {"ok": True, "on": on, "source": source}

    @router.post("/api/phone/location")
    async def location(request: Request, payload: Any = Body(default=None)) -> dict[str, Any]:
        f"""Posição do celular (serviço do app, a cada poucos minutos): a Kira sabe se o {kira_user_name()} está em casa ou no trabalho."""
        if not _from_phone(request):
            raise HTTPException(status_code=403, detail="so pelo celular")
        from services.phone_location import save_fix, where

        body = payload if isinstance(payload, dict) else {}
        try:
            save_fix(float(body.get("lat")), float(body.get("lon")), float(body.get("accuracy") or 0))
        except (TypeError, ValueError):
            raise HTTPException(status_code=422, detail="posicao invalida") from None
        place = where()
        logger.info("PHONE_LOCATION lugar=%s", place.get("lugar") or "?")
        return {"ok": True, "lugar": place.get("lugar")}

    @router.get("/api/phone/inbox")
    async def inbox(request: Request, since: int = 0) -> dict[str, Any]:
        """Notificações do app Android (o serviço do app pergunta a cada 30 s)."""
        if not _from_phone(request) or push is None:
            raise HTTPException(status_code=403, detail="so pelo celular")
        items = [i for i in push.inbox_since(int(since or 0)) if i.get("profile") in {"", "dono"}]
        from services.phone_location import take_fix_request
        return {"ok": True, "items": items, "now": max([int(since or 0)] + [i["id"] for i in items]),
                "want_location": take_fix_request()}

    @router.post("/api/phone/app-device")
    async def app_device(request: Request, payload: Any = Body(default=None)) -> dict[str, Any]:
        """O app Android avisa que está aberto e manda a ficha do aparelho (modelo, sensores, infravermelho)."""
        if not _from_phone(request, owner=False):
            raise HTTPException(status_code=403, detail="so pelo celular")
        info = payload if isinstance(payload, dict) else {}
        devices.app_info = {k: info[k] for k in list(info)[:40]}
        logger.info("PHONE_APP_DEVICE modelo=%s ir=%s", info.get("modelo"), (info.get("infravermelho") or {}).get("tem"))
        return {"ok": True}

    @router.post("/api/phone/native")
    async def native(request: Request, payload: Any = Body(default=None)) -> dict[str, Any]:
        """A Kira (agente, no PC) pede algo ao app do celular: deviceInfo, scanTvs, irSend, lan."""
        if not _from_pc(request) or rpc is None:
            raise HTTPException(status_code=403, detail="so pelo PC")
        body = payload if isinstance(payload, dict) else {}
        method = str(body.get("metodo") or "")
        if method == "deviceInfo" and getattr(devices, "app_info", None) and not body.get("atualizar"):
            return {"ok": True, "result": devices.app_info}
        try:
            result = await rpc.call("native", method, body.get("args") or {}, timeout_s=float(body.get("timeout") or 15))
        except ValueError:
            return {"ok": False, "error": "metodo_desconhecido"}
        if result is None:
            return {"ok": False, "error": "app_do_celular_nao_respondeu",
                    "fala": "O app da Kira no celular não está aberto (ou não respondeu)."}
        return {"ok": True, "result": result}

    @router.post("/api/phone/ui-result")
    async def ui_result(request: Request, payload: Any = Body(default=None)) -> dict[str, Any]:
        """Resposta da tela do celular a uma chamada de ida e volta (services/phone_rpc.py)."""
        if not _from_phone(request) or rpc is None:
            raise HTTPException(status_code=403, detail="so pelo celular")
        body = payload if isinstance(payload, dict) else {}
        return {"ok": rpc.resolve(str(body.get("id") or ""), body.get("result"))}

    @router.get("/api/phone/push/key")
    async def push_key(request: Request) -> dict[str, Any]:
        if not _from_phone(request, owner=False) or push is None:
            raise HTTPException(status_code=403, detail="so pelo celular")
        return {"ok": True, "key": await asyncio.to_thread(push.public_key)}

    @router.post("/api/phone/push/subscribe")
    async def push_subscribe(request: Request, payload: Any = Body(default=None)) -> dict[str, Any]:
        if not _from_phone(request, owner=False) or push is None:
            raise HTTPException(status_code=403, detail="so pelo celular")
        body = payload if isinstance(payload, dict) else {}
        agent = str(request.headers.get("user-agent") or "")
        label = "Android" if "Android" in agent else "iPhone" if "iPhone" in agent else "Celular"
        profile = str(request.headers.get("x-kira-profile") or "dono")  # avisos do usuário só nos aparelhos do perfil dele
        ok = await asyncio.to_thread(push.subscribe, body.get("subscription"), profile=profile, label=label)
        return {"ok": ok, "devices": push.count()}

    @router.post("/api/phone/push/test")
    async def push_test(request: Request) -> dict[str, Any]:
        if not is_local_request(request) or push is None:
            raise HTTPException(status_code=403, detail="origem nao autorizada")
        result = await push.send("Kira", "Notificações ligadas: é assim que eu te aviso no celular.", tag="teste")
        return {"ok": result["sent"] > 0, **result}

    return router


__all__ = ["create_phone_router"]
