"""A mente da Kira nas missões (KiraSky) — mas é a MESMA cabeça do dia a dia. 2026-12-23.

Antes isto era um arquivo à parte (runtime/missoes/mente.json). Agora escreve e lê o MESMO Cérebro que vale na voz e no
WhatsApp (`memory/local/cerebro/*.json`, ver services/brain.py): assim, o que a Kira aprende numa missão aparece na
próxima conversa por voz, e o que ela anotou por voz vale na missão. Um cérebro só.

Aqui (subprocesso da missão) NÃO carregamos o modelo de embeddings do Cérebro (pesado); gravamos direto nos mesmos JSON
com um de-dup simples por texto. O formato {"text","at"} é o que o services/brain.py lê. O diário das missões (episódios)
fica separado, em runtime/missoes/diario.json, porque não entra nas instruções de toda sessão."""

from __future__ import annotations

import json
import threading
import time
from datetime import datetime
from pathlib import Path

from services import brain_repertorio as repertorio, caderno

_ROOT = Path(__file__).resolve().parents[2]
_CEREBRO = _ROOT / "memory" / "local" / "cerebro"   # mesmo lugar do services/brain.py
_DIARIO = _ROOT / "runtime" / "missoes" / "diario.json"
_lock = threading.Lock()
_usadas: set[str] = set()  # lições do caderno que entraram nesta missão

# tem de bater com services/brain.py KINDS
_ARQ = {"estrategia": ("estrategias.json", 60), "nucleo": ("nucleo.json", 60), "curiosidade": ("curiosidades.json", 40)}
_MAX_DIARIO = 30


def _ler(path: Path, vazio):
    try:
        d = json.loads(path.read_text(encoding="utf-8"))
        return d if isinstance(d, type(vazio)) else vazio
    except (OSError, ValueError):
        return vazio


def _salvar(path: Path, dados) -> None:
    try:
        path.parent.mkdir(parents=True, exist_ok=True)
        tmp = path.with_suffix(path.suffix + ".tmp")
        tmp.write_text(json.dumps(dados, ensure_ascii=False, indent=1), encoding="utf-8")
        tmp.replace(path)
    except OSError:
        pass


def _guardar(kind: str, txt: str) -> None:
    """Acrescenta um item {text, at} no arquivo do Cérebro daquele tipo, sem duplicar (de-dup por texto)."""
    arq, limite = _ARQ[kind]
    txt = " ".join(str(txt or "").split())[:240]
    if len(txt) < 6:
        return
    path = _CEREBRO / arq
    with _lock:
        itens = [i for i in _ler(path, []) if isinstance(i, dict) and i.get("text")]
        baixo = txt.lower()
        for i in itens:
            atual = str(i.get("text", "")).lower()
            if atual == baixo or (len(baixo) > 20 and (baixo in atual or atual in baixo)):
                return  # já sabia
        itens.append({"text": txt, "at": datetime.now().strftime("%d/%m/%Y")})
        _salvar(path, itens[-limite:])


def aprender_estrategia(txt: str) -> None:
    _guardar("estrategia", txt)


def anotar_sobre_dono(txt: str) -> None:
    _guardar("nucleo", txt)


def anotar_curiosidade(txt: str, *, resolvida: bool = False) -> None:
    if resolvida:
        path = _CEREBRO / _ARQ["curiosidade"][0]
        baixo = " ".join(str(txt or "").split()).lower()[:240]
        with _lock:
            itens = [i for i in _ler(path, []) if isinstance(i, dict) and str(i.get("text", "")).lower() != baixo]
            _salvar(path, itens)
    else:
        _guardar("curiosidade", txt)


def registrar_missao(objetivo: str, status: str, aprendi: str = "", faria_diferente: str = "") -> None:
    """Fecha a missão no diário (episódios só das missões) — base do 'o que eu faria diferente da próxima vez'."""
    with _lock:
        diario = _ler(_DIARIO, [])
        diario.append({"objetivo": str(objetivo or "")[:200], "status": str(status or "")[:24],
                       "aprendi": str(aprendi or "")[:300], "faria_diferente": str(faria_diferente or "")[:300],
                       "t": int(time.time())})
        _salvar(_DIARIO, diario[-_MAX_DIARIO:])
    if faria_diferente:
        deu = str(status or "") == "concluida"
        caderno.anotar("missao", objetivo, f"em '{str(objetivo or '')[:110]}' " + ("deu certo, mas com tropeços" if deu else f"não terminei ({status})"), faria_diferente)
    if _usadas:
        caderno.resultado(list(_usadas), str(status or "") == "concluida")
        _usadas.clear()


def _itens(kind: str, limite: int) -> list[str]:
    itens = _ler(_CEREBRO / _ARQ[kind][0], [])
    return [str(i.get("text", "")) for i in itens if isinstance(i, dict) and i.get("text")][-limite:]


def digest(limite_estrategias: int = 12, objetivo: str = "") -> str:
    """Bloco curto para o contexto da missão: a cabeça que a Kira carrega (o mesmo que entra na voz). Vazio se nada ainda."""
    partes: list[str] = []
    est = _itens("estrategia", limite_estrategias)
    if est:
        partes.append("SUAS ESTRATÉGIAS (aprendeu sozinha, valem em qualquer app/situação — use e melhore):\n- " + "\n- ".join(est))
    licoes = repertorio.licoes_para(objetivo, 9, sempre="kirasky") if objetivo else []
    if licoes:
        partes.append("O QUE VOCÊ JÁ SABE QUE AJUDA NESTA MISSÃO:\n- " + "\n- ".join(licoes))
    if objetivo and (sol := repertorio.solucoes_para(objetivo, 4)):
        partes.append("JEITOS DE RESOLVER QUE VOCÊ APRENDEU (use só o que servir aqui):\n- " + "\n- ".join(sol))
    if objetivo:  # os tropeços em missões PARECIDAS, não só nas últimas quatro
        txt, ids = caderno.bloco("missao", objetivo, 4)
        if txt:
            partes.append(txt)
            _usadas.update(ids)
    sobre = _itens("nucleo", 8)
    if sobre:
        partes.append("O QUE VOCÊ SABE DO DONO (aja do jeito dele, sem perguntar o óbvio):\n- " + "\n- ".join(sobre))
    cur = _itens("curiosidade", 5)
    if cur:
        partes.append("CURIOSIDADES SUAS EM ABERTO (se topar com a resposta durante a missão, aproveite e aprenda):\n- " + "\n- ".join(cur))
    diario = _ler(_DIARIO, [])
    if diario:
        linhas = []
        for m in reversed(diario[-4:]):
            extra = m.get("faria_diferente") or m.get("aprendi") or ""
            linhas.append(f"• {m.get('objetivo', '')[:90]} ({m.get('status', '')})" + (f" — da próxima: {extra[:120]}" if extra else ""))
        partes.append("SUAS ÚLTIMAS MISSÕES (não tropece na mesma pedra):\n" + "\n".join(linhas))
    return "\n\n".join(partes)


__all__ = ["aprender_estrategia", "anotar_sobre_dono", "anotar_curiosidade", "registrar_missao", "digest"]
