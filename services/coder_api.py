"""Rotas dos trabalhos de código da Kira (services/coder_jobs.py) e a telinha "Kira trabalhando" (interface/coder.html)."""

from __future__ import annotations
from services.kira_user import kira_user_name  # instalador: nome escolhido pelo usuário
from services.kira_user import kira_user_name  # instalador: nome do usuário (antes 'o usuário' fixo)

import asyncio
import logging
import subprocess
import sys
import threading
import time
from collections.abc import Callable
from pathlib import Path
from typing import Any

from fastapi import Body, FastAPI, HTTPException, Request
from fastapi.responses import HTMLResponse

from services import coder_jobs as cj

logger = logging.getLogger("kira.app.coder")


def register(app: FastAPI, *, only_kira: Callable[[Request], bool], interface_dir: Path, open_window: Callable[[], Any],
             close_window: Callable[[], None], restart: Callable[[], bool], send_apk: Callable[[Path], dict[str, Any]], send_file: Callable[[Path, str, str], dict[str, Any]],
             undo: Callable[[], dict[str, Any]]) -> cj.CoderJobs:
    state: dict[str, Any] = {"close_timer": None}

    def on_change(job: cj.Job) -> None:
        timer = state.get("close_timer")
        if job.state in ("rodando", "na fila"):
            if timer:
                timer.cancel()
                state["close_timer"] = None
            if not state.get("shown"):
                state["shown"] = True
                threading.Thread(target=_safe_open, daemon=True).start()
        elif not timer and job.state != "pausado":  # terminou: a telinha mostra o fim por 40 s e some
            state["close_timer"] = threading.Timer(40.0, _safe_close)
            state["close_timer"].start()

    def _safe_open() -> None:
        try:
            open_window()
        except Exception as exc:  # noqa: BLE001
            logger.warning("CODER_WINDOW_OPEN_FAILED reason=%s", exc)

    def _safe_close() -> None:
        state["close_timer"] = None
        state["shown"] = False
        try:
            close_window()
        except Exception:  # noqa: BLE001
            pass

    jobs = cj.CoderJobs(on_change=on_change)

    def deliver_apk(job: cj.Job) -> None:
        apk = cj.APK_OUT if cj.APK_OUT.is_file() else Path("D:/KiraAndroid/build/app/outputs/apk/release/app-release.apk")
        if not apk.is_file() or apk.stat().st_mtime < job.started:
            jobs._say(job, "Não achei o APK novo para mandar; parece que a compilação não terminou. Quer que eu tente de novo?")
            return
        result = send_apk(apk)
        if not (result.get("success") or result.get("ok")):
            jobs._say(job, f"Não consegui mandar o APK no WhatsApp: {result.get('message') or 'o WhatsApp não respondeu'}. "
                           "Ele está na área de trabalho, Kira.apk.")
        else:
            logger.info("CODER_APK_SENT")

    def apply_restart(job: cj.Job) -> None:
        cj.write_after_restart(job)
        if job.restore:  # vigia: se a versão nova não abrir, volta para a de antes
            flags = 0x00000008 | 0x00000200
            subprocess.Popen([sys.executable, str(cj.ROOT / "tools" / "kira_update_guard.py"), job.restore], cwd=str(cj.ROOT),
                             creationflags=flags, stdin=subprocess.DEVNULL, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL,
                             close_fds=True)
        time.sleep(1.5)
        # outro trabalho rodando ou na fila: o reinício espera ele acabar (reiniciar no meio matava o trabalho)
        for _ in range(1440):
            if not any(j.state in ("rodando", "na fila") for j in jobs.jobs.values()):
                break
            time.sleep(5)
        logger.info("CODER_RESTART job=%s", job.id)
        restart()

    def zip_and_send(hint: str, contact: str) -> dict:
        """'Põe em zip e manda pro fulano': compacta o projeto (sem node_modules/.git/venv) e manda no WhatsApp."""
        folder = cj.find_folder(hint) if hint.strip() else jobs.last_folder
        if folder is None:
            return {"ok": False, "fala": "Não sei qual projeto compactar: pergunte o nome da pasta."}
        out = cj.zip_folder(folder, Path.home() / "Documents" / "Kira" / "Arquivos")
        if not contact.strip():
            return {"ok": True, "fala": f"Compactei: {out.name}, em Documentos, Kira, Arquivos."}
        result = send_file(out, contact, f"Kira: {folder.name} em zip.")
        sent = bool(result.get("success") or result.get("ok"))
        return {"ok": sent, "fala": f"Compactei {folder.name} e mandei para {result.get('contact') or contact}." if sent else
                f"Compactei {out.name}, mas não consegui mandar: {result.get('message') or 'o WhatsApp não respondeu'}."}

    jobs.after_ack.update({"enviar_apk": deliver_apk, "reiniciar": apply_restart})
    app.state.coder_restarted = cj.pending_restart() is not None  # a UI inicia a sessão sozinha
    jobs.say_after_restart()  # voltou de um reinício pedido por ela: a fala espera a sessão começar
    app.state.coder_jobs = jobs
    if jobs.retomar_pausados():
        logger.info("CODER_PAUSADOS_RETOMADOS")

    def abrir_resultado(job_id: str = "") -> dict:
        """Abre na tela o que ela fez (a página do projeto, o .bat que inicia ou a pasta)."""
        import os

        alvo = jobs.resultado(job_id)
        if alvo is None:
            return {"ok": False, "fala": "Não tem nada pronto para abrir."}
        if alvo.suffix.lower() == ".bat":
            subprocess.Popen(["cmd.exe", "/c", "start", "", str(alvo)], cwd=str(alvo.parent), creationflags=0x08000000)
        elif alvo.suffix.lower() in (".html", ".htm") and cj.ck._navegador():  # sem o "como você deseja abrir este arquivo?"
            subprocess.Popen([cj.ck._navegador(), "--new-window", alvo.resolve().as_uri()])
        else:
            os.startfile(str(alvo))  # noqa: S606 - arquivo que ela mesma criou
        return {"ok": True, "fala": f"Abri {alvo.name}."}

    @app.post("/api/claude/tarefa")
    async def coder_task(request: Request, payload: dict = Body(default={})) -> dict:
        if not only_kira(request):
            raise HTTPException(status_code=403, detail="so a Kira")
        acao = str(payload.get("acao") or "fazer").lower()
        cur = jobs.current()
        if acao.startswith("projetos") or acao == "listar":
            mem = cj.projects_memory()
            itens = sorted(mem.items(), key=lambda kv: -(kv[1].get("ultimo") or 0))[:12]
            if not itens:
                return {"ok": True, "fala": "Ainda não temos nenhum projeto com memória."}
            return {"ok": True, "fala": "Projetos com memória: " + "; ".join(f"{v.get('nome')} (última vez {(v.get('historico') or [{}])[0].get('quando', '?')})" for _, v in itens)}
        if acao.startswith("abrir") or acao.startswith("retomar") or acao.startswith("voltar"):
            folder = cj.find_folder(str(payload.get("pasta") or "")) or cj.find_existing_project(str(payload.get("pasta") or ""))
            if folder is None:
                return {"ok": False, "fala": "Não achei esse projeto. Diga o nome da pasta."}
            jobs.last_folder = folder
            cj._save_last_folder(folder)
            brief = cj.project_brief(folder)
            return {"ok": True, "fala": (brief or f"Projeto {folder.name} aberto; ainda não fizemos nada nele juntos.") +
                    " Daqui pra frente os pedidos de código continuam NESTE projeto e na mesma sessão (lembro de tudo)."}
        if acao.startswith("mostr"):
            return await asyncio.to_thread(abrir_resultado)
        if acao.startswith("desfa"):
            return await asyncio.to_thread(undo)
        if acao.startswith("status") or acao.startswith("trabalhos") or acao.startswith("historico"):
            # 2026-12-18: também conta o que já terminou (resultado/erro) e a fila, não só "não estou fazendo nada"
            return {"ok": True, "fala": cj.status_text(jobs, historico=not acao.startswith("status"))}
        if acao.startswith("config") or acao.startswith("modelo") or acao.startswith("nivel"):
            cfg = cj.save_config(modelo=payload.get("modelo") if "modelo" in payload else None,
                                 nivel=str(payload.get("nivel") or "") or None)
            return {"ok": True, "fala": f"Daqui pra frente uso {cfg['modelo'] or 'o modelo padrão'} no nível "
                                        f"{cj.EFFORT_PT.get(cfg['nivel'], cfg['nivel'])}."}
        if acao.startswith("zip") or acao.startswith("compact") or acao.startswith("enviar"):
            return await asyncio.to_thread(zip_and_send, str(payload.get("pasta") or ""), str(payload.get("contato") or ""))
        if acao.startswith("cancel") or acao.startswith("para"):
            ok = bool(cur) and jobs.cancel(cur.id)
            return {"ok": ok, "fala": "Parei." if ok else "Não tinha nada rodando."}
        images = [p.strip() for p in str(payload.get("imagens") or "").replace(";", ",").split(",") if Path(p.strip()).is_file()]
        if payload.get("print_tela") in (True, "true", "sim", 1, "1"):
            shot = await asyncio.to_thread(cj.grab_screen)
            if shot:
                images.append(shot)
        if acao.startswith("respond") or acao.startswith("contin"):
            texto = " ".join(str(payload.get("resposta") or payload.get("pedido") or "").split())[:6000]
            if not texto:
                return {"ok": False, "fala": "NÃO FEITO: falta o que ele respondeu."}
            job = jobs.reply(texto, images)
            if isinstance(job, str) and job.startswith("Não tem trabalho"):
                # 2026-11-17: "continuar" sem trabalho aberto respondia "não tem trabalho" e ela mandava ele começar de novo
                job = jobs.start(texto, "editar", "", str(payload.get("pasta") or ""), images)
            if isinstance(job, str):
                return {"ok": not job.startswith("Não"), "fala": f"NÃO FEITO: {job}" if job.startswith("Não") else job}
            return {"ok": True, "fala": "Passei a resposta e o trabalho continuou. Diga só que vai continuar; você avisa quando terminar."}
        pedido = " ".join(str(payload.get("pedido") or payload.get("resposta") or "").split())[:6000]
        if not pedido:  # veio vazio: vale o que ele acabou de dizer
            pedido = await asyncio.to_thread(cj.last_user_text)
            if cj.so_quer_ver(pedido):
                return await asyncio.to_thread(abrir_resultado)
            if pedido:
                pedido = f"O {kira_user_name()} disse: \"{pedido}\""
        if not pedido:
            return {"ok": False, "fala": "NÃO COMEÇOU: diga o que é para fazer."}
        waiting = jobs.waiting()
        tipo, nome, pasta = str(payload.get("tipo") or "projeto"), str(payload.get("nome") or ""), str(payload.get("pasta") or "")
        if tipo == "projeto" and not pasta and (feito := cj.e_mudanca_em(pedido)):
            tipo, pasta, nome = "editar", str(feito), ""
        logger.info("CODER_PEDIDO tipo=%s nome=%s pasta=%s", tipo, nome or "-", pasta or "-")
        jobs.last_activity = time.time()  # já estou cuidando: o começo automático não abre outro enquanto ela decide
        decisoes = await asyncio.to_thread(jobs.pensar_antes, pedido, tipo, nome, pasta)
        job = jobs.start(pedido, tipo, nome or str(decisoes.get("nome") or ""), pasta, images, decisoes=decisoes)
        if isinstance(job, str):
            if job.startswith("JÁ ESTOU"):
                return {"ok": True, "fala": job}
            return {"ok": False, "fala": f"NÃO COMEÇOU: {job} Não diga que vai fazer."}
        fila = " (começo assim que terminar o trabalho atual)" if job.state == "na fila" else ""
        if waiting is not None:
            fila += (f" Atenção: o trabalho '{waiting.title}' ainda espera resposta à dúvida '{waiting.question}'; se o que ele "
                     "disse era a resposta, use acao='responder'.")
        mostrar = ""
        if job.kind in ("kira", "apk"):  # 2026-11-17 (o usuário): mostrar na hora como vai ficar, não só dizer "combinado"
            mostrar = (" AGORA chame criar_painel (acao='mostrar', tipo='info', titulo='Vai ficar assim') com um exemplo "
                       "concreto de como vai ficar (a frase exata, o que aparece na tela, passo a passo), e diga que quando "
                       "terminar o relatório aparece no painel do canto.")
        if job.decisoes:
            d = job.decisoes
            return {"ok": True, "fala": f"Começou{fila}. A Kira (você, não o {kira_user_name()}) escolheu sozinha; fale \"eu escolhi\": chama {job.title}; {d.get('ideia', '')} Visual: {d.get('visual', '')} "
                                        f"Seu toque: {d.get('toque_meu', '-')} Conte isso com o seu jeito em 1 ou 2 frases, sem prometer outro "
                                        "visual nem outra coisa; você avisa quando terminar."}
        return {"ok": True, "fala": f"Começou{fila}. Diga só que vai fazer (sem inventar visual, cor ou detalhe) e continue a conversa; você avisa quando terminar.{mostrar}"}

    @app.get("/api/coder/restarted")
    async def coder_restarted():
        """A Kira reabriu por mudança no código dela? (o agente pula a saudação; só fala o 'terminei, confere')."""
        return {"ok": True, "restarted": bool(getattr(app.state, "coder_restarted", False))}

    @app.get("/coder")
    async def coder_page():
        return HTMLResponse((interface_dir / "coder.html").read_text(encoding="utf-8"), headers={"Cache-Control": "no-cache"})

    @app.get("/api/coder/current")
    async def coder_current(since: int = 0):
        job = jobs.current()
        if job:
            return {"ok": True, "job": job.public(max(0, since))}
        # acabou de reiniciar: mostra o último trabalho salvo (o relatório fica até o usuário fechar)
        saved = sorted(cj.DATA.glob("*.json"), key=lambda f: f.stat().st_mtime)
        if not saved:
            return {"ok": True, "job": None}
        try:
            import json as _json

            data = _json.loads(saved[-1].read_text(encoding="utf-8"))
        except (OSError, ValueError):
            return {"ok": True, "job": None}
        data.pop("pedido", None)
        data["linhas"] = data.get("linhas", [])[max(0, since):]
        return {"ok": True, "job": data}

    @app.get("/api/coder/foto/{job_id}")
    async def coder_foto(job_id: str):
        from fastapi.responses import FileResponse

        foto = cj.DATA / f"{job_id}.png"
        if not job_id.isalnum() or not foto.is_file():
            raise HTTPException(status_code=404)
        return FileResponse(foto, headers={"Cache-Control": "no-store"})

    @app.post("/api/coder/abrir")
    async def coder_abrir(request: Request):
        if not only_kira(request):
            raise HTTPException(status_code=403)
        return await asyncio.to_thread(abrir_resultado)

    @app.post("/api/coder/cancel")
    async def coder_cancel(request: Request):
        if not only_kira(request):
            raise HTTPException(status_code=403)
        job = jobs.current()
        return {"ok": bool(job) and jobs.cancel(job.id)}

    @app.post("/api/coder/close")
    async def coder_close(request: Request):
        if not only_kira(request):
            raise HTTPException(status_code=403)
        threading.Thread(target=_safe_close, daemon=True).start()
        return {"ok": True}

    @app.get("/api/coder/voice-pending")
    async def coder_voice_pending(request: Request):
        if not only_kira(request):
            raise HTTPException(status_code=403)
        return {"ok": True, "items": jobs.voice_pending()}

    @app.post("/api/coder/voice-ack/{voice_id}")
    async def coder_voice_ack(voice_id: str, request: Request):
        if not only_kira(request):
            raise HTTPException(status_code=403)
        return {"ok": jobs.ack(voice_id)}

    return jobs


__all__ = ["register"]
