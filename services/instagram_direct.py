"""Espelho local do Direct do Instagram (igual ao backup do WhatsApp da Kira).

Fluxo: a cada DIRECT_POLL_INTERVAL_S a Kira consulta a caixa do Direct pela sessão do navegador (GraphQL do próprio
site, login manual feito uma vez na aba Internet), lê as conversas que mudaram e:
  1. grava o texto de cada mensagem nova NA HORA em memory/local/instagram_directs.json;
  2. baixa logo em seguida áudio, foto e vídeo para memory/local/instagram_direct_media/ (antes que possam ser
     apagados; links do CDN do Instagram vencem e a mensagem apagada some da API);
  3. mensagem que estava salva e sumiu da conversa (ou virou "mensagem apagada") continua no arquivo com deleted=True;
  4. reels/posts/links compartilhados ganham o campo "link" (clicável na interface).
O áudio de voz chega em Ogg/Opus e baixinho: a cópia para tocar é MP3 com volume normalizado (o original fica guardado).
"""

from __future__ import annotations

import asyncio
import hashlib
import json
import logging
import mimetypes
import re
import shutil
import subprocess
from pathlib import Path
from typing import Any, Awaitable, Callable
from urllib.parse import urlparse

logger = logging.getLogger("kira.app.instagram")

DIRECT_RETENTION_S = 30 * 86400      # quanto tempo o backup guarda mensagens e mídias
DIRECT_POLL_INTERVAL_S = 15.0        # caixa de entrada: rápido, para pegar mídia antes de ser apagada
DIRECT_FULL_REFRESH_S = 90.0         # releitura completa de cada conversa (detecta mensagem apagada)
DIRECT_PAGE_SIZE = 50                # mensagens lidas por conversa
DIRECT_MEDIA_MAX_BYTES = 60 * 1024 * 1024
DIRECT_MEDIA_RETRY_S = 20.0          # nova tentativa de baixar mídia que falhou
DIRECT_MEDIA_MAX_ATTEMPTS = 6
INBOX_DOC_ID = "27909866362025854"
THREAD_DOC_ID = "29432273173041378"

Graphql = Callable[[str, dict[str, Any], str], Awaitable[tuple[int, Any]]]
Download = Callable[[str], Awaitable[tuple[int, str, bytes, str]]]  # (status, content-type, bytes, url final)
AudioConverter = Callable[[Path, Path], Awaitable[bool]]

_REMOVED_MARKERS = ("placeholder", "deleted", "unsent")
_LINK_KEYS = {"target_url", "cta_url", "xma_url", "url", "link", "link_url", "permalink", "share_url", "action_url", "web_link"}
_CODE_KEYS = {"code", "shortcode", "media_shortcode"}
_URL_RE = re.compile(r"https?://[^\s<>\"']+", re.I)
_AUDIO_EXT = {".mp3", ".m4a", ".wav", ".opus", ".oga", ".ogg", ".aac"}


def trusted_media_host(host: str) -> bool:
    host = (host or "").lower()
    return any(host == base or host.endswith("." + base) for base in ("cdninstagram.com", "fbcdn.net", "fbsbx.com"))


def _is_cdn(url: str) -> bool:
    return trusted_media_host(urlparse(url).hostname or "")


def extract_link(item: dict[str, Any], text: str = "") -> tuple[str, str]:
    """Link de reel/post/link compartilhado ou encaminhado: (url, título). Ignora URLs de CDN (são a prévia)."""
    found = _URL_RE.search(text or "")
    if found:
        return found.group(0).rstrip(".,);"), ""
    title = ""
    pending: list[Any] = [item.get("content"), item.get("xma"), item.get("media_share"), item.get("clip"), item.get("link")]
    code, is_clip = "", False
    while pending:
        node = pending.pop(0)
        if isinstance(node, dict):
            if not title:
                for key in ("title_text", "header_title_text", "title", "caption_body_text", "subtitle_text"):
                    value = node.get(key)
                    if isinstance(value, str) and value.strip():
                        title = value.strip()[:200]
                        break
            for key, value in node.items():
                key_l = str(key).lower()
                if isinstance(value, str):
                    if key_l in _LINK_KEYS and value.startswith(("http://", "https://")) and not _is_cdn(value):
                        return value, title
                    if key_l in _CODE_KEYS and re.fullmatch(r"[A-Za-z0-9_-]{5,40}", value) and not code:
                        code = value
                    if key_l in {"product_type", "media_type_name", "__typename"} and ("clip" in value.lower() or "reel" in value.lower()):
                        is_clip = True
                elif isinstance(value, (dict, list)):
                    pending.append(value)
        elif isinstance(node, list):
            pending.extend(node)
    if code:
        return f"https://www.instagram.com/{'reel' if is_clip else 'p'}/{code}/", title
    return "", title


