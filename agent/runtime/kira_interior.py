"""A vida interior da Kira durante a conversa (2026-12-24).

Cada fala do usuário passa por services/sentimentos.py fora do laço de voz: ela entende a história, sente, forma opinião e
escolhe o corpo. O que mudou volta para a conversa como um pensamento só dela (nunca gera fala) e a tela muda de forma.
"""
from __future__ import annotations
from services.kira_user import kira_user_name  # instalador: nome escolhido pelo usuário

import json
import logging
import os
import threading
import time
from pathlib import Path
from typing import Any

logger = logging.getLogger("kira.app.coracao")

_ROOT = Path(__file__).resolve().parents[2]
JUNTA_S = 2.5      # espera ele terminar a frase
FOLEGO_S = 15.0    # entre duas leituras (o que ele disser no meio entra na próxima)
NOTA_S = 35.0      # entre dois pensamentos mandados para a conversa


def _servidor(caminho: str, corpo: dict | None = None) -> dict[str, Any]:
    try:
        import httpx

        try:
            from runtime.media_tools import _local_backend_url
        except ImportError:
            from agent.runtime.media_tools import _local_backend_url
        cab = {"X-Kira-Internal": str(os.getenv("KIRA_INTERNAL_TOKEN") or "").strip()}
        with httpx.Client(timeout=3.0, headers=cab, verify=False) as c:
            r = c.get(_local_backend_url(caminho)) if corpo is None else c.post(_local_backend_url(caminho), json=corpo)
        d = r.json() if r.status_code == 200 else {}
        return d if isinstance(d, dict) else {}
    except Exception:  # noqa: BLE001 - a tela pode não estar aberta
        return {}


def _sobre_ele() -> str:
    try:
        d = json.loads((_ROOT / "memory" / "local" / "cerebro" / "nucleo.json").read_text(encoding="utf-8"))
        return " | ".join(str(i.get("text") or "")[:160] for i in d[-10:])
    except (OSError, ValueError, AttributeError, TypeError):
        return ""


class Interior:
    def __init__(self) -> None:
        self._lock = threading.Lock()
        self._falas: list[str] = []
        self._rodando = False
        self._ultima = self._nota_em = 0.0
        self._visto = time.time()  # até onde o que ela sentiu sozinha já chegou à voz
        self.loop = None  # laço da voz: a nota só pode sair por ele

    def ouvir(self, texto: str) -> None:
        texto = " ".join(str(texto or "").split())
        if len(texto) < 4 or os.getenv("KIRA_CORACAO_LIGADO", "1") == "0":
            return
        with self._lock:
            self._falas = (self._falas + [texto])[-6:]
            if self._rodando:
                return
            self._rodando = True
        threading.Thread(target=self._laco, name="kira-coracao", daemon=True).start()

    def _laco(self) -> None:
        while True:
            try:
                time.sleep(max(JUNTA_S, FOLEGO_S - (time.monotonic() - self._ultima) if self._ultima else 0))
                with self._lock:
                    falas, self._falas = self._falas, []
                if falas:
                    self._ultima = time.monotonic()
                    self.sentir(f"Disseram a você (quase sempre é o {kira_user_name()}; se a pessoa se apresentou como outra nesta conversa, é ela): " + " / ".join(falas), avisar=True)
            except Exception as exc:  # noqa: BLE001 - extra: nunca derruba a voz
                logger.info("INTERIOR_FALHOU reason=%s", type(exc).__name__)
            with self._lock:
                if not self._falas:
                    self._rodando = False
                    return

    def sentir(self, acontecimento: str, *, avisar: bool = False) -> dict[str, Any]:
        """BLOQUEANTE (rode em thread)."""
        from services.brain_reflect import _conversa_recente
        from services.sentimentos import CORACAO, perceber

        forma = _servidor("/api/kira/forma")
        r = CORACAO.acontecimento(acontecimento, conversa=_conversa_recente(time.time() - 3 * 3600)[0][-14:],
                                  percepcao=perceber(forma=forma or None), sobre_ele=_sobre_ele())
        if not r:
            return {}
        self._levar_a_voz(r, forma, avisar)
        return r

    def vigiar(self) -> None:
        """O que ela sentiu sozinha nasce no servidor (services/vida.py): aqui o corpo acompanha e a voz fica sabendo."""
        try:
            from services.sentimentos import CORACAO
            lei = CORACAO.ler().get("leitura") or {}
            if lei.get("fonte") != "vida" or float(lei.get("t") or 0) <= self._visto:
                return
            self._visto = float(lei["t"])
            frase = self._corpo(lei, _servidor("/api/kira/forma"))
            if frase or lei.get("mexeu", 0) >= 3 or lei.get("para_ele"):
                self._bilhete("[Seu próprio pensamento, que ninguém ouviu; não responda a isto nem leia em voz alta] "
                              f"Enquanto você vivia a sua vida: {lei.get('historia')} {frase} {CORACAO.descrever()} O que ele disser ou pedir agora vem primeiro.")
        except Exception as exc:  # noqa: BLE001
            logger.info("INTERIOR_VIGIAR_FALHOU reason=%s", type(exc).__name__)

    def levar(self) -> dict[str, Any]:
        """Entrega agora o que ela guardava para ele (abre o desenho na tela, se for o caso)."""
        return _servidor("/api/vida/entregar", {})

    def _corpo(self, r: dict[str, Any], forma: dict[str, Any]) -> str:
        frase = ""
        if r["corpo"] in ("orb", "humanoide") and forma and r["corpo"] != forma.get("forma"):
            t = _servidor("/api/kira/forma", {"forma": r["corpo"], "motivo": r["corpo_porque"], "por": "coracao"})
            if t.get("mudou"):
                nome = "com o seu corpo humanoide" if r["corpo"] == "humanoide" else "como orbe"
                frase = f"Você acabou de aparecer {nome} na tela, porque quis: {r['corpo_porque']}."
            logger.info("CORACAO_CORPO quis=%s mudou=%s motivo=%s", r["corpo"], bool(t.get("mudou")), r["corpo_porque"][:80])
        return frase

    def _levar_a_voz(self, r: dict[str, Any], forma: dict[str, Any], avisar: bool) -> None:
        from services.sentimentos import CORACAO
        frase = self._corpo(r, forma)
        if avisar and (frase or (r["mudou"] and time.monotonic() - self._nota_em >= NOTA_S)):
            self._nota_em = time.monotonic()
            # conversa comum: basta saber que mudou de forma; o pensamento inteiro só quando algo mexeu de verdade (senão ela responde a ele)
            self._bilhete(CORACAO.nota(r, frase) if r["mudou"] else f"[Só para você saber, não comente: {frase} O que ele disser agora vem primeiro.]")

    def _bilhete(self, texto: str) -> None:
        def mandar() -> None:
            try:
                try:
                    from core.realtime import active_session
                except ImportError:
                    from agent.core.realtime import active_session  # type: ignore
                fila = getattr(active_session(), "queue_context_note", None)
                if callable(fila):
                    fila(texto)
            except Exception as exc:  # noqa: BLE001
                logger.info("INTERIOR_NOTA_FALHOU reason=%s", type(exc).__name__)
        if self.loop is not None:
            try:
                self.loop.call_soon_threadsafe(mandar)
            except RuntimeError:  # sessão acabou
                pass


INTERIOR = Interior()

__all__ = ["INTERIOR", "Interior"]
