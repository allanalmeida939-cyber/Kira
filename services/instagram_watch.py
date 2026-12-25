"""Vigia de seguidores do Instagram (2026-11-14, pedido do usuário).

"Kira, fica de olho no @fulana": a cada 10 minutos, um serviço pequeno pega as listas de SEGUIDORES e SEGUINDO desse
perfil (pela API web do Instagram, com o login do usuário no navegador da Kira — sem abrir página), compara com a vez
anterior e manda as novidades no WhatsApp do usuário (conversa dele) e no celular:
  "@x começou a seguir @fulana"  /  "@x começou a seguir @fulana e @fulana seguiu de volta"
  "@fulana começou a seguir @y"  /  "@fulana começou a seguir @y (que já seguia @fulana)"
A primeira olhada só guarda as listas (não avisa nada). Estado em data/instagram_vigia.json (fora do git).
"""

from __future__ import annotations

import asyncio
import json
import logging
import random
import time
from collections.abc import Awaitable, Callable
from pathlib import Path
from typing import Any

import httpx

logger = logging.getLogger("kira.app.instagram_watch")
STATE_FILE = Path(__file__).resolve().parents[1] / "data" / "instagram_vigia.json"
EVERY_S = 300.0  # 2026-11-15 (o usuário): "seguindo" é a prioridade, a cada 5 min
FOLLOWERS_EVERY_S = 1800.0
BLOCK_WAIT_S = 1800.0  # IG limitou a leitura das listas (302/429): espera antes de tentar de novo  # seguidores do perfil: leitura secundária, a cada 30 min
MAX_LIST = 5000  # perfis enormes: para de paginar aqui (evita bloqueio e peso)
APP_ID = "936619743392459"
UA = "Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/124.0 Safari/537.36"

Cookies = Callable[[], Awaitable[list[dict[str, Any]]]]
Notify = Callable[[str], Awaitable[None]]


class InstagramError(RuntimeError):
    pass


class InstagramApi:
    """Leitura das listas pela API web, com os cookies do login do usuário."""

    def __init__(self, cookies: Cookies) -> None:
        self._cookies = cookies

    async def _client(self) -> httpx.AsyncClient:
        jar = {c["name"]: c["value"] for c in await self._cookies() if "instagram.com" in str(c.get("domain", ""))}
        if not jar.get("sessionid"):
            raise InstagramError("O Instagram não está logado no navegador da Kira. Entre na aba Internet e faça login.")
        headers = {"User-Agent": UA, "X-IG-App-ID": APP_ID, "X-CSRFToken": jar.get("csrftoken", ""),
                   "Referer": "https://www.instagram.com/", "X-Requested-With": "XMLHttpRequest"}
        return httpx.AsyncClient(base_url="https://www.instagram.com", headers=headers, cookies=jar, timeout=25.0)

    async def user_id(self, client: httpx.AsyncClient, username: str) -> tuple[str, bool]:
        """Id do perfil: 1) web_profile_info, 2) busca do Instagram, 3) id escrito na página do perfil (2026-11-14:
        o 1º passou a responder 404 mesmo logado)."""
        r = await client.get("/api/v1/users/web_profile_info/", params={"username": username})
        if r.status_code == 200 and "json" in r.headers.get("content-type", ""):
            user = (r.json().get("data") or {}).get("user") or {}
            if user.get("id"):
                return str(user["id"]), bool(user.get("is_private")) and not bool(user.get("followed_by_viewer"))
        logger.info("INSTAGRAM_LOOKUP step=profile_info status=%s type=%s", r.status_code, r.headers.get("content-type", "")[:30])
        r = await client.get("/web/search/topsearch/", params={"query": username, "context": "blended"})
        logger.info("INSTAGRAM_LOOKUP step=search status=%s type=%s body=%s", r.status_code, r.headers.get("content-type", "")[:30], r.text[:120].replace(chr(10), " "))
        if r.status_code == 200 and "json" in r.headers.get("content-type", ""):
            for item in r.json().get("users") or []:
                u = item.get("user") or {}
                if str(u.get("username", "")).lower() == username:
                    uid = str(u.get("pk") or u.get("pk_id") or u.get("id") or "")
                    if uid:
                        return uid, bool(u.get("is_private")) and not bool((u.get("friendship_status") or {}).get("following"))
        r = await client.get(f"/{username}/", headers={"Accept": "text/html"})
        logger.info("INSTAGRAM_LOOKUP step=page status=%s len=%d login=%s", r.status_code, len(r.text), "require_login" in r.text or "/accounts/login" in r.text)
        import re as _re
        found = _re.search(r'"profile_id":"(\d+)"|"profilePage_(\d+)"|"user_id":"(\d+)"', r.text)
        if found:
            return next(g for g in found.groups() if g), False
        if r.status_code in (401, 403) or "require_login" in r.text:
            raise InstagramError("O Instagram pediu login de novo no navegador da Kira.")
        raise InstagramError(f"Não achei o perfil @{username}.")

    async def _list(self, client: httpx.AsyncClient, uid: str, kind: str) -> set[str]:
        names: set[str] = set()
        max_id = ""
        while len(names) < MAX_LIST:
            params = {"count": 100, **({"max_id": max_id} if max_id else {})}
            r = await client.get(f"/api/v1/friendships/{uid}/{kind}/", params=params)
            if r.status_code != 200:
                raise InstagramError(f"O Instagram recusou a lista ({r.status_code}).")
            data = r.json()
            names.update(str(u.get("username")) for u in data.get("users") or [] if u.get("username"))
            max_id = str(data.get("next_max_id") or "")
            if not max_id:
                break
            await asyncio.sleep(1.2 + random.random())  # devagar, como gente rolando a lista
        return names

    async def lists(self, username: str) -> dict[str, Any]:
        async with await self._client() as client:
            uid, private = await self.user_id(client, username)
            if private:
                raise InstagramError(f"@{username} é privado e você não segue: o Instagram não mostra as listas.")
            followers = await self._list(client, uid, "followers")
            following = await self._list(client, uid, "following")
        return {"id": uid, "followers": followers, "following": following}


def _count(text: str) -> int:
    """'1.234', '1,2 mil', '12.5K' -> número."""
    import re as _re
    t = text.strip().lower().replace(" ", "")
    mult = 1
    if t.endswith(("mil", "k")):
        mult, t = 1000, t.rstrip("mil").rstrip("k")
    elif t.endswith(("mi", "m")):
        mult, t = 1_000_000, t.rstrip("mi").rstrip("m")
    if mult > 1:
        return int(float(t.replace(",", ".")) * mult)
    return int(_re.sub(r"[^0-9]", "", t) or 0)


async def following_via_api_slow(cookies: Cookies, uid: str, *, cap: int = 2000) -> list[str]:
    """3ª forma (2026-11-22): mesma API do site, mas em páginas pequenas (12) e pausas maiores, como alguém rolando
    devagar no celular. O Instagram entrega pedaços diferentes da lista em ritmos diferentes, então completa as outras."""
    return await following_via_api(cookies, uid, cap=cap, page=12, pause=(2.5, 4.0))


async def following_via_api(cookies: Cookies, uid: str, *, cap: int = 2000, page: int = 50, pause: tuple[float, float] = (1.5, 1.5)) -> list[str]:
    """2ª forma (2026-11-22): a lista de "seguindo" pela API do app web (friendships/{id}/following), devagar, com o
    login do usuário. Devolve na ordem do Instagram (mais recentes primeiro)."""
    api = InstagramApi(cookies)
    out: list[str] = []
    async with await api._client() as client:
        max_id = ""
        while len(out) < cap:
            params = {"count": page, **({"max_id": max_id} if max_id else {})}
            r = await client.get(f"/api/v1/friendships/{uid}/following/", params=params)
            if r.status_code != 200 or "json" not in r.headers.get("content-type", ""):
                raise InstagramError(f"api {r.status_code}")
            data = r.json()
            out += [str(u.get("username")) for u in data.get("users") or [] if u.get("username") and str(u.get("username")) not in out]
            max_id = str(data.get("next_max_id") or "")
            if not max_id:
                break
            await asyncio.sleep(pause[0] + random.random() * pause[1])
    return out


async def following_via_mobile(cookies: Cookies, uid: str, *, cap: int = 2000) -> list[str]:
    """3ª forma (2026-11-22): o servidor do aplicativo de celular (i.instagram.com), com o mesmo login, outro caminho e
    outro ritmo; o GraphQL do site passou a responder 302."""
    jar = {c["name"]: c["value"] for c in await cookies() if "instagram.com" in str(c.get("domain", ""))}
    if not jar.get("sessionid"):
        raise InstagramError("sem login")
    headers = {"User-Agent": "Instagram 309.1.0.41.113 Android (30/11; 420dpi; 1080x2220; samsung; SM-A515F; a51; exynos9611; pt_BR; 541635890)",
               "X-IG-App-ID": "567067343352427", "X-CSRFToken": jar.get("csrftoken", ""), "Accept-Language": "pt-BR"}
    out: list[str] = []
    async with httpx.AsyncClient(base_url="https://i.instagram.com", headers=headers, cookies=jar, timeout=25.0) as client:
        max_id = ""
        while len(out) < cap:
            params = {"count": 100, "search_surface": "follow_list_page", **({"max_id": max_id} if max_id else {})}
            r = await client.get(f"/api/v1/friendships/{uid}/following/", params=params)
            if r.status_code != 200 or "json" not in r.headers.get("content-type", ""):
                raise InstagramError(f"mobile {r.status_code}")
            data = r.json()
            out += [str(u.get("username")) for u in data.get("users") or [] if u.get("username") and str(u.get("username")) not in out]
            max_id = str(data.get("next_max_id") or "")
            if not max_id:
                break
            await asyncio.sleep(2.5 + random.random() * 2)
    return out


