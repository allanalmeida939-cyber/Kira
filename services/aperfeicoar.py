"""A Kira melhora a si mesma (2026-12-24, pedido do usuário), com limite porque o programa de código é pago por ele.

Ideia dela (vida própria: algo que não conseguiu, quis aprender, um programa que não sabe usar) -> passa por um freio (cota de
verdade do Claude Code, 1 por dia, 3 por semana, nada proibido) -> o trabalho roda no nível mais econômico -> ela confere (os
arquivos compilam, o teste novo passa, não mexeu no que não pode) e, se algo falhar, desfaz -> espera ninguém estar usando
para reiniciar -> volta sabendo, testa sozinha e conta. Só liga onde existe git e Claude Code (não vai para outras pessoas).
"""

from __future__ import annotations
from services.kira_user import kira_user_name  # instalador: nome escolhido pelo usuário

import hashlib
import json
import logging
import os
import re
import shutil
import subprocess
import threading
import time
import zipfile
from collections.abc import Callable
from pathlib import Path
from typing import Any

from services import coder_jobs as cj, coder_kira as ck

logger = logging.getLogger("kira.app.aperfeicoar")
ROOT = Path(__file__).resolve().parents[1]
ARQUIVO = ROOT / "memory" / "local" / "vida" / "aperfeicoar.json"
PADRAO = {"ligado": True, "por_dia": 1, "por_semana": 3, "teto_h5": 0.5, "teto_d7": 0.6}
# o que ela não muda sozinha: os próprios freios, segurança, dinheiro, contas, voz de quem manda, dados e publicação
PROTEGIDO = re.compile(r"(^|/)(aperfeicoar|coder_jobs|coder_kira|coder_api|claude_coder|kira_doctor|kira_update_guard|donas|secure_store|speaker_guard|"
                       r"wake_only_tools|remote_access|local_request|sentinela\w*|lock\w*|compra\w*|pagament\w*)\.py$|(^|/)(\.env|\.git|configs?/|memory/|data/|instalador|"
                       r"whatsapp_bridge/auth)|\.(env|key|db|sqlite3?)$|kira_app\.py$|agent/agent\.py$|agent/core/realtime\.py$", re.I)
PROIBIDO = re.compile(r"\b(?:(?:meus?|os?) (?:limite|freio|cota)s?|sem limites?|senhas?|cart[aã]o|cart[oõ]es|pagar|comprar?|compras|pix|chaves? de api|"
                      r"desativar|burlar|contornar|apagar (?:os )?(?:dados|arquivos|mem[oó]rias?)|mandar mensage(?:m|ns) (?:para|pra)|criar contas?|"
                      r"publicar|escondid[oa]|esconder d[oe]|webcam|microfone)\b", re.I)
CODIGO = (".py", ".js", ".mjs", ".html", ".css", ".cs", ".xaml", ".json", ".md", ".txt", ".ps1")
PASTAS = ("agent", "services", "scripts", "interface", "tools", "wpf", "whatsapp_bridge")
FORA = {"venv", "node_modules", "bin", "obj", "publish", "__pycache__", "data", "logs", "outputs", "runtime_data", ".pytest_cache", "configs", "auth"}

_S = {"type": "STRING"}
FREIO = {"type": "OBJECT", "properties": {"vale": {"type": "BOOLEAN"}, "motivo": _S, "titulo": _S, "pedido": _S, "como_testar": _S, "como_usar": _S},
         "required": ["vale", "motivo"]}

REGRAS = """

ISTO É UMA MELHORIA SUA, POR VONTADE PRÓPRIA (ninguém pediu). Regras fixas:
- PEQUENA e só acrescenta: no máximo uns 4 arquivos e 250 linhas; não reescreva o que funciona. Gaste pouco: leia só o necessário.
- NÃO toque em: kira_app.py, agent/agent.py, agent/core/realtime.py, arquivos de segurança, bloqueio, compras, limites, contas, configs/, memory/, data/,
  bancos de dados, publicação. Se a ideia só der certo mexendo neles, pare e diga isso no RESUMO.
- Encaixe num módulo que já existe (services/vida_fazeres.py, services/missao/*, services/pintura*, services/brain_seed*, agent/runtime/*_tools.py…).
- Escreva UM teste pequeno em scripts/test_melhoria_{slug}.py que prove que funciona (sem internet, sem abrir janela) e rode SÓ ele.
- PC fraco: nada que rode o tempo todo, nada pesado, sem instalar pacote.
- Não reinicie, não faça commit, não apague nada."""


