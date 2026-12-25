"""Rotas das missões da Kira no PC (2026-12-22). Ver services/missao/.

- POST /api/missao/iniciar {objetivo}      -> abre o processo da missão (só uma por vez)
- POST /api/missao/orientar {texto}        -> o usuário dá uma ordem no meio do caminho ("põe também um canal de memes")
- POST /api/missao/responder {texto}       -> resposta a uma pergunta/confirmação da Kira
- POST /api/missao/parar                   -> para a missão
- GET  /api/missao/estado                  -> como está (para a Kira responder "como tá a missão?")
- rotas internas do processo: /api/missao/evento, /api/missao/comandos
- falas: /api/missao/voice-pending, /api/missao/voice-ack/<id> (mesmo esquema das falas dos trabalhos de código)
"""

from __future__ import annotations

import asyncio
import json
import os
import subprocess
import sys
import threading
import time
import uuid
from pathlib import Path
from typing import Any, Callable

from fastapi import Body, FastAPI, HTTPException, Request

BASE = Path(__file__).resolve().parents[1]
PASTA = BASE / "runtime" / "missoes"
PYTHON = BASE / "agent" / "venv" / "Scripts" / "python.exe"
FALA_INTERVALO = 25.0  # no máximo uma fala de progresso a cada 25 s (o modelo quer narrar tudo)