async def following_via_graphql(cookies: Cookies, uid: str, *, cap: int = 2000) -> list[str]:
    """3ª forma (2026-11-22): a consulta GraphQL do site (edge_follow), outro caminho do Instagram, também com pausas."""
    import json as _json

    api = InstagramApi(cookies)
    out: list[str] = []
    async with await api._client() as client:
        after = ""
        while len(out) < cap:
            variables = {"id": uid, "include_reel": False, "fetch_mutual": False, "first": 50, **({"after": after} if after else {})}
            r = await client.get("/graphql/query/", params={"query_hash": "d04b0a864b4b54837c0d870b0e77e076", "variables": _json.dumps(variables)})
            if r.status_code != 200 or "json" not in r.headers.get("content-type", ""):
                raise InstagramError(f"graphql {r.status_code}")
            edge = (((r.json().get("data") or {}).get("user") or {}).get("edge_follow") or {})
            out += [str(e["node"]["username"]) for e in edge.get("edges") or [] if e.get("node", {}).get("username") and e["node"]["username"] not in out]
            page = edge.get("page_info") or {}
            if not page.get("has_next_page"):
                break
            after = str(page.get("end_cursor") or "")
            await asyncio.sleep(2 + random.random() * 2)
    return out


async def read_totals(cookies: Cookies, username: str) -> dict[str, int]:
    """SEGUNDA forma de ler (2026-11-22): só os totais (seguidores/seguindo), numa chamada leve com o login do usuário.
    Usada quando a leitura pela aba escondida falha (ela estava dando tempo esgotado em toda volta) e para conferir.
    1) web_profile_info; 2) a própria página do perfil (o texto "X seguidores, Y seguindo" que o Instagram escreve)."""
    import re as _re
    api = InstagramApi(cookies)
    async with await api._client() as client:
        r = await client.get("/api/v1/users/web_profile_info/", params={"username": username})
        if r.status_code == 200 and "json" in r.headers.get("content-type", ""):
            user = (r.json().get("data") or {}).get("user") or {}
            fol = (user.get("edge_followed_by") or {}).get("count")
            fng = (user.get("edge_follow") or {}).get("count")
            if fol is not None and fng is not None:
                return {"followers": int(fol), "following": int(fng)}
        r = await client.get(f"/{username}/", headers={"Accept": "text/html"})
        m = _re.search(r'content="([\d.,]+\s*[kKmM]?(?:\s*mil|\s*mi)?)\s+(?:Followers|seguidores)\s*,\s*([\d.,]+\s*[kKmM]?(?:\s*mil|\s*mi)?)\s+(?:Following|seguindo)', r.text)
        if m:
            return {"followers": _count(m.group(1)), "following": _count(m.group(2))}
    return {}