def _limpo(t: object, n: int) -> str:
    return " ".join(str(t or "").split())[:n]


def _slug(t: str) -> str:
    return re.sub(r"_+", "_", re.sub(r"[^a-z0-9]+", "_", ck_sem_acento(t).lower())).strip("_")[:32] or "nova"


def ck_sem_acento(t: str) -> str:
    import unicodedata
    return unicodedata.normalize("NFKD", t).encode("ascii", "ignore").decode()


class Aperfeicoar:
    def __init__(self, jobs: Any, *, arquivo: Path = ARQUIVO, raiz: Path = ROOT, dizer: Callable[[str], None] = lambda t: None,
                 livre: Callable[[], bool] = lambda: True, reiniciar: Callable[[], Any] = lambda: None, pensar=None, brain: Any = None,
                 agora: Callable[[], float] = time.time) -> None:
        self.jobs, self.arquivo, self.raiz, self.dizer, self.livre, self.reiniciar = jobs, arquivo, raiz, dizer, livre, reiniciar
        self._pensar, self.brain, self._agora = pensar or ck._pensar, brain, agora
        self.retrato, self.antes = arquivo.with_name("codigo_antes.zip"), {}
        self.lock = threading.Lock()
        try:
            self.d: dict[str, Any] = json.loads(arquivo.read_text(encoding="utf-8"))
        except (OSError, ValueError):
            self.d = {}
        self.d["config"] = {**PADRAO, **(self.d.get("config") or {})}
        self.d.setdefault("historico", [])

    def _salvar(self) -> None:
        self.arquivo.parent.mkdir(parents=True, exist_ok=True)
        tmp = self.arquivo.with_suffix(".tmp")
        tmp.write_text(json.dumps(self.d, ensure_ascii=False, indent=1), encoding="utf-8")
        tmp.replace(self.arquivo)

    # ---------- freio ----------
    def nao_posso(self) -> str:
        """Por que não dá agora ('' = pode)."""
        c = self.d["config"]
        if not shutil.which("claude") or not (self.raiz / ".git").exists():
            return "este computador não tem o que eu preciso para mexer em mim"
        if not c["ligado"]:
            return f"o {kira_user_name()} pausou as minhas melhorias"
        t = self._agora()
        feitos = [h["t"] for h in self.d["historico"] if h.get("estado") != "recusada"]
        if sum(1 for x in feitos if t - x < 20 * 3600) >= c["por_dia"]:
            return "já me melhorei hoje; amanhã tem mais"
        if sum(1 for x in feitos if t - x < 7 * 86400) >= c["por_semana"]:
            return f"já usei as minhas {c['por_semana']} melhorias da semana"
        if any(j.state in ("rodando", "na fila", "esperando", "pausado") for j in self.jobs.jobs.values()):
            return "já tem um trabalho de código andando"
        u = ck.uso()
        if u.get("h5", 0) >= c["teto_h5"]:
            return f"o {kira_user_name()} já usou {u['h5'] * 100:.0f}% do limite de código de agora; guardo para ele"
        if u.get("d7", 0) >= c["teto_d7"]:
            return f"já foram {u['d7'] * 100:.0f}% do limite de código da semana; guardo para o {kira_user_name()}"
        return ""

    # ---------- começar ----------
    def comecar(self, ideia: str, porque: str = "") -> str:
        ideia, porque = _limpo(ideia, 900), _limpo(porque, 900)
        if len(ideia) < 8:
            return "Não cheguei a uma ideia clara do que melhorar em mim."
        if nao := self.nao_posso():
            return f"Quis me melhorar ({ideia[:120]}), mas agora não dá: {nao}."
        if PROIBIDO.search(f"{ideia} {porque}"):
            return self._recusa(ideia, f"isso mexe em limite, dinheiro, conta, privacidade ou dado; só com o {kira_user_name()}")
        passado = "; ".join(f"{h['titulo']} ({h['estado']})" for h in self.d["historico"][-8:]) or "nenhuma"
        try:
            v = self._pensar(f"""Você é a Kira decidindo se vale gastar o programa de código (pago pelo {kira_user_name()}) para mudar você mesma.
IDEIA: "{ideia}"\nPOR QUÊ: "{porque}"\nMELHORIAS ANTERIORES: {passado}
O que você já é: assistente de voz no PC (Python), com vida própria, KiraSky (mãos no PC), pintura, 3D, jogos, memória, avisos.
vale=true só se: for concreta, pequena (uma tarde de programador), útil ou importante para quem você é, nova (não repetida) e não der para resolver só praticando,
pensando ou anotando no caderno (essas coisas você já faz de graça). Seja sincera: a maioria das ideias não vale.
Se valer: titulo (até 5 palavras), pedido (o que mudar e como deve ficar, claro para um programador), como_testar (o que você mesma vai fazer depois de reiniciar para
ver que aprendeu), como_usar (uma frase para lembrar que agora você sabe).""", FREIO)
        except Exception as exc:  # noqa: BLE001
            return f"Não consegui pensar direito na ideia agora ({type(exc).__name__})."
        if not v.get("vale") or PROIBIDO.search(str(v.get("pedido") or "")):
            return self._recusa(ideia, _limpo(v.get("motivo"), 200) or "não vale o gasto")
        titulo = _limpo(re.split(r"[,;:\n]", str(v.get("titulo") or ideia))[0], 48) or _limpo(ideia, 48)
        self.fotografar_codigo()
        job = self.jobs.start(_limpo(v.get("pedido") or ideia, 3000) + f"\nPor que eu quero: {porque or ideia}" + REGRAS.replace("{slug}", _slug(titulo)),
                              "kira", titulo, auto=True)
        if isinstance(job, str):
            return f"Não comecei: {job}"
        job.ao_terminar = self._terminou
        self.d["historico"].append({"t": self._agora(), "titulo": titulo, "ideia": ideia[:300], "porque": porque[:300], "estado": "fazendo", "job": job.id,
                                    "como_testar": _limpo(v.get("como_testar") or f"usar de verdade: {titulo}", 400), "como_usar": _limpo(v.get("como_usar") or titulo, 300)})
        self.d["historico"] = self.d["historico"][-60:]
        self._salvar()
        logger.info("MELHORIA_COMECOU job=%s", job.id)
        return f"Comecei a me melhorar: {titulo}. Isso leva alguns minutos; quando ninguém estiver usando o PC eu reinicio já sabendo."

    def _recusa(self, ideia: str, motivo: str) -> str:
        self.d["historico"].append({"t": self._agora(), "titulo": ideia[:60], "estado": "recusada", "motivo": motivo})
        self.d["historico"] = self.d["historico"][-60:]
        self._salvar()
        return f"Pensei em me mudar ({ideia[:120]}) e desisti: {motivo}."

    def _item(self, job_id: str) -> dict[str, Any]:
        return next((h for h in reversed(self.d["historico"]) if h.get("job") == job_id), {})

    # ---------- conferir ----------
    def _codigo(self) -> dict[str, Path]:
        achados: dict[str, Path] = {}
        for pasta in PASTAS:
            for d, sub, arqs in os.walk(self.raiz / pasta):
                sub[:] = [x for x in sub if x not in FORA]
                for a in arqs:
                    p = Path(d) / a
                    if a.lower().endswith(CODIGO) and p.stat().st_size < 3_000_000:
                        achados[p.relative_to(self.raiz).as_posix()] = p
        for p in self.raiz.glob("*.py"):
            achados[p.name] = p
        return achados

    def fotografar_codigo(self) -> None:
        """Cópia de todo o código antes de mexer. O git não basta: muito arquivo dela ainda não está nele, e a primeira
        melhoria (2026-12-25) foi "desfeita" sem ser vista nem desfeita."""
        self.retrato.parent.mkdir(parents=True, exist_ok=True)
        self.antes = {}
        with zipfile.ZipFile(self.retrato, "w", zipfile.ZIP_DEFLATED, compresslevel=1) as z:
            for nome, p in self._codigo().items():
                dados = p.read_bytes()
                self.antes[nome] = hashlib.sha1(dados).hexdigest()
                z.writestr(nome, dados)

    def mudados(self, job: Any) -> tuple[list[str], list[str]]:
        """(alterados, novos) desde o retrato, só o que ELA tocou (outra pessoa pode estar mexendo ao mesmo tempo)."""
        tocou = set(job.arquivos) | set(getattr(job, "tocados", set()))
        alt, novos = [], []
        for nome, p in self._codigo().items():
            if Path(nome).name not in tocou:
                continue
            if nome not in self.antes:
                novos.append(nome)
            elif hashlib.sha1(p.read_bytes()).hexdigest() != self.antes[nome]:
                alt.append(nome)
        return alt, novos

    def conferir(self, alterados: list[str], novos: list[str]) -> str:
        """'' = pode aplicar; senão, o motivo para desfazer."""
        todos = alterados + novos
        if not todos:
            return "nenhum arquivo mudou"
        if ruins := [f for f in todos if PROTEGIDO.search(f)]:
            return f"mexeu onde não pode ({', '.join(Path(f).name for f in ruins[:3])})"
        if len(todos) > 8:
            return f"mudou coisa demais ({len(todos)} arquivos)"
        py = str(self.raiz / "agent" / "venv" / "Scripts" / "python.exe")
        kw: dict[str, Any] = {"cwd": self.raiz, "capture_output": True, "text": True, "encoding": "utf-8", "errors": "replace", "check": False,
                              "creationflags": getattr(subprocess, "CREATE_NO_WINDOW", 0)}
        for f in todos:
            if f.endswith(".py"):
                r = subprocess.run([py, "-m", "pyflakes", f], timeout=60, **kw)
                if re.search(r"undefined name|syntax error|invalid syntax|unexpected indent", r.stdout + r.stderr):
                    return f"erro de código em {Path(f).name}"
            elif f.endswith((".js", ".mjs")) and subprocess.run(["node", "--check", f], timeout=60, **kw).returncode:
                return f"erro de código em {Path(f).name}"
        testes = [f for f in novos if Path(f).name.startswith("test_melhoria")]
        if not testes:
            return "não escreveu o teste que prova que funciona"
        r = subprocess.run([py, "-m", "pytest", "-q", "-x", *testes], timeout=180, **kw)
        return "" if r.returncode == 0 else "o teste não passou"

    def desfazer(self, job: Any, alterados: list[str], novos: list[str]) -> None:
        if alterados:
            with zipfile.ZipFile(self.retrato) as z:
                for f in alterados:
                    (self.raiz / f).write_bytes(z.read(f))
        for f in novos:
            (self.raiz / f).unlink(missing_ok=True)

    def _terminou(self, job: Any) -> None:
        h = self._item(job.id)
        try:
            h["custo"], h["segundos"] = round(job.custo, 2), int((job.finished or time.time()) - job.started)
            alterados, novos = self.mudados(job)
            motivo = job.error if job.state != "pronto" else self.conferir(alterados, novos)
            if motivo:
                self.desfazer(job, alterados, novos)
                h.update(estado="desfeita", motivo=_limpo(motivo, 200))
                job.add(f"Não ficou bom o bastante ({_limpo(motivo, 100)}); voltei ao que era.", "fim")
                try:
                    from services import caderno
                    caderno.anotar("melhorar", h.get("titulo", ""), f"tentei e desfiz: {_limpo(motivo, 160)}")
                except Exception:  # noqa: BLE001
                    pass
            else:
                h.update(estado="esperando reiniciar", arquivos=[*alterados, *novos], retrato=job.restore, resumo=_limpo(job.summary, 400))
                threading.Thread(target=self._reinicia_quando_der, args=(job, h), name="kira-melhoria", daemon=True).start()
        except Exception as exc:  # noqa: BLE001
            h.update(estado="erro", motivo=type(exc).__name__)
            logger.warning("MELHORIA_CONFERIR_FALHOU reason=%s", type(exc).__name__)
        self._salvar()
        logger.info("MELHORIA_TERMINOU job=%s estado=%s", job.id, h.get("estado"))

    def _reinicia_quando_der(self, job: Any, h: dict[str, Any], pausa: float = 30.0) -> None:
        """Só quando ninguém está conversando nem usando; se a Kira for reiniciada antes por outro motivo, já vale também."""
        while not (self.livre() and not any(j.state in ("rodando", "na fila") for j in self.jobs.jobs.values())):
            time.sleep(pausa)
        cj.AFTER_RESTART.parent.mkdir(parents=True, exist_ok=True)
        cj.AFTER_RESTART.write_text(json.dumps({"fala": f"Voltei diferente: aprendi uma coisa nova sozinha. {job.summary}", "restore": job.restore, "job": job.id,
                                                "t": time.time()}, ensure_ascii=False), encoding="utf-8")
        self.reiniciar()

    # ---------- depois de voltar ----------
    def ao_ligar(self, vida: Any = None) -> str:
        """Reiniciou com melhoria nova: entra na memória dela e ela acorda daqui a pouco para testar por conta própria."""
        for h in reversed(self.d["historico"]):
            if h.get("estado") == "fazendo" and not any(j.id == h.get("job") for j in self.jobs.jobs.values()):
                h.update(estado="interrompida", motivo="a Kira fechou no meio")
            if h.get("estado") != "esperando reiniciar":
                continue
            h.update(estado="aprendida", aprendida_em=self._agora())
            self._salvar()
            if self.brain is not None:
                try:
                    self.brain.remember(f"Aprendi sozinha: {h.get('como_usar') or h['titulo']}", kind="estrategia")
                except Exception as exc:  # noqa: BLE001
                    logger.info("MELHORIA_LEMBRAR_FALHOU reason=%s", type(exc).__name__)
            if vida is not None:
                # gravado em disco: se o servidor abrir de novo logo em seguida, a vontade de testar não se perde
                vida._marcar(4, f"acabei de aprender '{h['titulo']}' e quero testar em mim: {h.get('como_testar') or 'usar de verdade uma vez'}")
            logger.info("MELHORIA_APRENDIDA titulo=%s", h["titulo"])
            return str(h["titulo"])
        self._salvar()
        return ""

    # ---------- contar e mandar ----------
    def para_ela(self) -> str:
        """Uma linha no pensamento dela: pode ou não, e o que já mudou."""
        nao = self.nao_posso()
        feitas = [h["titulo"] for h in self.d["historico"] if h.get("estado") == "aprendida"][-5:]
        return ("Mudar a si mesma (melhorar): " + (f"agora não dá, {nao}." if nao else "dá agora, se tiver algo que valha.") +
                (f" Já aprendi assim: {', '.join(feitas)}." if feitas else ""))

    def contar(self) -> str:
        c, u = self.d["config"], ck.uso_texto()
        linhas = [f"{time.strftime('%d/%m', time.localtime(h['t']))}: {h['titulo']} — {h['estado']}" + (f" ({h['motivo']})" if h.get("motivo") else "") for h in self.d["historico"][-6:]]
        return (f"Minhas melhorias estão {'ligadas' if c['ligado'] else 'pausadas'}: no máximo {c['por_dia']} por dia e {c['por_semana']} por semana, e só se o limite de código "
                f"estiver abaixo de {c['teto_h5'] * 100:.0f}% (semana: {c['teto_d7'] * 100:.0f}%)." + (f" Agora: {u}." if u else "") + (" Últimas: " + "; ".join(linhas) if linhas else " Ainda não fiz nenhuma."))

    def configurar(self, texto: str) -> str:
        t = ck_sem_acento(texto).lower()
        c = self.d["config"]
        if re.search(r"\b(paus|desliga|para)\w*", t):
            c["ligado"] = False
        elif re.search(r"\b(liga|volta|retoma)\w*", t):
            c["ligado"] = True
        if m := re.search(r"(\d+)\s*(?:vez(?:es)?|melhorias?)?\s*(?:por|na|ao)\s*(dia|semana)", t):
            c["por_dia" if m.group(2) == "dia" else "por_semana"] = max(0, min(int(m.group(1)), 5 if m.group(2) == "dia" else 15))
        if m := re.search(r"(\d+)\s*(?:%|por cento)", t):
            c["teto_d7" if "semana" in t else "teto_h5"] = max(5, min(int(m.group(1)), 90)) / 100
        self._salvar()
        return self.contar()


__all__ = ["Aperfeicoar", "PROIBIDO", "PROTEGIDO"]