class Missoes:
    # 2026-12-22: aviso por escrito (WhatsApp do usuário) de pergunta pendente e do fim — o usuário pode não estar perto do PC
    avisar: Callable[[str], None] | None = None
    barra: Callable[[bool], None] | None = None  # 2026-12-23: abre/fecha a barra rápida durante a KiraSky

    def __init__(self, token: str) -> None:
        self.token = token
        self.lock = threading.Lock()
        self.atual: dict[str, Any] | None = None
        self.proc: subprocess.Popen | None = None
        self.voz: list[dict[str, Any]] = []
        self.ultima_fala = 0.0

    # ---------- controle ----------
    def rodando(self) -> bool:
        return self.proc is not None and self.proc.poll() is None

    def iniciar(self, objetivo: str, *, propria: bool = False, minutos: float = 0) -> dict[str, Any]:
        """propria=True (2026-12-24, services/vida.py): atividade que ELA escolheu. Não fala nem manda WhatsApp, solta o PC se o
        o usuário encostar nele, e dá lugar na hora a um pedido dele."""
        objetivo = str(objetivo or "").strip()
        if len(objetivo) < 4:
            return {"ok": False, "erro": "objetivo vazio"}
        if self.rodando() and propria:
            return {"ok": False, "erro": "pc_ocupado"}
        if self.rodando() and (self.atual or {}).get("propria"):
            self.encerrar_propria()
        if self.rodando():
            # 2026-12-22: pedido novo no meio de uma missão = orientação para ela (o Gemini chamava fazer_missao de novo
            # com "coloca também uma terceira linha" e a ordem se perdia)
            r = self.orientar(objetivo)
            return {**r, "virou_orientacao": True, "objetivo": (self.atual or {}).get("objetivo")}
        with self.lock:
            if self.rodando():
                return {"ok": False, "erro": "ja_tem_missao", "objetivo": (self.atual or {}).get("objetivo")}
            mid = time.strftime("m%Y%m%d_%H%M%S_") + uuid.uuid4().hex[:4]
            PASTA.mkdir(parents=True, exist_ok=True)
            (PASTA / f"{mid}.json").write_text(json.dumps({"objetivo": objetivo, "t": time.time(), "propria": propria, "minutos": minutos}, ensure_ascii=False), encoding="utf-8")
            self.atual = {"id": mid, "objetivo": objetivo, "inicio": time.time(), "status": "rodando", "passos": 0,
                          "ultimo": "", "pergunta": "", "resumo": "", "parar": False, "orientacoes": [], "respostas": [], "propria": propria}
            env = dict(os.environ)
            env["KIRA_INTERNAL_TOKEN"] = self.token
            env.setdefault("KIRA_BACKEND_PORT", os.getenv("KIRA_BACKEND_PORT") or "3000")
            try:  # 2026-12-23: com a barra rápida ligada, o progresso aparece nela (sem a faixa antiga no alto)
                from services import quickbar as _qb
                env["KIRA_MISSAO_SEM_FAIXA"] = "1"  # a barra rápida abre sozinha durante a missão
            except Exception:  # noqa: BLE001
                pass
            flags = getattr(subprocess, "CREATE_NO_WINDOW", 0) | getattr(subprocess, "BELOW_NORMAL_PRIORITY_CLASS", 0)
            log = (PASTA / f"{mid}.saida.txt").open("w", encoding="utf-8")
            self.proc = subprocess.Popen([str(PYTHON), "-m", "services.missao.runner", "--id", mid], cwd=str(BASE),
                                         env=env, stdout=log, stderr=subprocess.STDOUT, creationflags=flags)
        self._limpa_antigas()
        if self.barra:
            try:
                self.barra(True)
            except Exception:  # noqa: BLE001
                pass
        return {"ok": True, "id": mid}

    def encerrar_propria(self) -> None:
        """O usuário pediu algo enquanto ela brincava: larga o que fazia (até 6 s para soltar mouse e janelas) e libera o PC."""
        proc = self.proc
        if self.atual:
            self.atual["parar"] = True
        try:
            proc.wait(6)
        except Exception:  # noqa: BLE001
            try:
                proc.kill()
                proc.wait(3)
            except Exception:  # noqa: BLE001
                pass

    def ultima(self, mid: str) -> dict[str, Any]:
        with self.lock:
            a = dict(self.atual or {})
        return a if a.get("id") == mid else {}

    def orientar(self, texto: str) -> dict[str, Any]:
        with self.lock:
            if not self.rodando() or not self.atual:
                return {"ok": False, "erro": "sem_missao"}
            alvo = "respostas" if self.atual.get("pergunta") else "orientacoes"
            self.atual[alvo].append(str(texto)[:500])
            self.atual["pergunta"] = ""
        return {"ok": True, "como": alvo}

    def parar(self) -> dict[str, Any]:
        with self.lock:
            if not self.rodando() or not self.atual:
                return {"ok": False, "erro": "sem_missao"}
            self.atual["parar"] = True
            proc = self.proc
        def _garantir() -> None:  # se o processo não sair sozinho em 8 s, encerra
            try:
                proc.wait(8)
            except Exception:  # noqa: BLE001
                proc.kill()
        threading.Thread(target=_garantir, daemon=True).start()
        return {"ok": True}

    def estado(self) -> dict[str, Any]:
        with self.lock:
            a = dict(self.atual or {})
        if not a:
            return {"ok": True, "missao": None}
        a.pop("orientacoes", None)
        a.pop("respostas", None)
        a["rodando"] = self.rodando()
        a["minutos"] = round((time.time() - a.get("inicio", time.time())) / 60, 1)
        return {"ok": True, "missao": a}

    # ---------- processo da missão ----------
    def evento(self, d: dict[str, Any]) -> None:
        with self.lock:
            a = self.atual
            if not a or d.get("id") != a.get("id"):
                return
            tipo = d.get("tipo")
            if tipo == "passo":
                a["passos"] = d.get("n", a["passos"])
                a["ultimo"] = str(d.get("pensamento") or "")[:300]
            elif tipo == "falar" and (a.get("propria") or a.get("quieta")):
                pass  # atividade dela: se quiser contar algo ao usuário, ela decide depois (services/vida.py)
            elif tipo == "falar":
                agora = time.time()
                if agora - self.ultima_fala >= FALA_INTERVALO:
                    self.ultima_fala = agora
                    self._fala(str(d.get("texto") or ""))
            elif tipo == "pergunta":
                a["pergunta"] = str(d.get("texto") or "")
                pre = "Preciso da sua confirmação: " if d.get("confirmar") else "Pergunta da missão: "
                self._fala(pre + a["pergunta"], prioridade=True)
                self._aviso(("Kira (missão) precisa de você: " if not d.get("confirmar") else "Kira (missão) pede confirmação: ")
                            + a["pergunta"] + "\nMe responda por voz ou no chat da Kira que a missão continua de onde parou.")
            elif tipo == "fim":
                if self.barra:
                    try:
                        self.barra(False)
                    except Exception:  # noqa: BLE001
                        pass
                a["status"] = str(d.get("status") or "fim")
                a["resumo"] = str(d.get("resumo") or "")
                if a.get("propria"):
                    return
                fala = {"concluida": "Missão concluída. ", "parada": "Parei a missão. ", "impossivel": "Não consegui terminar a missão. ",
                        "erro": "A missão deu erro. ", "tempo": "A missão passou do tempo e parei. ", "limite": "A missão ficou longa demais e parei. "}
                if not a.get("quieta"):  # desenho pedido: quem conta como ficou é ela, com a nota (services/vida_fazeres.py)
                    self._fala(fala.get(a["status"], "Missão encerrada. ") + a["resumo"][:400], prioridade=True)
                if a["status"] != "parada":
                    self._aviso("Kira (missão): " + fala.get(a["status"], "Missão encerrada. ") + a["resumo"][:900])

    def comandos(self, mid: str) -> dict[str, Any]:
        with self.lock:
            a = self.atual
            if not a or a.get("id") != mid:
                return {"parar": True}
            out = {"parar": a["parar"], "orientacoes": a["orientacoes"], "respostas": a["respostas"]}
            a["orientacoes"], a["respostas"] = [], []
            return out

    # ---------- falas ----------
    def _aviso(self, texto: str) -> None:
        if self.avisar:
            try:
                self.avisar(texto)
            except Exception:  # noqa: BLE001 — aviso escrito nunca derruba a missão
                pass

    def _fala(self, texto: str, prioridade: bool = False) -> None:
        texto = texto.strip()
        if not texto:
            return
        item = {"id": uuid.uuid4().hex[:10], "texto": texto, "t": time.time()}
        if prioridade:
            self.voz = [v for v in self.voz if v.get("prioridade")]  # progresso velho perde a vez
            item["prioridade"] = True
        self.voz.append(item)
        self.voz = self.voz[-6:]

    def voice_pending(self) -> list[dict[str, Any]]:
        with self.lock:
            agora = time.time()
            self.voz = [v for v in self.voz if v.get("prioridade") or agora - v["t"] < 40]  # progresso vencido some
            return list(self.voz)

    def ack(self, vid: str) -> bool:
        with self.lock:
            n = len(self.voz)
            self.voz = [v for v in self.voz if v["id"] != vid]
            return len(self.voz) != n

    @staticmethod
    def _limpa_antigas(manter: int = 30) -> None:
        try:
            arqs = sorted(PASTA.glob("m*.json"), key=lambda p: p.stat().st_mtime, reverse=True)
            for velho in arqs[manter:]:
                for f in PASTA.glob(velho.stem + "*"):
                    f.unlink(missing_ok=True)
        except OSError:
            pass