class BrowserInstagramApi:
    """Lê as listas abrindo a lista de seguidores/seguindo numa aba escondida do navegador da Kira e guardando o que o
    próprio Instagram carrega enquanto a lista rola (2026-11-14: a consulta direta passou a responder 404/sem login)."""

    def __init__(self, run_page: Callable[..., Awaitable[Any]]) -> None:
        self._run_page = run_page

    async def lists(self, username: str, deep: bool = False, kinds: tuple[str, ...] = ("followers", "following"), topo_only: bool = False) -> dict[str, Any]:
        stall_max, wait_ms = (25, 2600) if deep else (8, 1300)

        async def work(page: Any) -> dict[str, Any]:
            got: dict[str, set[str]] = {"followers": set(), "following": set()}
            totals: dict[str, int] = {"followers": 0, "following": 0}
            ids: list[str] = []
            next_id: dict[str, str] = {}
            order: dict[str, list[str]] = {"followers": [], "following": []}

            blocked: set[str] = set()

            async def on_response(resp: Any) -> None:
                url = resp.url
                kind = "followers" if "/followers/" in url else "following" if "/following/" in url else ""
                if "/api/v1/friendships/" not in url or not kind:
                    return
                if resp.status in (301, 302, 401, 403, 429):
                    blocked.add(kind)
                    logger.info("INSTAGRAM_LIST_BLOCKED kind=%s status=%s para=%s", kind, resp.status, str((resp.headers or {}).get("location", ""))[:120])
                    return
                try:
                    data = await resp.json()
                except Exception as exc:  # noqa: BLE001
                    logger.info("INSTAGRAM_FRIENDSHIP_PARSE_FAILED status=%s reason=%s", resp.status, type(exc).__name__)
                    if resp.status in (301, 302, 401, 403, 429) and kind:
                        blocked.add(kind)  # o IG redirecionou/negou a lista: leitura limitada, não insistir
                    return
                logger.debug("INSTAGRAM_FRIENDSHIP status=%s users=%d next=%s", resp.status, len(data.get("users") or []), bool(data.get("next_max_id")))
                for u in data.get("users") or []:
                    name = str(u.get("username") or "")
                    if name and name not in got[kind]:
                        order[kind].append(name)
                got[kind].update(str(u.get("username")) for u in data.get("users") or [] if u.get("username"))
                next_id[kind] = str(data.get("next_max_id") or "")
                part = url.split("/friendships/")[1].split("/")[0]
                if part.isdigit() and part not in ids:
                    ids.append(part)

            page.on("response", lambda r: asyncio.ensure_future(on_response(r)))
            await page.goto(f"https://www.instagram.com/{username}/", wait_until="domcontentloaded")
            await page.wait_for_timeout(2500)
            if "/accounts/login" in page.url:
                raise InstagramError("O Instagram pediu login de novo no navegador da Kira.")
            if await page.locator("text=Esta conta é privada").count() or await page.locator("text=This account is private").count():
                raise InstagramError(f"@{username} é privado e você não segue: o Instagram não mostra as listas.")
            prof = {}
            try:  # foto e nome para o painel (foto vira data: URL; o link do Instagram expira)
                prof = await page.evaluate("""async () => { const m = n => document.querySelector(`meta[property='${n}']`)?.content || '';
                    let pic = ''; try { const r = await fetch(m('og:image')); const b = await r.blob();
                    pic = await new Promise(ok => { const f = new FileReader(); f.onload = () => ok(f.result); f.readAsDataURL(b); }); } catch (e) {}
                    return { name: (m('og:title').split('(')[0] || '').trim(), pic }; }""") or {}
            except Exception:  # noqa: BLE001
                prof = {}
            uid = ""
            try:  # id do perfil pelo próprio site (aba logada): permite pedir a lista em páginas, sem rolar (2026-11-15)
                uid = await page.evaluate("""async (name) => {
                    try { const r = await fetch(`/api/v1/users/web_profile_info/?username=${name}`, { credentials: 'include',
                        headers: { 'X-IG-App-ID': '936619743392459', 'X-Requested-With': 'XMLHttpRequest' } });
                        if (r.ok) { const j = await r.json(); const id = j?.data?.user?.id; if (id) return String(id); } } catch (e) {}
                    const m = document.documentElement.innerHTML.match(/"profile_id":"(\\d+)"|"page_id":"profilePage_(\\d+)"/);
                    return m ? (m[1] || m[2]) : ''; }""", username) or ""
            except Exception:  # noqa: BLE001
                uid = ""
            if uid and uid not in ids:
                ids.append(uid)
            logger.info("INSTAGRAM_UID found=%s uid=%s", bool(uid), uid)
            for kind in ("followers", "following"):
                import re as _re
                word = "seguidores" if kind == "followers" else "seguindo"
                # 2026-11-14: os números deixaram de ser links; o clique é no texto "610 seguidores" / "479 seguindo"
                link = page.locator(f'a[href="/{username}/{kind}/"]').first
                if not await link.count():
                    link = page.get_by_text(_re.compile(rf"\d[\d.,]*\s*(mil\s*)?{word}", _re.I)).first
                if not await link.count():
                    try:  # diagnóstico: o que a aba estava mostrando
                        await page.screenshot(path=str(Path(__file__).resolve().parents[1] / "runtime" / "ig_debug.png"))
                        logger.info("INSTAGRAM_PAGE_NO_LINK url=%s links=%s", page.url, await page.evaluate(
                            "() => [...document.querySelectorAll('a[href*=follow]')].map(a => a.getAttribute('href')).slice(0, 6)"))
                    except Exception:  # noqa: BLE001
                        pass
                    if kind == "followers":
                        raise InstagramError(f"Não achei o perfil @{username}.")
                    continue
                label = (await link.inner_text()).replace(".", "").replace(",", "")
                digits = "".join(ch for ch in label if ch.isdigit())
                target = int(digits) * (1000 if "mil" in label.lower() else 1) if digits else 0
                totals[kind] = target
                if kind not in kinds:
                    continue  # só o total (ex.: leitura de 5 em 5 min é só "seguindo")
                await link.click()
                await page.wait_for_timeout(2500)
                if topo_only:  # leitura leve de 5 em 5 min: só a 1ª página (os mais recentes), um pedido só
                    await page.keyboard.press("Escape")
                    await page.wait_for_timeout(500)
                    continue
                # caminho rápido (2026-11-15): a lista aberta revela o id verdadeiro e a 1ª página; o resto vem direto, sem rolar
                real = next((i for i in ids if i), "")
                if real and next_id.get(kind):
                    started = time.monotonic()
                    next_id[kind] = await self._continue_pages(page, real, kind, got[kind], next_id[kind], target, order[kind])
                    logger.info("INSTAGRAM_FAST_READ kind=%s got=%d/%d secs=%.1f uid_ok=%s", kind, len(got[kind]), target,
                                time.monotonic() - started, real == uid)
                    if not next_id.get(kind) or len(got[kind]) >= 0.97 * target:
                        await page.keyboard.press("Escape")
                        await page.wait_for_timeout(600)
                        continue  # lista lida sem rolar
                still, last = 0, -1
                # rola até chegar perto do total do perfil; parada longa (8 voltas sem nada novo) = fim da lista
                while kind not in blocked and still < stall_max and len(got[kind]) < MAX_LIST and (not target or len(got[kind]) < target):
                    await page.evaluate("""() => { const d = document.querySelector('div[role=dialog]'); if (!d) return;
                        const box = [...d.querySelectorAll('div')].find(e => e.scrollHeight > e.clientHeight + 20 && getComputedStyle(e).overflowY !== 'visible');
                        if (box) box.scrollTop = box.scrollHeight; }""")
                    if deep and still and still % 5 == 0:  # lista travou: sobe um pouco e desce de novo (o IG volta a carregar)
                        await page.evaluate("""() => { const d = document.querySelector('div[role=dialog]'); if (!d) return;
                            const box = [...d.querySelectorAll('div')].find(e => e.scrollHeight > e.clientHeight + 20 && getComputedStyle(e).overflowY !== 'visible');
                            if (box) box.scrollTop = Math.max(0, box.scrollHeight - 2500); }""")
                        await page.wait_for_timeout(1500)
                    await page.wait_for_timeout(wait_ms + int(random.random() * 900))
                    # nomes só da resposta da lista de verdade: a janela pode mostrar "Sugestões para você" (2026-11-15)
                    still = still + 1 if len(got[kind]) == last else 0
                    last = len(got[kind])
                await page.keyboard.press("Escape")
                await page.wait_for_timeout(800)
                if deep and ids and target and len(got[kind]) < 0.97 * target:
                    next_id[kind] = await self._continue_pages(page, ids[0], kind, got[kind], next_id.get(kind, ""), target, order[kind])
            # o IG só entrega ~200 da lista de quem não é você, do mais recente ao mais antigo; "fim" = ele disse que acabou
            return {"id": ids[0] if ids else "", "followers": got["followers"], "following": got["following"], "totais": totals,
                    "fim": {k: bool(totals[k]) and not next_id.get(k) for k in totals}, "topo": {k: order[k][:40] for k in order}, "ordem": {k: list(order[k]) for k in order},
                    "nome": str(prof.get("name") or ""), "foto": str(prof.get("pic") or "")[:400000], "bloqueado": sorted(blocked), "so_topo": topo_only}

        return await self._run_page(work, 1500.0 if deep else 300.0)

    async def still_listed(self, username: str, uid: str, kind: str, names: list[str]) -> dict[str, bool | None]:
        """Para cada @ da lista guardada: ainda está em "seguindo" (ou "seguidores")? Usa a busca dentro da lista,
        um pedido pequeno por nome e devagar (2026-11-16: a lista inteira vinha bloqueada e só 55 de 192 lidos).
        True = ainda está; False = saiu; None = não deu para conferir (o Instagram limitou: para na hora)."""

        async def work(page: Any) -> dict[str, bool | None]:
            await page.goto(f"https://www.instagram.com/{username}/", wait_until="domcontentloaded")
            await page.wait_for_timeout(2000 + int(random.random() * 1500))
            if "/accounts/login" in page.url:
                raise InstagramError("O Instagram pediu login de novo no navegador da Kira.")
            out: dict[str, bool | None] = {}
            for index, name in enumerate(names):
                res = await page.evaluate("""async ([uid, kind, name]) => {
                    const csrf = (document.cookie.match(/csrftoken=([^;]+)/) || [])[1] || '';
                    const q = new URLSearchParams({ count: '12', query: name, search_surface: 'follow_list_page' });
                    try {
                        const r = await fetch(`/api/v1/friendships/${uid}/${kind}/?${q}`, { credentials: 'include', redirect: 'manual',
                            headers: { 'X-IG-App-ID': '936619743392459', 'X-CSRFToken': csrf, 'X-Requested-With': 'XMLHttpRequest' } });
                        if (!r.ok) return { status: r.status || 302 };
                        const j = await r.json();
                        return { status: 200, users: (j.users || []).map(u => String(u.username || '').toLowerCase()) };
                    } catch (e) { return { status: 0 }; }
                }""", [uid, kind, name])
                if res.get("status") != 200:
                    logger.info("INSTAGRAM_CHECK_BLOCKED kind=%s status=%s feitos=%d", kind, res.get("status"), index)
                    break
                out[name] = name.lower() in (res.get("users") or [])
                await page.wait_for_timeout(2500 + int(random.random() * 2500))
            return out

        return await self._run_page(work, 60.0 + 7.0 * len(names))

    FOLLOWING_METHODS = ("paginas_grandes", "app", "busca_letras", "paginas_pequenas", "graphql")

    async def following_multi(self, username: str, uid: str, methods: tuple[str, ...] = FOLLOWING_METHODS) -> dict[str, Any]:
        """2026-11-29 (o usuário): 5 formas DIFERENTES de ler o "seguindo", todas de dentro da aba logada (as de fora, por
        httpx, falhavam sempre com "api 200": o Instagram devolvia a página de login). O Instagram esconde partes
        diferentes da lista em cada caminho; juntando as 5 a lista fica completa (ou quase). Para tudo no primeiro
        302/429 (o Instagram limitou): melhor ler menos do que ser bloqueado.
        Devolve {"por_forma": {forma: [nomes na ordem]}, "bloqueado": bool}."""

        async def work(page: Any) -> dict[str, Any]:
            await page.goto(f"https://www.instagram.com/{username}/", wait_until="domcontentloaded")
            await page.wait_for_timeout(2000 + int(random.random() * 1500))
            if "/accounts/login" in page.url:
                raise InstagramError("O Instagram pediu login de novo no navegador da Kira.")
            out: dict[str, list[str]] = {}
            blocked = False
            for method in methods:
                res = await page.evaluate("""async ([uid, method]) => {
                    const csrf = (document.cookie.match(/csrftoken=([^;]+)/) || [])[1] || '';
                    const H = { 'X-IG-App-ID': '936619743392459', 'X-CSRFToken': csrf, 'X-Requested-With': 'XMLHttpRequest', 'X-ASBD-ID': '129477' };
                    const sleep = (ms) => new Promise(ok => setTimeout(ok, ms + Math.random() * ms * 0.6));
                    const names = [];
                    const add = (list) => { for (const n of list) { const u = String(n || '').toLowerCase(); if (u && !names.includes(u)) names.push(u); } };
                    async function get(url) {
                        const r = await fetch(url, { credentials: 'include', redirect: 'manual', headers: H });
                        if (!r.ok) return { status: r.status || 302 };
                        try { return { status: 200, json: await r.json() }; } catch (e) { return { status: 0 }; }
                    }
                    async function pages(count, surface) {
                        let maxId = '';
                        for (let i = 0; i < 40; i++) {
                            const q = new URLSearchParams({ count: String(count) });
                            if (surface) q.set('search_surface', surface);
                            if (maxId) q.set('max_id', maxId);
                            const r = await get(`/api/v1/friendships/${uid}/following/?${q}`);
                            if (r.status !== 200) return r.status;
                            add((r.json.users || []).map(u => u.username));
                            maxId = r.json.next_max_id || '';
                            if (!maxId) return 200;
                            await sleep(1400);
                        }
                        return 200;
                    }
                    let status = 200;
                    try {
                        if (method === 'paginas_grandes') status = await pages(50, 'follow_list_page');
                        else if (method === 'paginas_pequenas') status = await pages(12, 'follow_list_page');
                        else if (method === 'app') status = await pages(100, '');
                        else if (method === 'graphql') {
                            let after = '';
                            for (let i = 0; i < 40; i++) {
                                const v = { id: uid, include_reel: false, fetch_mutual: false, first: 50 };
                                if (after) v.after = after;
                                const r = await get(`/graphql/query/?query_hash=d04b0a864b4b54837c0d870b0e77e076&variables=${encodeURIComponent(JSON.stringify(v))}`);
                                if (r.status !== 200) { status = r.status; break; }
                                const e = (((r.json.data || {}).user || {}).edge_follow) || {};
                                add((e.edges || []).map(x => (x.node || {}).username));
                                if (!(e.page_info || {}).has_next_page) break;
                                after = (e.page_info || {}).end_cursor || '';
                                await sleep(1600);
                            }
                        } else if (method === 'busca_letras') {
                            // a busca dentro da lista acha contas que a lista rolada esconde
                            for (const ch of 'aeiosrnmltcdubgphfvjkqzxwy0123456789_.') {
                                const q = new URLSearchParams({ count: '50', query: ch, search_surface: 'follow_list_page' });
                                const r = await get(`/api/v1/friendships/${uid}/following/?${q}`);
                                if (r.status !== 200) { status = r.status; break; }
                                add((r.json.users || []).map(u => u.username));
                                await sleep(1700);
                            }
                        }
                    } catch (e) { status = 0; }
                    return { status, names };
                }""", [uid, method])
                out[method] = list(res.get("names") or [])
                logger.info("INSTAGRAM_FOLLOWING_FORMA via=%s status=%s leu=%d", method, res.get("status"), len(out[method]))
                # GraphQL do site responde 302 desde 2026-11 (caminho desativado, não é bloqueio): só pula essa forma
                if res.get("status") in (301, 302, 401, 403, 429) and not (method == "graphql" and res.get("status") in (301, 302)):
                    blocked = True
                    break
                await page.wait_for_timeout(3000 + int(random.random() * 3000))
            return {"por_forma": out, "bloqueado": blocked}

        return await self._run_page(work, 900.0)

    @staticmethod
    async def _continue_pages(page: Any, uid: str, kind: str, got: set[str], max_id: str, target: int, order: list[str] | None = None) -> str:
        """A rolagem parou antes do fim: pede as páginas seguintes de dentro da aba logada, devagar (2026-11-15)."""
        stalls = 0
        for _ in range(80):
            if len(got) >= target or stalls >= 3:
                break
            res = await page.evaluate("""async ([uid, kind, maxId]) => {
                const csrf = (document.cookie.match(/csrftoken=([^;]+)/) || [])[1] || '';
                const q = new URLSearchParams({ count: '25', search_surface: 'follow_list_page' });
                if (maxId) q.set('max_id', maxId);
                try {
                    const r = await fetch(`/api/v1/friendships/${uid}/${kind}/?${q}`, { credentials: 'include', headers: {
                        'X-IG-App-ID': '936619743392459', 'X-CSRFToken': csrf, 'X-Requested-With': 'XMLHttpRequest', 'X-ASBD-ID': '129477' } });
                    if (!r.ok) return { status: r.status };
                    const j = await r.json();
                    return { status: 200, users: (j.users || []).map(u => u.username), next: j.next_max_id || '' };
                } catch (e) { return { status: 0, err: String(e).slice(0, 120) }; }
            }""", [uid, kind, max_id])
            before = len(got)
            for u in res.get("users") or []:
                if u and u not in got and order is not None:
                    order.append(u)
            got.update(u for u in res.get("users") or [] if u)
            logger.info("INSTAGRAM_PAGE_FETCH kind=%s status=%s total=%d err=%s", kind, res.get("status"), len(got), res.get("err", ""))
            if res.get("status") != 200:
                return max_id
            stalls = stalls + 1 if len(got) == before else 0
            max_id = str(res.get("next") or "")
            if not max_id:
                return ""
            await page.wait_for_timeout(1500 + int(random.random() * 1200))
        return max_id