def extract_media(item: dict[str, Any]) -> tuple[str, str]:
    """Melhor URL de mídia do item: (tipo, url) com tipo em audio/foto/video."""
    content = item.get("content") if isinstance(item.get("content"), dict) else {}
    kind = str(content.get("__typename") or item.get("item_type") or "").lower()
    candidates: list[tuple[int, str, str]] = []
    pending: list[tuple[Any, str]] = [(content, kind)] + [(item.get(k), k) for k in ("media", "visual_media", "voice_media", "audio")]
    while pending:
        node, context = pending.pop()
        if isinstance(node, dict):
            for key, value in node.items():
                key_l = str(key).lower()
                if isinstance(value, str) and value.startswith("https://") and _is_cdn(value):
                    ctx = f"{context} {key_l}"
                    if "audio" in ctx or "voice" in ctx:
                        media_kind = "audio"
                    elif "video" in ctx or "animated" in ctx or "playable" in ctx or value.split("?")[0].endswith(".mp4"):
                        media_kind = "video"
                    else:
                        media_kind = "foto"
                    raw_width = node.get("width") or node.get("original_width") or 0
                    width = int(raw_width) if isinstance(raw_width, (int, float)) else 0
                    rank = {"audio": 3000000, "video": 2000000, "foto": 1000000}[media_kind] + width
                    if "preview" in key_l or "thumbnail" in key_l:
                        rank -= 500000
                    candidates.append((rank, media_kind, value))
                elif isinstance(value, (dict, list)):
                    pending.append((value, f"{context} {key_l}"))
        elif isinstance(node, list):
            pending.extend((value, context) for value in node)
    if "audio" in kind or "voice" in kind:
        candidates = [c for c in candidates if c[1] == "audio"] or candidates
    if not candidates:
        return "", ""
    _, media_kind, url = max(candidates, key=lambda entry: entry[0])
    return media_kind, url


async def _httpx_download(url: str) -> tuple[int, str, bytes, str]:
    import httpx

    async with httpx.AsyncClient(timeout=40.0, follow_redirects=True) as client:
        async with client.stream("GET", url) as response:
            if int(response.headers.get("content-length") or 0) > DIRECT_MEDIA_MAX_BYTES:
                return 413, "", b"", str(response.url)
            data = bytearray()
            async for chunk in response.aiter_bytes():
                data.extend(chunk)
                if len(data) > DIRECT_MEDIA_MAX_BYTES:
                    return 413, "", b"", str(response.url)
            return response.status_code, response.headers.get("content-type", ""), bytes(data), str(response.url)


def make_ffmpeg_converter(ffmpeg_cmd: str) -> AudioConverter:
    async def convert(source: Path, target: Path) -> bool:
        if not ffmpeg_cmd:
            return False
        # loudnorm: voz do Direct chega em ~-20 a -26 dB de média; normaliza para -16 LUFS (volume de conversa)
        args = [ffmpeg_cmd, "-hide_banner", "-loglevel", "error", "-nostdin", "-y", "-i", str(source), "-vn",
                "-af", "loudnorm=I=-16:TP=-1.5:LRA=11", "-ar", "48000", "-ac", "1", "-codec:a", "libmp3lame", "-b:a", "128k", str(target)]
        try:
            result = await asyncio.to_thread(subprocess.run, args, capture_output=True, timeout=90, check=False,
                                             creationflags=getattr(subprocess, "CREATE_NO_WINDOW", 0))
        except (OSError, subprocess.SubprocessError):
            return False
        return result.returncode == 0 and target.is_file() and target.stat().st_size > 0

    return convert


def default_ffmpeg(base_dir: Path) -> str:
    local = base_dir / "bin" / "ffmpeg" / "ffmpeg.exe"
    return str(local) if local.is_file() else (shutil.which("ffmpeg") or "")