def register(app: FastAPI, *, only_kira: Callable[[Request], bool], token: str) -> Missoes:
    m = Missoes(token)
    app.state.missoes = m

    def guard(request: Request) -> None:
        if not only_kira(request):
            raise HTTPException(status_code=403)

    @app.post("/api/missao/iniciar")
    async def missao_iniciar(request: Request, payload: dict = Body(default={})):
        guard(request)
        return await asyncio.to_thread(m.iniciar, payload.get("objetivo") or "")  # pode esperar ela largar o que fazia

    @app.post("/api/missao/orientar")
    async def missao_orientar(request: Request, payload: dict = Body(default={})):
        guard(request)
        return m.orientar(payload.get("texto") or "")

    @app.post("/api/missao/responder")
    async def missao_responder(request: Request, payload: dict = Body(default={})):
        guard(request)
        return m.orientar(payload.get("texto") or "")

    @app.post("/api/missao/parar")
    async def missao_parar(request: Request):
        guard(request)
        return m.parar()

    @app.get("/api/missao/estado")
    async def missao_estado(request: Request):
        guard(request)
        return m.estado()

    @app.post("/api/missao/evento")
    async def missao_evento(request: Request, payload: dict = Body(default={})):
        guard(request)
        m.evento(payload)
        return {"ok": True}

    @app.get("/api/missao/comandos")
    async def missao_comandos(request: Request, id: str = ""):
        guard(request)
        return m.comandos(id)

    @app.get("/api/missao/voice-pending")
    async def missao_voice_pending(request: Request):
        guard(request)
        return {"ok": True, "items": m.voice_pending()}

    @app.post("/api/missao/voice-ack/{voice_id}")
    async def missao_voice_ack(voice_id: str, request: Request):
        guard(request)
        return {"ok": m.ack(voice_id)}

    return m


__all__ = ["register", "Missoes"]