def diff_messages(user: str, before: dict[str, Any], now: dict[str, Any]) -> list[str]:
    """Frases das novidades (só quem entrou nas listas)."""
    # "ever_*" = todo mundo que já apareceu: conta que some e volta na lista (o Instagram esconde algumas) não vira aviso
    old_f = set(before.get("followers") or []) | set(before.get("ever_followers") or [])
    old_g = set(before.get("following") or []) | set(before.get("ever_following") or [])
    new_f, new_g = set(now["followers"]), set(now["following"])
    out = []
    for x in sorted(new_f - old_f):
        back = " e @{u} seguiu de volta".format(u=user) if x in new_g and x not in old_g else ""
        out.append(f"@{x} começou a seguir @{user}{back}.")
    for y in sorted(new_g - old_g):
        if y in new_f - old_f:
            continue  # já contado como "seguiu de volta"
        extra = f" (@{y} já seguia @{user})" if y in old_f else ""
        out.append(f"@{user} começou a seguir @{y}{extra}.")
    return out


def lost_messages(user: str, before: dict[str, Any], now: dict[str, Any], totals: dict[str, Any]) -> list[str]:
    """Quem saiu da lista. A lista do IG é uma janela dos mais recentes: quem só "caiu do fim" porque entrou gente nova
    no topo não conta; só quem sumiu do meio, e só quando o total do perfil diminuiu."""
    out: list[str] = []
    old_tot = before.get("totais") or {}
    for k in ("followers", "following"):
        drop = int(old_tot.get(k) or 0) - int(totals.get(k) or 0)
        if drop <= 0:
            continue
        old_order = list((before.get("ordem") or {}).get(k) or sorted(before.get(k) or []))
        now_set = set(now[k])
        entered = len(now_set - set(old_order))
        safe = len(old_order) - entered - 2  # posições do fim que podem ter só "caído" da janela
        if len(now_set) >= 0.97 * int(totals.get(k) or 0):  # lista inteira (a própria conta): quem sumiu saiu mesmo
            safe = len(old_order)
        gone = [x for i, x in enumerate(old_order) if x not in now_set and (i < safe or not (before.get("ordem") or {}).get(k))]
        gone = gone[:drop] if len(gone) >= drop else gone
        for x in gone:
            out.append(f"@{user} deixou de seguir @{x}." if k == "following" else f"@{x} deixou de seguir @{user}.")
        if len(gone) < drop:
            label = "seguindo" if k == "following" else "seguidores"
            out.append(f"@{user}: {label} foi de {old_tot.get(k)} para {totals.get(k)} "
                       f"({drop - len(gone)} saiu de uma parte da lista que o Instagram não mostra).")
    return out


PENDING_BATCH = 20
CREDIT_TTL_S = 24 * 3600.0  # total subiu: vale por 24 h para achar quem entrou (3 h perdia o 161 -> 164, 2026-11-26)
TOP_WINDOW = 8  # "seguindo" vem do mais recente ao mais antigo: quem entrou aparece no topo
REPEAT_WINDOW_S = 72 * 3600.0  # o mesmo aviso não se repete dentro de 3 dias
PENDING_MAX_S = 48 * 3600.0  # conferência de uma queda: desiste em 12 h  # quantos @ conferir por volta (devagar: o Instagram limita quem pede demais)


def total_change_messages(user: str, old: dict[str, Any], new: dict[str, Any]) -> list[tuple[str, int, int]]:
    """(tipo, antes, agora) para cada total que DIMINUIU (seguindo ou seguidores)."""
    out = []
    for k in ("following", "followers"):
        a, b = int(old.get(k) or 0), int(new.get(k) or 0)
        if a and b and b < a:
            out.append((k, a, b))
    return out