class DirectArchive:
    def __init__(self, path: Path, graphql: Graphql | None, uid: Callable[[], Awaitable[str]], clock: Callable[[], float], *,
                 download: Download | None = None, convert_audio: AudioConverter | None = None) -> None:
        self.path = Path(path)
        self.media_dir = self.path.with_name("instagram_direct_media")
        self._graphql = graphql
        self._uid = uid
        self._clock = clock
        self._download = download or _httpx_download
        self._convert = convert_audio or make_ffmpeg_converter(default_ffmpeg(self.path.parents[2] if len(self.path.parents) > 2 else self.path.parent))
        self._lock = asyncio.Lock()
        self._media_sem = asyncio.Semaphore(4)
        self._signatures: dict[str, str] = {}
        self._refreshed: dict[str, float] = {}
        self._cooldown_until = 0.0
        self._cooldown_s = 0.0
        self.state = self._load()

    # ---------- arquivo ----------
    def _load(self) -> dict[str, Any]:
        try:
            raw = json.loads(self.path.read_text(encoding="utf-8"))
            if isinstance(raw, dict):
                raw.setdefault("threads", {})
                raw.setdefault("started_at", self._clock())
                return raw
        except (OSError, ValueError):
            pass
        return {"started_at": self._clock(), "last_capture_at": 0.0, "threads": {}}

    def save(self) -> None:
        self.path.parent.mkdir(parents=True, exist_ok=True)
        tmp = self.path.with_suffix(".tmp")
        tmp.write_text(json.dumps(self.state, ensure_ascii=False), encoding="utf-8")
        tmp.replace(self.path)

    def prune(self) -> None:
        """Tira só o que passou da retenção (e os arquivos dessas mensagens)."""
        cutoff = self._clock() - DIRECT_RETENTION_S
        for tid, thread in list((self.state.get("threads") or {}).items()):
            messages = thread.get("messages") or {}
            for mid, msg in list(messages.items()):
                if float(msg.get("timestamp") or 0) >= cutoff:
                    continue
                for key in ("audio_file", "media_file", "audio_source_file"):
                    if msg.get(key):
                        (self.media_dir / Path(str(msg[key])).name).unlink(missing_ok=True)
                messages.pop(mid, None)
            if not messages:
                self.state["threads"].pop(tid, None)

    # ---------- captura ----------
    async def _query(self, doc_id: str, variables: dict[str, Any], friendly: str) -> dict[str, Any]:
        if self._graphql is None:
            raise RuntimeError("Instagram Direct precisa da consulta GraphQL autenticada do navegador.")
        status, body = await self._graphql(doc_id, variables, friendly)
        if status == 429:
            self._cooldown_s = min(1800.0, max(120.0, self._cooldown_s * 2))
            self._cooldown_until = self._clock() + self._cooldown_s
            raise RuntimeError("instagram_rate_limited: o Instagram limitou as consultas (429)")
        if status != 200 or not isinstance(body, dict):
            reason = str(body.get("error_type") or "") if isinstance(body, dict) else ""
            missing = body.get("missing") if isinstance(body, dict) else None
            path = str(body.get("url") or "") if isinstance(body, dict) else ""
            detail = f"{reason} {missing or ''} {path}".strip()
            raise RuntimeError(f"resposta {status} do Instagram Direct{': ' + detail if detail else ''}")
        self._cooldown_s = 0.0
        return body

    @staticmethod
    def _signature(node: dict[str, Any]) -> str:
        def clean(value: Any) -> Any:
            if isinstance(value, dict):
                return {k: clean(v) for k, v in value.items() if not any(w in str(k).lower() for w in ("presence", "seen", "typing", "read_state", "url", "pic"))}
            if isinstance(value, list):
                return [clean(v) for v in value]
            return value
        return hashlib.sha1(json.dumps(clean(node), sort_keys=True, default=str).encode()).hexdigest()

    async def capture(self, uid: str | None = None) -> dict[str, Any]:
        async with self._lock:
            wait = self._cooldown_until - self._clock()
            if wait > 0:
                self._record_error("instagram_rate_limited", f"pausa de {round(wait)} s pedida pelo Instagram")
                return self.archive()
            try:
                uid = uid or str(await self._uid() or "")
                body = await self._query(INBOX_DOC_ID, {
                    "device_id_for_iris_subscription": "kira-wpf-directs",
                    "__relay_internal__pv__IGDIsProfessionalAccountGKrelayprovider": False,
                    "__relay_internal__pv__IGDPinnedThreadsRenderEnabledGKrelayprovider": True,
                    "__relay_internal__pv__IGDMaxUnreadMessagesCountrelayprovider": 5,
                    "__relay_internal__pv__IGDThreadListActionsEnabledGKrelayprovider": True,
                }, "PolarisDirectInboxQuery")
                mailbox = (body.get("data") or {}).get("get_slide_mailbox_for_iris_subscription") or {}
                due: list[str] = []
                now = self._clock()
                for edge in (mailbox.get("threads_by_folder") or {}).get("edges") or []:
                    thread = ((edge or {}).get("node") or {}).get("as_ig_direct_thread") or {}
                    key = str(thread.get("thread_key") or "")
                    if not key:
                        continue
                    sig = self._signature(thread)
                    if sig != self._signatures.get(key) or now - self._refreshed.get(key, 0.0) >= DIRECT_FULL_REFRESH_S:
                        due.append(key)
                        self._signatures[key] = sig
                limit = asyncio.Semaphore(4)

                async def load(key: str) -> dict[str, Any] | None:
                    async with limit:
                        detail = await self._query(THREAD_DOC_ID, {
                            "min_uq_seq_id": None, "thread_fbid": key,
                            "__relay_internal__pv__IGDEnableOffMsysChatThemesQErelayprovider": False,
                            "__relay_internal__pv__IGDInitialMessagePageCountrelayprovider": DIRECT_PAGE_SIZE,
                        }, "IGDThreadDetailQuery")
                        self._refreshed[key] = self._clock()
                        return ((detail.get("data") or {}).get("get_slide_thread_nullable") or {}).get("as_ig_direct_thread") or None

                results = await asyncio.gather(*(load(k) for k in due), return_exceptions=True)
                for key, res in zip(due, results):
                    if isinstance(res, BaseException):
                        self._signatures.pop(key, None)  # tenta de novo na próxima volta
                        if "rate_limited" in str(res):
                            raise res
                details = [r for r in results if isinstance(r, dict)]
            except Exception as exc:
                detail = str(exc)[:180]
                login = type(exc).__name__ == "NotLoggedIn" or ("instagram_session_tokens_missing" in detail and "/accounts/login/" in detail)
                code = "instagram_login_required" if login else "instagram_rate_limited" if ("429" in detail or "rate_limited" in detail) else "capture_failed"
                self._record_error(code, "A sessão do Instagram na aba Internet venceu. Conecte a conta para capturar o Direct." if login else detail)
                raise
            jobs: list[dict[str, Any]] = []
            for thread in details:
                jobs.extend(self._merge_thread(thread, uid))
            jobs.extend(self._pending_media())
            # 1º grava o texto (já está salvo mesmo que a mídia demore ou a pessoa apague)
            self.state.update(capture_error="", capture_detail="", last_capture_at=self._clock())
            self.save()
            seen: set[int] = set()
            unique = [m for m in jobs if not (id(m) in seen or seen.add(id(m)))]
            if unique:
                await asyncio.gather(*(self._save_media(m) for m in unique), return_exceptions=True)
                self.save()
            self.prune()
            self.save()
            return self.archive()

    def _record_error(self, code: str, detail: str) -> None:
        self.state.update(capture_error=code, capture_detail=detail, capture_attempt_at=self._clock())
        self.save()

    def _merge_thread(self, thread: dict[str, Any], uid: str) -> list[dict[str, Any]]:
        tid = str(thread.get("thread_id") or thread.get("thread_fbid") or thread.get("thread_key") or "")
        if not tid:
            return []
        people = [u for u in thread.get("users") or [] if isinstance(u, dict)]
        name = str(thread.get("thread_title") or ", ".join(filter(None, (str(u.get("full_name") or u.get("username") or "") for u in people))) or "conversa")
        threads = self.state.setdefault("threads", {})
        saved = threads.setdefault(tid, {"id": tid, "name": name, "participants": [], "messages": {}})
        saved["name"] = name
        # 2026-12-18: guarda também a foto de perfil (profile_pic_url) para o avatar da conversa na WPF
        old_pics = {str(u.get("id") or ""): str(u.get("pic") or u.get("profile_pic_url") or "") for u in saved.get("participants") or [] if isinstance(u, dict)}
        saved["participants"] = [{"id": str(u.get("id") or u.get("pk") or ""), "username": str(u.get("username") or ""),
                                  "full_name": str(u.get("full_name") or ""),
                                  "pic": str(u.get("profile_pic_url") or old_pics.get(str(u.get("id") or u.get("pk") or ""), ""))} for u in people]
        messages = saved.setdefault("messages", {})
        cutoff = self._clock() - DIRECT_RETENTION_S
        fetched: set[str] = set()
        oldest = None
        jobs: list[dict[str, Any]] = []
        edges = (thread.get("slide_messages") or {}).get("edges") or []
        for edge in edges:
            item = (edge or {}).get("node") or {}
            if not isinstance(item, dict):
                continue
            mid = str(item.get("message_id") or item.get("id") or "")
            if not mid:
                continue
            fetched.add(mid)
            timestamp = float(item.get("timestamp_ms") or 0) / 1000.0
            if timestamp:
                oldest = timestamp if oldest is None else min(oldest, timestamp)
            content = item.get("content") if isinstance(item.get("content"), dict) else {}
            kind = str(content.get("__typename") or item.get("item_type") or "")
            old = messages.get(mid)
            removed = any(marker in kind.lower() for marker in _REMOVED_MARKERS) or item.get("is_deleted") or item.get("is_unsent")
            if removed:
                if old:
                    self._mark_deleted(old)
                continue
            if timestamp and timestamp < cutoff:
                continue
            if old and old.get("deleted"):
                continue
            text = str(item.get("text_body") or content.get("text_body") or "")
            media_kind, media_url = extract_media(item)
            link, link_title = extract_link(item, text)
            sender = item.get("sender") if isinstance(item.get("sender"), dict) else {}
            sender_id = str(sender.get("igid") or (sender.get("user_dict") or {}).get("id") or "")
            msg = dict(old or {})
            msg.update({"id": mid, "from": sender_id, "mine": bool(uid) and sender_id == uid, "text": text or msg.get("text", ""),
                        "type": kind, "timestamp": timestamp or float(msg.get("timestamp") or self._clock()), "deleted": False,
                        "media_kind": media_kind or msg.get("media_kind", ""), "link": link or msg.get("link", ""),
                        "link_title": link_title or msg.get("link_title", "")})
            if media_kind == "audio":
                msg["audio_url"] = media_url
                msg["media_url"] = ""
                msg.setdefault("audio_status", "pendente")
            elif media_url:
                msg["media_url"] = media_url
                msg.setdefault("audio_url", "")
                msg.setdefault("media_status", "pendente")
            else:
                msg.setdefault("audio_url", "")
                msg.setdefault("media_url", "")
            msg.setdefault("audio_status", "")
            msg.setdefault("media_status", "")
            if old is None:
                msg["saved_at"] = self._clock()
            messages[mid] = msg
            if self._needs_media(msg):
                jobs.append(msg)
        # Mensagem que estava salva, cai dentro da janela lida e sumiu: a pessoa apagou (unsend).
        if oldest is not None and len(edges) > 0:
            for mid, msg in messages.items():
                if mid not in fetched and not msg.get("deleted") and float(msg.get("timestamp") or 0) >= oldest:
                    self._mark_deleted(msg)
        return jobs

    def _mark_deleted(self, msg: dict[str, Any]) -> None:
        if not msg.get("deleted"):
            msg["deleted"] = True
            msg["deleted_at"] = self._clock()
        msg["backup_available"] = bool(msg.get("text") or msg.get("audio_file") or msg.get("media_file") or msg.get("link"))

    def _needs_media(self, msg: dict[str, Any]) -> bool:
        if msg.get("deleted"):
            return False
        url = msg.get("audio_url") if msg.get("media_kind") == "audio" else msg.get("media_url")
        if not url:
            return False
        if msg.get("media_kind") == "audio" and msg.get("audio_file"):
            return False
        if msg.get("media_kind") != "audio" and msg.get("media_file"):
            return False
        attempts = int(msg.get("media_attempts") or 0)
        if attempts >= DIRECT_MEDIA_MAX_ATTEMPTS:
            return False
        return self._clock() - float(msg.get("media_attempted_at") or 0) >= DIRECT_MEDIA_RETRY_S or attempts == 0

    def _pending_media(self) -> list[dict[str, Any]]:
        return [m for t in (self.state.get("threads") or {}).values() for m in (t.get("messages") or {}).values() if self._needs_media(m)]

    async def _save_media(self, msg: dict[str, Any]) -> None:
        async with self._media_sem:
            audio = msg.get("media_kind") == "audio"
            status_key = "audio_status" if audio else "media_status"
            url = str(msg.get("audio_url") if audio else msg.get("media_url") or "")
            msg["media_attempts"] = int(msg.get("media_attempts") or 0) + 1
            msg["media_attempted_at"] = self._clock()
            parsed = urlparse(url)
            if parsed.scheme != "https" or not trusted_media_host(parsed.hostname or ""):
                msg[status_key] = "sem_link_baixavel"
                msg["media_attempts"] = DIRECT_MEDIA_MAX_ATTEMPTS
                return
            try:
                status, ctype, data, final_url = await self._download(url)
            except Exception as exc:  # noqa: BLE001
                logger.info("INSTAGRAM_DIRECT_MEDIA_SAVE_FAILED reason=%s", type(exc).__name__)
                msg[status_key] = "download_indisponivel"
                return
            if status != 200 or not data or not trusted_media_host(urlparse(final_url or url).hostname or ""):
                msg[status_key] = "acima_do_limite" if status == 413 else "download_indisponivel"
                return
            mime = (ctype or "").split(";")[0].strip().lower()
            ext = mimetypes.guess_extension(mime) or ""
            ext = {".jpe": ".jpg", ".mpga": ".mp3", ".ogx": ".oga"}.get(ext, ext)
            if not ext:
                ext = Path(parsed.path).suffix.lower() or (".oga" if audio else ".mp4" if msg.get("media_kind") == "video" else ".jpg")
            if audio and ext == ".mp4":
                ext = ".m4a"
            self.media_dir.mkdir(parents=True, exist_ok=True)
            name = hashlib.sha256(str(msg["id"]).encode()).hexdigest() + ext
            target = self.media_dir / name
            tmp = target.with_suffix(target.suffix + ".tmp")
            tmp.write_bytes(data)
            tmp.replace(target)
            if not audio:
                msg["media_file"] = name
                msg[status_key] = "salvo_localmente"
                return
            msg["audio_source_file"] = name
            msg["audio_file"] = name
            msg[status_key] = "salvo_localmente"
            playable = target.with_name(target.stem + ".play.mp3")
            if await self._convert(target, playable):
                msg["audio_file"] = playable.name
                msg["audio_normalized"] = True

    async def normalize_saved_audio(self) -> int:
        """Áudios já guardados (baixinhos, sem normalização): gera a cópia .play.mp3 a partir do original."""
        done = 0
        for thread in list((self.state.get("threads") or {}).values()):
            for msg in list((thread.get("messages") or {}).values()):
                if msg.get("media_kind") != "audio" or msg.get("audio_normalized"):
                    continue
                current = str(msg.get("audio_file") or msg.get("media_file") or "")
                if not current:
                    continue
                stem = Path(current).stem.replace(".play", "")
                source = next((p for p in (self.media_dir / (stem + e) for e in (".oga", ".ogg", ".opus", ".m4a", ".mp4", ".bin", ".mp3"))
                               if p.is_file()), None)
                if source is None:
                    continue
                playable = self.media_dir / (stem + ".play.mp3")
                if await self._convert(source, playable):
                    msg["audio_source_file"] = source.name
                    msg["audio_file"] = playable.name
                    msg["audio_normalized"] = True
                    done += 1
        if done:
            self.save()
        return done

    # ---------- leitura para a interface ----------
    def archive(self) -> dict[str, Any]:
        cutoff = self._clock() - DIRECT_RETENTION_S
        result = []
        for thread in (self.state.get("threads") or {}).values():
            messages = []
            for raw in sorted((thread.get("messages") or {}).values(), key=lambda m: float(m.get("timestamp") or 0)):
                if float(raw.get("timestamp") or 0) < cutoff:
                    continue
                msg = {k: v for k, v in raw.items() if k not in ("media_attempts", "media_attempted_at")}
                mid = msg.get("id", "")
                if msg.get("media_kind") == "audio":
                    if self.audio_path(mid) is not None:
                        msg["audio_play_url"] = f"/api/instagram/directs/{mid}/audio"
                    elif msg.get("audio_url") and not msg.get("deleted"):
                        msg["audio_play_url"] = msg["audio_url"]
                elif msg.get("media_kind") in {"foto", "video"}:
                    if msg.get("media_file") and (self.media_dir / Path(str(msg["media_file"])).name).is_file():
                        msg["media_play_url"] = f"/api/instagram/directs/{mid}/media"
                    elif msg.get("media_url") and not msg.get("deleted"):
                        msg["media_play_url"] = msg["media_url"]
                if msg.get("deleted") and "admintext" in str(msg.get("type") or "").lower():
                    msg["deleted"] = False  # aviso do sistema (ex.: "fulano apagou"), não é a mensagem apagada
                if msg.get("deleted"):
                    msg["backup_available"] = bool(msg.get("text") or msg.get("link") or msg.get("audio_play_url") or msg.get("media_play_url"))
                messages.append(msg)
            if messages:
                people = [{"id": str(u.get("id") or ""), "username": str(u.get("username") or ""), "full_name": str(u.get("full_name") or "")}
                          for u in thread.get("participants") or [] if isinstance(u, dict)]
                item = {"id": thread.get("id", ""), "name": thread.get("name", "conversa"), "participants": people, "messages": messages}
                if self._avatar_source(str(thread.get("id") or "")) or self._avatar_cached(str(thread.get("id") or "")):
                    item["avatar_url"] = f"/api/instagram/directs/avatar/{thread.get('id', '')}"
                result.append(item)
        result.sort(key=lambda t: max((float(m.get("timestamp") or 0) for m in t["messages"]), default=0), reverse=True)
        return {"ok": True, "started_at": self.state.get("started_at"), "last_capture_at": float(self.state.get("last_capture_at") or 0),
                "capture_error": self.state.get("capture_error", ""), "capture_detail": self.state.get("capture_detail", ""),
                "retention_days": int(DIRECT_RETENTION_S / 86400), "threads": result}

    # ---------- foto de perfil das conversas (2026-12-18) ----------
    def _avatar_source(self, thread_id: str) -> str:
        thread = (self.state.get("threads") or {}).get(thread_id) or {}
        for u in thread.get("participants") or []:
            if isinstance(u, dict):
                url = str(u.get("pic") or u.get("profile_pic_url") or "")
                if url.startswith("https://") and trusted_media_host(urlparse(url).hostname or ""):
                    return url
        return ""

    def _avatar_cached(self, thread_id: str) -> Path | None:
        if not thread_id:
            return None
        target = self.media_dir / "avatars" / (hashlib.sha256(thread_id.encode()).hexdigest()[:32] + ".jpg")
        return target if target.is_file() else None

    async def avatar_path(self, thread_id: str) -> Path | None:
        """Foto da conversa: baixa uma vez do CDN do Instagram e guarda em instagram_direct_media/avatars."""
        url = self._avatar_source(thread_id)
        cached = self._avatar_cached(thread_id)
        if cached is not None and (not url or self._clock() - cached.stat().st_mtime < 3 * 86400):
            return cached
        if not url:
            return cached
        try:
            status, ctype, data, final_url = await self._download(url)
        except Exception as exc:  # noqa: BLE001
            logger.info("INSTAGRAM_DIRECT_AVATAR_FAILED reason=%s", type(exc).__name__)
            return cached
        if status != 200 or not data or not ctype.lower().startswith("image/") or not trusted_media_host(urlparse(final_url or url).hostname or ""):
            return cached
        target = self.media_dir / "avatars" / (hashlib.sha256(thread_id.encode()).hexdigest()[:32] + ".jpg")
        target.parent.mkdir(parents=True, exist_ok=True)
        target.write_bytes(data)
        return target

    def _find(self, message_id: str) -> dict[str, Any] | None:
        for thread in (self.state.get("threads") or {}).values():
            msg = (thread.get("messages") or {}).get(message_id)
            if msg:
                return msg
        return None

    def audio_path(self, message_id: str) -> Path | None:
        msg = self._find(message_id)
        if not msg:
            return None
        for key in ("audio_file", "audio_source_file", "media_file"):
            name = str(msg.get(key) or "")
            if name and Path(name).suffix.lower() in _AUDIO_EXT:
                candidate = self.media_dir / Path(name).name
                if candidate.is_file():
                    return candidate
        return None

    def media_info(self, message_id: str) -> tuple[Path, str] | None:
        msg = self._find(message_id)
        if not msg or not msg.get("media_file"):
            return None
        candidate = self.media_dir / Path(str(msg["media_file"])).name
        return (candidate, str(msg.get("media_kind") or "")) if candidate.is_file() else None


__all__ = ["DirectArchive", "DIRECT_POLL_INTERVAL_S", "DIRECT_RETENTION_S", "extract_link", "extract_media", "trusted_media_host"]