class InstagramWatch:
    def __init__(self, api: InstagramApi, notify: Notify, *, state_file: Path = STATE_FILE, clock=time.time) -> None:
        self._api, self._notify, self._file, self._clock = api, notify, state_file, clock
        self._lock = asyncio.Lock()
        self.totals_reader: Callable[[str], Awaitable[dict[str, int]]] | None = None  # segunda forma (read_totals)

    extra_following: list = []  # outras formas de ler o "seguindo" (API do site, servidor do app) — kira_app liga

    async def _complete_following(self, user: str, info: dict[str, Any], lists: dict[str, Any]) -> dict[str, Any]:
        """2026-11-22 (o usuário): 3 formas diferentes de ler o "seguindo". A leitura pela aba escondida costuma vir incompleta
        (144 de 170); aqui as outras formas completam, em ordem que alterna a cada volta (padrão menos repetitivo para o
        Instagram não bloquear). Junta tudo e marca o fim da lista quando fecha o total."""
        total = int((lists.get("totais") or {}).get("following") or (info.get("totais") or {}).get("following") or 0)
        have = set(lists.get("following") or set())
        uid = str(lists.get("id") or info.get("id") or "")
        if not uid or (total and len(have) >= total):
            return lists
        # 2026-11-29: as 5 formas de dentro da aba logada. Rodam quando a lista está incompleta, no máximo a cada
        # 40 min (ou 15 min se o total subiu e ainda não se sabe quem entrou), para o Instagram não bloquear.
        multi = getattr(self._api, "following_multi", None)
        credit_n = int(((info.get("credito") or {}).get("following") or {}).get("n") or 0)
        gap = 900.0 if credit_n > 0 else 2400.0
        if multi is not None and self._clock() - float(info.get("multi_at") or 0) >= gap:
            info["multi_at"] = self._clock()
            saved = self._load()  # info é uma cópia: o horário vai direto para o arquivo (o registro salvo é lido depois)
            if user in saved:
                saved[user]["multi_at"] = info["multi_at"]
                self._save(saved)
            try:
                res = await multi(user, uid)
            except Exception as exc:  # noqa: BLE001
                logger.info("INSTAGRAM_FOLLOWING_MULTI_FAILED reason=%s", str(exc)[:80])
                res = {}
            por_forma = res.get("por_forma") or {}
            if res.get("bloqueado"):  # o Instagram limitou: as 5 formas descansam 2 h (insistir prolonga o bloqueio)
                saved = self._load()
                if user in saved:
                    saved[user]["multi_at"] = self._clock() + 7200.0
                    self._save(saved)
            before_n = len(have)
            order = list((lists.get("ordem") or {}).get("following") or [])
            for forma, names in por_forma.items():
                new_here = [n for n in names if n not in have]
                have |= set(names)
                logger.info("INSTAGRAM_FOLLOWING_FORMA_JUNTOU via=%s leu=%d novos=%d juntos=%d/%s", forma, len(names), len(new_here), len(have), total)
            saved = self._load()
            if user in saved:
                saved[user]["formas"] = {f: len(n) for f, n in por_forma.items()}
                self._save(saved)
            # ordem: a principal manda; o que as outras formas acharam entra logo depois do topo (é o mais provável
            # de ser recente, já que a lista rolada mostra os antigos)
            extra = [n for f in ("paginas_grandes", "app", "paginas_pequenas", "graphql", "busca_letras") for n in por_forma.get(f) or [] if n not in order]
            extra = list(dict.fromkeys(extra))
            if extra:
                lists = {**lists, "ordem": {**(lists.get("ordem") or {}), "following": order[:TOP_WINDOW] + extra + order[TOP_WINDOW:]}}
            logger.info("INSTAGRAM_FOLLOWING_MULTI juntos=%d/%s (+%d) bloqueado=%s", len(have), total, len(have) - before_n, res.get("bloqueado"))
        if not self.extra_following or (total and len(have) >= total):
            fim = dict(lists.get("fim") or {})
            if total and len(have) >= int(total * 0.97):
                fim["following"] = True
            return {**lists, "following": have, "fim": fim}
        readers = list(self.extra_following)
        if int(info.get("checks") or 0) % 2:
            readers.reverse()
        for name, read in readers:
            try:
                got = await read(uid)
            except Exception as exc:  # noqa: BLE001
                logger.info("INSTAGRAM_FOLLOWING_EXTRA_FAILED via=%s reason=%s", name, str(exc)[:60])
                continue
            before = len(have)
            have |= set(got)
            logger.info("INSTAGRAM_FOLLOWING_EXTRA via=%s leu=%d juntos=%d/%s (+%d)", name, len(got), len(have), total, len(have) - before)
            if total and len(have) >= total:
                break
            await asyncio.sleep(3 + random.random() * 4)
        fim = dict(lists.get("fim") or {})
        if total and len(have) >= int(total * 0.97):
            fim["following"] = True
        return {**lists, "following": have, "fim": fim}

    async def _totals_fallback(self, user: str) -> int:
        """A leitura principal falhou: confere os totais pela segunda forma. Se o "seguindo" ou os seguidores mudarem e
        a mudança se repetir na leitura seguinte (o contador do Instagram oscila), avisa o número no WhatsApp, mesmo
        sem ainda saber quem foi."""
        if self.totals_reader is None:
            return 0
        try:
            totals = await self.totals_reader(user)
        except Exception as exc:  # noqa: BLE001
            logger.info("INSTAGRAM_TOTALS_FALLBACK_FAILED reason=%s", type(exc).__name__)
            return 0
        if not totals:
            return 0
        lines: list[str] = []
        async with self._lock:
            data = self._load()
            before = data.get(user)
            if before is None:
                return 0
            old = dict(before.get("totais") or {})
            seen = dict(before.get("totais_vistos") or {})
            for k, label in (("following", "seguindo"), ("followers", "seguidores")):
                a, b = int(old.get(k) or 0), int(totals.get(k) or 0)
                if not a or not b or a == b:
                    seen.pop(k, None)
                    continue
                if seen.get(k) == b:  # mesma mudança em 2 leituras seguidas: é de verdade
                    verb = "caiu" if b < a else "subiu"
                    lines.append(f"@{user}: {label} {verb} de {a} para {b}.")
                    old[k] = b
                    seen.pop(k, None)
                else:
                    seen[k] = b
            before["totais_vistos"] = seen
            if lines:
                # 2026-11-22 (o usuário): NUNCA avisa sem saber QUEM. A mudança confirmada só abre a conferência por nome
                # (_resolve_pending), que avisa no WhatsApp quando descobre quem entrou/saiu do "seguindo".
                self._note_total_drop(user, before, {**(before.get("totais") or {}), **totals})
            before["checked"] = self._clock()
            self._save(data)
        logger.info("INSTAGRAM_TOTALS_FALLBACK user=%s totais=%s mudancas=%d (sem aviso: só com nome)", user, totals, len(lines))
        return 0

    def _load(self) -> dict[str, Any]:
        try:
            data = json.loads(self._file.read_text(encoding="utf-8"))
            return data if isinstance(data, dict) else {}
        except (OSError, ValueError):
            return {}

    def _save(self, data: dict[str, Any]) -> None:
        self._file.parent.mkdir(parents=True, exist_ok=True)
        tmp = self._file.with_suffix(".tmp")
        tmp.write_text(json.dumps(data, ensure_ascii=False), encoding="utf-8")
        tmp.replace(self._file)

    @staticmethod
    def clean(username: str) -> str:
        raw = str(username or "").strip().split("?")[0].rstrip("/")
        return raw.split("/")[-1].lstrip("@").lower()

    def mark_mine(self, username: str) -> None:
        """Conta do próprio o usuário: aparece em "Meu Instagram", não na lista do Vigia."""
        data = self._load()
        user = self.clean(username)
        if user in data:
            data[user]["meu"] = True
            self._save(data)

    async def add(self, username: str) -> dict[str, Any]:
        user = self.clean(username)
        if not user:
            return {"ok": False, "fala": "Diga o @ do perfil."}
        try:
            lists = await self._api.lists(user)
        except InstagramError as exc:
            return {"ok": False, "fala": str(exc)}
        async with self._lock:
            data = self._load()
            data[user] = {"id": lists["id"], "followers": sorted(lists["followers"]), "following": sorted(lists["following"]),
                          "checked": self._clock(), "since": self._clock(),
                          "totais": lists.get("totais") or {}, "nome": lists.get("nome", ""), "foto": lists.get("foto", ""),
                          "eventos": [], "checks": 0}
            self._save(data)
        logger.info("INSTAGRAM_WATCH_ADDED followers=%d following=%d", len(lists["followers"]), len(lists["following"]))
        return {"ok": True, "fala": f"Fico de olho no @{user}: {len(lists['followers'])} seguidores e {len(lists['following'])} "
                f"seguindo. A cada 10 minutos eu comparo e te mando no WhatsApp e no celular quem entrar."}

    def remove(self, username: str) -> dict[str, Any]:
        user = self.clean(username)
        data = self._load()
        if user not in data:
            return {"ok": False, "fala": f"Não estou vigiando @{user}."}
        data.pop(user)
        self._save(data)
        return {"ok": True, "fala": f"Parei de vigiar @{user}."}

    def list(self) -> list[dict[str, Any]]:
        return [{"perfil": u, "seguidores": len(v.get("followers") or []), "seguindo": len(v.get("following") or []),
                 "ultima_olhada_min": int((self._clock() - float(v.get("checked") or 0)) // 60)} for u, v in self._load().items()]

    def panel(self) -> list[dict[str, Any]]:
        """Dados do painel (Vigia do Instagram): perfil, totais, listas montadas e novidades."""
        return [{"perfil": u, "nome": v.get("nome", ""), "foto": v.get("foto", ""), "totais": v.get("totais") or {},
                 "followers": v.get("followers") or [], "following": v.get("following") or [], "eventos": v.get("eventos") or [],
                 "checked": v.get("checked"), "checks": v.get("checks", 0), "ultimo_ok": v.get("ultimo_ok", True), "meu": bool(v.get("meu")), "bloqueado_ate": v.get("bloqueado_ate"),
                 "pendente": {k: {"de": i.get("de"), "para": i.get("para"), "falta": i.get("falta"), "saiu": i.get("saiu") or [],
                                  "conferidos": len(i.get("conferidos") or []), "candidatos": len(i.get("candidatos") or [])}
                              for k, i in (v.get("pendente") or {}).items()},
                 "proxima": float(v.get("checked") or 0) + EVERY_S} for u, v in self._load().items()]

    async def _read(self, user: str, deep: bool, kinds: tuple[str, ...], topo_only: bool = False) -> dict[str, Any]:
        if topo_only:
            try:
                return await self._api.lists(user, deep=deep, kinds=kinds, topo_only=True)
            except TypeError:
                pass  # leitor sem leitura leve: lê do jeito normal
        try:
            return await self._api.lists(user, deep=deep, kinds=kinds)
        except TypeError:  # leitor antigo (testes): sem escolha de lista, lê as duas
            data = await (self._api.lists(user, deep=True) if deep else self._api.lists(user))
            return {**data, "_kinds": ("followers", "following")}

    async def check(self, deep: bool = False) -> int:
        """Uma volta: compara todos os perfis vigiados e avisa as novidades. Devolve quantas novidades achou."""
        found = 0
        users = list(self._load())
        for index, user in enumerate(users):
            if index:
                await asyncio.sleep(5 + random.random() * 5)  # um perfil de cada vez, com pausa
            info = self._load().get(user) or {}
            if float(info.get("bloqueado_ate") or 0) > self._clock():
                continue  # o Instagram limitou a leitura há pouco: respeita a pausa (sempre; insistir prolonga o bloqueio)
            # "seguindo" sempre; seguidores só a cada 30 min (ou enquanto a base ainda não está pronta / leitura completa pedida)
            both = deep or not info.get("ok_read") or self._clock() - float(info.get("followers_at") or 0) >= FOLLOWERS_EVERY_S
            if float(info.get("seguidores_pausa_ate") or 0) > self._clock():
                both = False  # o IG negou os seguidores há pouco: lê só o "seguindo"
            kinds = ("followers", "following") if both else ("following",)
            # completa: pedida, base ainda montando, 30 min desde a última, ou o total de "seguindo" mudou (alguém saiu)
            light = not both and info.get("ok_read") and self._clock() - float(info.get("full_at") or 0) < FOLLOWERS_EVERY_S
            try:
                lists = await self._read(user, deep, kinds, topo_only=bool(light))
                if light and lists.get("totais", {}).get("following") not in (None, (info.get("totais") or {}).get("following")):
                    logger.info("INSTAGRAM_WATCH_TOTAL_CHANGED: leitura completa agora")
                    lists = await self._read(user, deep, kinds, topo_only=False)
                    light = False
                kinds = tuple(lists.get("_kinds") or kinds)
                if "following" in kinds and not lists.get("so_topo"):
                    lists = await self._complete_following(user, info, lists)
            except InstagramError as exc:
                logger.info("INSTAGRAM_WATCH_FAILED reason=%s", str(exc)[:80])
                found += await self._totals_fallback(user)
                continue
            except httpx.HTTPError as exc:
                logger.info("INSTAGRAM_WATCH_NET reason=%s", type(exc).__name__)
                found += await self._totals_fallback(user)
                continue
            except (TimeoutError, asyncio.TimeoutError) as exc:
                # 2026-11-22: a aba escondida estourava o tempo em TODA volta e o vigia parou de avisar: segunda forma
                logger.info("INSTAGRAM_WATCH_TIMEOUT usa=totais reason=%s", type(exc).__name__)
                found += await self._totals_fallback(user)
                continue
            async with self._lock:
                data = self._load()
                before = data.get(user)
                if before is None:
                    continue  # parou de vigiar enquanto olhava
                totals = lists.get("totais") or {}
                if lists.get("id"):
                    before["id"] = str(lists["id"])  # sem o id a conferência por nome nunca rodava (2026-11-19)
                alerts = self._note_total_drop(user, before, totals)
                blocked_kinds = set(lists.get("bloqueado") or [])
                if blocked_kinds and "following" not in blocked_kinds and "following" in kinds:
                    # só os seguidores foram negados: aproveita o "seguindo" (a prioridade) e pausa só os seguidores
                    before["seguidores_pausa_ate"] = self._clock() + BLOCK_WAIT_S
                    kinds = tuple(k for k in kinds if k not in blocked_kinds)
                    lists = {**lists, "bloqueado": []}
                    logger.info("INSTAGRAM_WATCH_PARTIAL usa=%s pausa=%s", ",".join(kinds), ",".join(sorted(blocked_kinds)))
                if lists.get("bloqueado"):  # IG limitou a leitura da lista: nada muda; espera 30 min, 1 h, 2 h, 4 h...
                    strikes = int(before.get("bloqueios") or 0)
                    before["bloqueios"] = strikes + 1
                    before["bloqueado_ate"] = self._clock() + BLOCK_WAIT_S * (2 ** min(strikes, 3))
                    before["ultimo_ok"] = False
                    before["checked"] = self._clock()
                    if any(totals.values()):
                        before["totais"] = totals
                    self._save(data)
                    logger.info("INSTAGRAM_WATCH_BLOCKED kinds=%s", ",".join(lists["bloqueado"]))
                    await self._send(alerts)
                    found += len(alerts)
                    continue
                before.pop("bloqueado_ate", None)
                before.pop("bloqueios", None)
                if lists.get("so_topo"):
                    top = [u for u in (lists.get("ordem") or {}).get("following") or [] if u]
                    known = set(before.get("following") or []) | set(before.get("ever_following") or [])
                    fresh = [u for u in top if u not in known]
                    news = self._not_repeated(before, self._gained(user, before, {"following": fresh})) if before.get("checks", 0) > 2 else []
                    news += self._not_repeated(before, self._credit_expired(user, before))
                    before["checks"] = int(before.get("checks") or 0) + 1
                    if fresh:
                        before["following"] = sorted(set(before.get("following") or []) | set(fresh))
                        before["ever_following"] = sorted(set(before.get("ever_following") or []) | set(fresh))
                        ordem = dict(before.get("ordem") or {})
                        ordem["following"] = fresh + [u for u in ordem.get("following") or [] if u not in fresh]
                        before["ordem"] = ordem
                    before["checked"] = self._clock()
                    before["ultimo_ok"] = True
                    before["eventos"] = ([{"t": self._clock(), "txt": n} for n in news] + list(before.get("eventos") or []))[:200]
                    self._save(data)
                    logger.info("INSTAGRAM_WATCH_LIGHT topo=%d novos=%d", len(top), len(fresh))
                    found += len(news)
                    await self._send(news)
                    continue
                before["full_at"] = self._clock()
                if "followers" not in kinds:  # seguidores não foram lidos agora: ficam como estavam (sem aviso, sem perda)
                    lists = {**lists, "followers": set(before.get("followers") or []),
                             "topo": {**(lists.get("topo") or {}), "followers": []},
                             "ordem": {**(lists.get("ordem") or {}), "followers": (before.get("ordem") or {}).get("followers") or []},
                             "fim": {**(lists.get("fim") or {}), "followers": True}}
                    if before.get("janela", {}).get("followers") is None and totals.get("followers"):
                        totals = {**totals}
                else:
                    before["followers_at"] = self._clock()
                if not before.get("ok_read"):  # ainda montando a lista: soma as leituras parciais (o IG entrega aos pedaços)
                    lists = {**lists, "followers": set(before.get("followers") or []) | lists["followers"],
                             "following": set(before.get("following") or []) | lists["following"]}
                fim = lists.get("fim") or {}
                janela = dict(before.get("janela") or {})

                def valid(k: str) -> bool:  # leitura do tamanho certo? (o IG às vezes entrega pela metade ou vazio)
                    if k not in kinds:
                        return True  # não foi lida agora (pausada ou fora da vez): fica como estava
                    n, tot = len(lists[k]), int(totals.get(k) or 0)
                    if not tot:
                        return True
                    if n >= 0.97 * tot:
                        return True
                    if janela.get(k):  # 2026-12-22: janela nunca maior que o total (ficou 812 com 557 e nada comparava)
                        return n >= 0.9 * min(int(janela[k]), tot)
                    return bool(fim.get(k)) and n > 0

                complete = all(valid(k) for k in ("followers", "following"))
                before["checks"] = int(before.get("checks") or 0) + 1
                topo = lists.get("topo") or {}
                seen = lists
                if topo:  # lista parcial do IG: só conta como novo quem aparece no topo (os mais recentes)
                    seen = {**lists, **{k: (lists[k] & set(before.get(k) or [])) | (lists[k] & set(topo.get(k) or []))
                                        for k in ("followers", "following")}}
                ready = complete and before.get("ok_read") and before["checks"] > 2
                for k in ("followers", "following"):  # base daquele tipo ainda vazia: esta leitura só monta, sem avisar
                    if not before.get(k):
                        seen = {**seen, k: set()}
                news = self._gained(user, before, {k: [u for u in self._by_order(lists, k) if u in seen[k]]
                                                   for k in ("followers", "following") if k in kinds}) if ready else []
                news = self._not_repeated(before, news)
                news += self._not_repeated(before, self._credit_expired(user, before))
                if before.get("ok_read"):  # 2026-11-29: nome novo que entrou sem aviso fica guardado como "visto" (o crédito usa depois)
                    announced = " ".join(news)
                    for k in ("followers", "following"):
                        if k not in kinds:
                            continue
                        known_k = set(before.get(k) or []) | set(before.get(f"ever_{k}") or [])
                        seen_k = dict(before.get(f"vistos_sem_aviso_{k}") or {})
                        for u in set(lists[k]) - known_k:
                            if f"@{u} " not in announced and f"@{u}." not in announced:
                                seen_k.setdefault(u, self._clock())
                        before[f"vistos_sem_aviso_{k}"] = seen_k
                if complete:
                    self._prioritize_pending(before, lists, kinds)
                if not complete:  # leitura ruim: a base boa fica como está (nunca troca lista boa por lista pela metade)
                    lists = {**lists, "followers": set(before.get("followers") or []) | (lists["followers"] if not before.get("ok_read") else set()),
                             "following": set(before.get("following") or []) | (lists["following"] if not before.get("ok_read") else set()),
                             "ordem": before.get("ordem") or {}}
                for k in ("followers", "following"):
                    # 2026-12-22: a janela segue o que o IG entrega de verdade: sobe com leitura boa, desce 3% por leitura
                    # (antes só subia e passava do total; a leitura normal da conta virava "pela metade" para sempre)
                    if k not in kinds:
                        continue
                    tot_k = int(totals.get(k) or 0)
                    n_k = len(lists[k]) if complete else 0
                    jan = max(n_k, int(int(janela.get(k) or 0) * 0.97))
                    janela[k] = min(jan, tot_k) if tot_k else jan
                before["janela"] = janela
                before["ok_read"] = bool(complete or before.get("ok_read"))
                logger.info("INSTAGRAM_WATCH_READ complete=%s followers=%d/%s following=%d/%s", complete,
                            len(lists["followers"]), totals.get("followers"), len(lists["following"]), totals.get("following"))
                before.update({"followers": sorted(lists["followers"]), "following": sorted(lists["following"]), "checked": self._clock(),
                               "ever_followers": sorted(set(before.get("ever_followers") or before.get("followers") or []) | lists["followers"]),
                               "ever_following": sorted(set(before.get("ever_following") or before.get("following") or []) | lists["following"])})
                if lists.get("ordem"):
                    before["ordem"] = lists["ordem"]
                if lists.get("foto"):
                    before["foto"] = lists["foto"]
                if lists.get("nome"):
                    before["nome"] = lists["nome"]
                if any((lists.get("totais") or {}).values()):
                    before["totais"] = lists["totais"]
                before["eventos"] = ([{"t": self._clock(), "txt": n} for n in news] + list(before.get("eventos") or []))[:200]
                before["ultimo_ok"] = complete
                self._save(data)
            news = alerts + news
            found += len(news)
            await self._send(news)
            logger.info("INSTAGRAM_WATCH_CHECKED news=%d", len(news))
        for user in list(self._load()):
            try:
                found += await self._resolve_pending(user)
            except (TimeoutError, asyncio.TimeoutError, InstagramError, httpx.HTTPError) as exc:
                logger.info("INSTAGRAM_PENDING_FAILED user=%s reason=%s", user, type(exc).__name__)
        return found

    async def _send(self, lines: list[str]) -> None:
        """Uma mensagem só por vez (antes era uma por linha e o WhatsApp enchia)."""
        if not lines:
            return
        try:
            await self._notify(lines[0] if len(lines) == 1 else "\n".join(f"• {x}" for x in lines))
        except Exception as exc:  # noqa: BLE001
            logger.info("INSTAGRAM_WATCH_NOTIFY_FAILED reason=%s", type(exc).__name__)

    def _not_repeated(self, before: dict[str, Any], lines: list[str]) -> list[str]:
        """O mesmo aviso (ex.: "@x deixou de seguir @y") não sai de novo dentro de 3 dias (saíam 2-3 vezes)."""
        recent = {e.get("txt") for e in before.get("eventos") or [] if self._clock() - float(e.get("t") or 0) < REPEAT_WINDOW_S}
        return [x for x in dict.fromkeys(lines) if x not in recent]

    @staticmethod
    def _by_order(lists: dict[str, Any], k: str) -> list[str]:
        order = list((lists.get("ordem") or {}).get(k) or [])
        return order + sorted(set(lists.get(k) or []) - set(order))

    def _gained(self, user: str, before: dict[str, Any], fresh: dict[str, list[str]]) -> list[str]:
        """Quem entrou na lista. Só vira aviso se o TOTAL daquele tipo subiu (crédito): nome que só reapareceu na
        janela que o Instagram mostra (ele embaralha/esconde parte) não é novidade (2026-11-19, avisos falsos)."""
        credit = dict(before.get("credito") or {})
        known = {k: set(before.get(k) or []) | set(before.get(f"ever_{k}") or []) for k in ("followers", "following")}
        picked: dict[str, list[str]] = {}
        for k, names in fresh.items():
            new = [u for u in dict.fromkeys(names) if u and u not in known[k]]
            c = credit.get(k) or {}
            n = int(c.get("n") or 0) if self._clock() - float(c.get("t") or 0) < CREDIT_TTL_S else 0
            # 2026-11-22: lista guardada ainda incompleta (ex.: 161 de 169): quem aparece agora só COMPLETA a lista
            # (o "@luiz_vsc" já era seguido havia muito tempo e virou aviso falso)
            total_k = int((before.get("totais") or {}).get(k) or 0)
            if k == "following" and total_k and len(set(before.get(k) or [])) < total_k - 1 - n:
                # 2026-11-26: antes zerava e nunca avisava (base 153 de 164 = perfis escondidos que o IG nunca mostra).
                # Agora só vale quem aparece no TOPO da lista (os seguidos mais recentes); o resto só completa a base.
                top = [u for u in dict.fromkeys(names) if u][: n + TOP_WINDOW]
                new = [u for u in new if u in top]
                logger.info("INSTAGRAM_WATCH_BASE_INCOMPLETE kind=%s base=%d total=%d: so o topo (%d)", k, len(set(before.get(k) or [])), total_k, len(new))
            picked[k] = new[:n]
            # 2026-11-29: o Instagram mostra o nome novo ANTES de subir o número. Antes esse nome era guardado em
            # silêncio e, quando o total subia (horas depois), o crédito não achava ninguém e vencia sem aviso
            # (163 -> 166 sem saber quem). Agora o nome fica em "vistos sem aviso" e o crédito usa esses primeiro.
            seen = dict(before.get(f"vistos_sem_aviso_{k}") or {})
            if len(picked[k]) < n:
                recent = sorted((u for u, t in seen.items() if self._clock() - float(t) < CREDIT_TTL_S and u not in picked[k]),
                                key=lambda u: -float(seen[u]))
                picked[k] += recent[: n - len(picked[k])]
            for u in picked[k]:
                seen.pop(u, None)
            for u in new:
                if u not in picked[k]:
                    seen.setdefault(u, self._clock())
            before[f"vistos_sem_aviso_{k}"] = {u: t for u, t in seen.items() if self._clock() - float(t) < 2 * CREDIT_TTL_S}
            if self._clock() - float(c.get("t") or 0) < CREDIT_TTL_S:
                credit[k] = {**c, "n": n - len(picked[k]), "t": c.get("t", 0)}
            # vencido: fica como está para _credit_expired avisar "não deu para saber quem"
            if len(new) > len(picked[k]):
                logger.info("INSTAGRAM_WATCH_IGNORED_REAPPEAR kind=%s n=%d (guardados como vistos sem aviso)", k, len(new) - len(picked[k]))
        before["credito"] = credit
        g, f = picked.get("following") or [], picked.get("followers") or []
        old_f = known["followers"]
        out = []
        for x in f:
            out.append(f"@{x} começou a seguir @{user}" + (f" e @{user} seguiu de volta." if x in g else "."))
        for y in g:
            if y in f:
                continue
            out.append(f"@{user} começou a seguir @{y}" + (f" (@{y} já seguia @{user})." if y in old_f else "."))
        return out

    def _credit_expired(self, user: str, before: dict[str, Any]) -> list[str]:
        """2026-11-29: o total subiu e em 24 h não deu para saber QUEM entrou: avisa assim mesmo (antes ficava em
        silêncio e o usuário só via o número mudado no painel)."""
        credit = dict(before.get("credito") or {})
        out = []
        for k, label in (("following", "seguindo"), ("followers", "seguidores")):
            c = credit.get(k) or {}
            n = int(c.get("n") or 0)
            if n > 0 and self._clock() - float(c.get("t") or 0) >= CREDIT_TTL_S:
                de, para = c.get("de"), c.get("para")
                nums = f" foi de {de} para {para}" if de and para else f" aumentou {n}"
                quem = "conta(s) nova(s)" if k == "following" else "seguidor(es) novo(s)"
                out.append(f"@{user}: {label}{nums}; {n} {quem} que o Instagram esconde da lista — não deu para saber quem.")
                credit[k] = {"n": 0, "t": 0}
                logger.info("INSTAGRAM_WATCH_CREDIT_EXPIRED kind=%s n=%d", k, n)
        before["credito"] = credit
        return out

    def _prioritize_pending(self, before: dict[str, Any], lists: dict[str, Any], kinds: tuple[str, ...]) -> None:
        """Leitura boa durante uma conferência: quem sumiu da lista vai para o começo da fila (é só suspeita;
        quem confirma é a busca por nome, duas vezes)."""
        for k, item in (before.get("pendente") or {}).items():
            if k not in kinds:
                continue
            now = set(lists.get(k) or [])
            cand = list(item.get("candidatos") or [])
            item["candidatos"] = [n for n in cand if n not in now] + [n for n in cand if n in now]

    def _note_total_drop(self, user: str, before: dict[str, Any], totals: dict[str, Any]) -> list[str]:
        """Acompanha os totais. Queda: abre uma conferência em silêncio; só começa a procurar quem saiu depois que a
        queda aparece em 2 leituras seguidas (o número do Instagram oscila e volta). Subida: vira crédito para avisar
        quem entrou. Não avisa nada aqui: o aviso só sai quando se sabe QUEM (2026-11-19)."""
        old = before.get("totais") or {}
        pend = dict(before.get("pendente") or {})
        credit = dict(before.get("credito") or {})
        for k in ("following", "followers"):
            a, b = int(old.get(k) or 0), int(totals.get(k) or 0)
            item = pend.get(k)
            if item and b:
                if b >= int(item.get("de") or 0):  # voltou ao que era: oscilação do contador, ninguém saiu
                    logger.info("INSTAGRAM_WATCH_DROP_CANCELED kind=%s de=%s agora=%s", k, item.get("de"), b)
                    pend.pop(k)
                    continue
                if b <= int(item.get("para") or 0):
                    item["leituras"] = int(item.get("leituras") or 1) + 1
            if not (a and b) or a == b:
                continue
            if b > a:
                if item:  # parte da queda voltou
                    item["falta"] = int(item.get("falta") or 0) - (b - a)
                    item["para"] = b
                    if item["falta"] <= len(item.get("saiu") or []):
                        pend.pop(k)
                    continue
                c = credit.get(k) or {}
                fresh = self._clock() - float(c.get("t") or 0) < CREDIT_TTL_S and int(c.get("n") or 0) > 0
                credit[k] = {"n": (int(c.get("n") or 0) if fresh else 0) + (b - a), "t": self._clock(),
                             "de": int(c.get("de") or a) if fresh else a, "para": b}
                continue
            if item:
                item["falta"] = int(item.get("falta") or 0) + (a - b)
                item["para"] = b
                item["leituras"] = 1
            else:
                base = list(dict.fromkeys(list((before.get("ordem") or {}).get(k) or []) + list(before.get(k) or [])))
                pend[k] = {"de": a, "para": b, "falta": a - b, "candidatos": base, "conferidos": [], "suspeitos": [],
                           "saiu": [], "desde": self._clock(), "leituras": 1}
            logger.info("INSTAGRAM_WATCH_DROP kind=%s de=%s para=%s", k, a, b)
        before["credito"] = credit
        if pend:
            before["pendente"] = pend
        else:
            before.pop("pendente", None)
        if any(totals.values()):
            before["totais"] = {**old, **{k: v for k, v in totals.items() if v}}
        return []

    def _pending_names(self, item: dict[str, Any]) -> list[str]:
        done = set(item.get("conferidos") or []) | set(item.get("saiu") or [])
        sus = [n for n in item.get("suspeitos") or [] if n not in done]
        return list(dict.fromkeys(sus + [n for n in item.get("candidatos") or [] if n not in done]))[:PENDING_BATCH]

    async def _resolve_pending(self, user: str) -> int:
        """Confere, aos poucos, quem da lista guardada não está mais lá. Avisa cada um que saiu."""
        info = self._load().get(user) or {}
        pend = info.get("pendente") or {}
        checker = getattr(self._api, "still_listed", None)
        if not pend or checker is None or float(info.get("bloqueado_ate") or 0) > self._clock() or not info.get("id"):
            return 0
        found = 0
        for k in list(pend):
            if int(pend[k].get("leituras") or 1) < 2:
                continue  # queda ainda não confirmada por uma 2ª leitura
            if k == "followers" and float(info.get("seguidores_pausa_ate") or 0) > self._clock():
                continue  # seguidores negados há pouco: espera a pausa
            names = self._pending_names(pend[k])
            result: dict[str, bool | None] = {}
            if names:
                try:
                    result = await checker(user, str(info["id"]), k, names)
                except Exception as exc:  # noqa: BLE001
                    logger.info("INSTAGRAM_PENDING_FAILED reason=%s", type(exc).__name__)
                    return found
            async with self._lock:
                data = self._load()
                before = data.get(user)
                if not before or k not in (before.get("pendente") or {}):
                    continue
                item = before["pendente"][k]
                # 2026-11-26: quem está na lista lida DEPOIS da queda ainda segue (a busca do IG às vezes "não acha")
                if before.get("ultimo_ok") and float(before.get("full_at") or 0) > float(item.get("desde") or 0):
                    listed = set(before.get(k) or [])
                    result = {n: (True if n in listed else v) for n, v in result.items()}
                sus = set(item.get("suspeitos") or [])
                # sumiu na busca: 1ª vez = suspeito (confere de novo na próxima volta); 2ª vez = saiu mesmo
                gone = [n for n, still in result.items() if still is False and n in sus]
                vazio = sum(1 for v in result.values() if v is False)
                if vazio > max(0, int(item.get("falta") or 0) - len(item.get("saiu") or [])):
                    # 2026-11-23: total caiu 1 e a busca "sumiu" 3-5 nomes = busca do IG falhando, não gente saindo
                    logger.info("INSTAGRAM_PENDING_UNRELIABLE kind=%s sumiram=%d falta=%s", k, vazio, item.get("falta"))
                    result = {n: v for n, v in result.items() if v is True}
                    gone = []
                item["suspeitos"] = [n for n in dict.fromkeys(list(sus) + [n for n, v in result.items() if v is False])
                                     if n not in gone and result.get(n) is not True]
                item["conferidos"] = list(dict.fromkeys(list(item.get("conferidos") or []) + [n for n, v in result.items() if v is True] + gone))
                item["saiu"] = list(dict.fromkeys(list(item.get("saiu") or []) + gone))
                lines = [f"@{user} deixou de seguir @{n}." if k == "following" else f"@{n} deixou de seguir @{user}." for n in gone]
                lines = self._not_repeated(before, lines)
                if gone:
                    before[k] = [n for n in before.get(k) or [] if n not in gone]
                    # 2026-11-29: quem saiu deixa de ser "conhecido": se ela voltar a seguir, vira aviso
                    # (dois perfis voltaram e ninguém avisou, porque ficavam marcados para sempre)
                    before[f"ever_{k}"] = [n for n in before.get(f"ever_{k}") or [] if n not in gone]
                    ordem = dict(before.get("ordem") or {})
                    ordem[k] = [n for n in ordem.get(k) or [] if n not in gone]
                    before["ordem"] = ordem
                if len(result) < len(names) and k == "followers":  # só os seguidores negados: o "seguindo" segue normal
                    before["seguidores_pausa_ate"] = self._clock() + BLOCK_WAIT_S
                elif len(result) < len(names):  # o Instagram cortou no meio: pausa como um bloqueio
                    strikes = int(before.get("bloqueios") or 0)
                    before["bloqueios"] = strikes + 1
                    before["bloqueado_ate"] = self._clock() + BLOCK_WAIT_S * (2 ** min(strikes, 3))
                left = [n for n in item.get("candidatos") or [] if n not in set(item["conferidos"])]
                old = self._clock() - float(item.get("desde") or self._clock()) > PENDING_MAX_S
                if len(item["saiu"]) >= int(item.get("falta") or 0) or (not left and not item["suspeitos"]) or old:
                    label = "seguindo" if k == "following" else "seguidores"
                    miss = int(item.get("falta") or 0) - len(item["saiu"])
                    if miss > 0:
                        # 2026-11-26 (o usuário): sem a frase "o Instagram não mostra a lista inteira"; fica só no log
                        logger.info("INSTAGRAM_PENDING_GAVE_UP kind=%s label=%s miss=%d", k, label, miss)
                    before["pendente"].pop(k, None)
                    if not before["pendente"]:
                        before.pop("pendente")
                before["eventos"] = ([{"t": self._clock(), "txt": n} for n in lines] + list(before.get("eventos") or []))[:200]
                self._save(data)
            logger.info("INSTAGRAM_PENDING kind=%s conferidos=%d sairam=%d", k, len(result), len(gone))
            await self._send(lines)
            found += len(gone)
        return found

    async def run_forever(self) -> None:
        while True:
            await asyncio.sleep(EVERY_S + random.uniform(-30, 30))  # não exatamente no mesmo segundo (parece menos robô)
            if not self._load():
                continue
            try:
                await self.check(deep=True)  # a leitura rápida vinha pela metade
            except Exception as exc:  # noqa: BLE001 - a vigia nunca para
                logger.warning("INSTAGRAM_WATCH_LOOP_FAILED reason=%s", type(exc).__name__)


__all__ = ["InstagramApi", "InstagramError", "InstagramWatch", "diff_messages"]
