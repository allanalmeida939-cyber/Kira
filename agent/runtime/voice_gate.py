"""Portão de voz: só a voz do dono chega ao Gemini (2026-12-24).

Antes todo som do microfone ia para o Gemini e a voz só era conferida depois, no fim do trecho. A TV virava pedido e
qualquer barulho de 200 ms interrompia a Kira no meio da frase. Agora o som com voz fica guardado (menos de 1 s), é
comparado com a impressão de voz do dono e:
  - é ele: o que foi guardado sai de uma vez e o resto passa direto;
  - não é: vira silêncio, e o portão continua conferindo (ele pode começar a falar por cima da TV).
Com ele falando, o portão segue conferindo: se ele se cala e sobra a TV, fecha, para o Gemini não achar que ele continua.

Lógica pura: não conhece LiveKit nem o Gemini. `score(audio)` devolve a nota do dono (ou None = não dá para conferir) e
roda em `submit` (uma thread); o resultado é lido no quadro seguinte. Qualquer erro deixa o som passar.
"""

from __future__ import annotations

import logging
import os
from collections import deque
from typing import Callable

import numpy as np

logger = logging.getLogger(__name__)

RATE = 16000
CHECKS_SECONDS = (0.6, 1.1, 1.8)  # voz acumulada em cada conferência; depois da última, bloqueia
# Nota mínima em cada conferência: trecho curto engana mais, então exige mais; reprovar cedo só adia para a próxima.
# Voz real do usuário em 24/12: 0,49 a 0,75; trechos suspeitos de TV: 0,16 a 0,26; vozes sintéticas parecidas: até 0,37.
_EASE = float(os.getenv("KIRA_VOICE_GATE_EASE", "0") or 0)  # 0.05 = mais tolerante (rouco, longe do microfone)
MIN_CHECKS = tuple(m - _EASE for m in (0.42, 0.40, 0.38))
MIN_SPEAKING_EXTRA = 0.03  # interromper a Kira exige um pouco mais de certeza
MIN_SHORT = 0.24  # "sim", "não": nota de trecho curto é fraca; vale com o dono confirmado há pouco
MIN_SHORT_COLD = 0.29  # trecho curto sem confirmação recente ("Kira" depois de muito tempo)
LOST = 0.22  # aberto e a nota caiu abaixo disto em duas conferências: quem fala não é mais ele
MIN_FINAL = 0.34  # frase de 1 a 2 s que já acabou: não haverá outra conferência
OWNER_RECENT_SECONDS = 45.0
END_SILENCE_SECONDS = 0.35  # silêncio que encerra um trecho ainda não conferido
CLOSE_SILENCE_SECONDS = 0.9  # silêncio que fecha o portão aberto (as pausas dele passam inteiras)
RECHECK_SECONDS = 1.0
WINDOW_SECONDS = 1.8
KEEP_SECONDS = 4.0
PRE_ROLL_SECONDS = 0.25  # começo suave da palavra, antes de o volume contar como voz

# Microfone do celular em uso (agent.py liga ao trocar de aparelho). Ali o portão não vale: ele mesmo abre o microfone, o
# app já exige o login dele, e a voz pelo telefone na rua dá nota 0,14 a 0,24 (24/12: 4 falas dele barradas em seguida).
PHONE_MIC = [False]


class VoiceGate:
    def __init__(self, score: Callable[[np.ndarray], float | None], submit) -> None:
        self._score, self._submit = score, submit
        self.state = "idle"  # idle | hold | open | blocked
        self.opened_at: float | None = None  # começo do trecho aprovado (para o reconhecimento usar só ele)
        self.owner_at = -1e9
        self._frames: deque = deque()  # (hora, quadro) ainda não enviados
        self._voice: deque = deque()  # (hora, áudio 16k) com voz
        self._job = None
        self._job_final = False
        self._reset()

    def _reset(self) -> None:
        self.state = "idle"
        self._checks = self._low = 0
        self._voice.clear()
        self._voiced_s = self._since_check = 0.0
        self._last_voice = self._started = 0.0
        self._ending = self._interrupting = False
        self._drop_job = self._job is not None  # resposta de um trecho que já acabou não vale para o próximo

    # ---------------------------------------------------------------- conferência
    def _check(self, now: float, *, final: bool = False) -> None:
        if self._job is not None or not self._voice:
            return
        audio = np.concatenate([a for at, a in self._voice if now - at <= WINDOW_SECONDS + 1.0])[-int(WINDOW_SECONDS * RATE):]
        self._since_check, self._job_final = 0.0, final
        self._job = self._submit(self._score, audio)

    def _result(self, now: float) -> list:
        job = self._job
        if job is None or not job.done():
            return []
        self._job = None
        if self._drop_job:
            self._drop_job = False
            return []
        try:
            note = job.result()
        except Exception as exc:  # noqa: BLE001 - reconhecimento quebrado nunca pode deixar a Kira surda
            logger.warning("VOICE_GATE_FAIL_OPEN reason=%s", type(exc).__name__)
            note = None
        final, seconds = self._job_final, self._voiced_s
        if self.state == "open":
            self._low = self._low + 1 if note is not None and note < LOST else 0
            if note is not None and note >= MIN_CHECKS[-1]:
                self.owner_at = now
            if self._low >= 2:
                logger.info("VOICE_GATE close reason=outra_voz note=%.3f", note)
                self.state, self._low = "blocked", 0
                self._frames.clear()
            return []
        need = (MIN_CHECKS[0] if self.state == "blocked" else MIN_CHECKS[min(self._checks, 2)]) + (MIN_SPEAKING_EXTRA if self._interrupting else 0)
        if final and not self._interrupting and seconds < 1.0:
            need = MIN_SHORT if now - self.owner_at <= OWNER_RECENT_SECONDS else MIN_SHORT_COLD
        elif final and not self._interrupting:
            need = min(need, MIN_FINAL)
        if note is None or note >= need:
            if note is not None and note >= MIN_CHECKS[-1]:
                self.owner_at = now
            return self._open(now, note)
        self._checks += 1
        if final or self._checks >= len(CHECKS_SECONDS):
            if self.state != "blocked":
                logger.info("VOICE_GATE blocked note=%.3f need=%.2f seconds=%.1f kira_speaking=%s", note, need, seconds, self._interrupting)
            self.state = "blocked"
        return []

    def _open(self, now: float, note: float | None) -> list:
        logger.info("VOICE_GATE open note=%s seconds=%.1f held_ms=%d kira_speaking=%s", "-" if note is None else f"{note:.3f}",
                    self._voiced_s, int((now - self._started) * 1000), self._interrupting)
        if self.state == "blocked":  # ele começou a falar por cima da TV: manda só o pedaço que conferiu
            while self._frames and now - self._frames[0][0] > WINDOW_SECONDS + 0.4:
                self._frames.popleft()
        self.state, self._low = "open", 0
        self.opened_at = self._frames[0][0] if self._frames else now
        out = [f for _, f in self._frames]
        self._frames.clear()
        return out

    # ---------------------------------------------------------------- um quadro do microfone
    def feed(self, frame, audio: np.ndarray, *, voiced: bool, kira_speaking: bool, now: float, silence: Callable) -> list:
        """Quadros a mandar agora (nenhum enquanto confere; silêncio quando não é o dono)."""
        out = self._result(now)
        if voiced:
            if self.state == "idle":
                self.state, self._started = "hold", now
            seconds = audio.size / RATE
            self._last_voice = now
            self._voice.append((now, audio))
            self._voiced_s += seconds
            self._since_check += seconds
            while self._voice and now - self._voice[0][0] > KEEP_SECONDS:
                self._voice.popleft()
        if self.state in {"hold", "blocked"}:
            self._interrupting = self._interrupting or kira_speaking
        quiet = now - self._last_voice

        if self.state == "open":
            out.append(frame)
            if quiet >= CLOSE_SILENCE_SECONDS:
                self._reset()
            elif self._since_check >= RECHECK_SECONDS:
                self._check(now)
            return out

        self._frames.append((now, frame))
        if self.state == "idle":  # sala quieta: passa direto, guardando só o comecinho
            keep = []
            while self._frames and now - self._frames[0][0] > PRE_ROLL_SECONDS:
                old = self._frames.popleft()[1]
                keep.append(silence(old) if kira_speaking else old)  # sussurro da TV não interrompe a fala dela
            return out + keep
        while self._frames and now - self._frames[0][0] > KEEP_SECONDS:
            self._frames.popleft()

        if self.state == "hold":
            if quiet >= END_SILENCE_SECONDS:
                if not self._ending:
                    self._ending = True
                    if self._interrupting and self._voiced_s < 0.4:  # tosse, clique, "aham": não corta a fala dela
                        self._end(now)
                    else:
                        if self._job is not None:
                            self._job_final = True
                        self._check(now, final=True)
                elif self._job is None:
                    self._end(now)
                return out
            self._ending = False
            if self._checks < len(CHECKS_SECONDS) and self._voiced_s >= CHECKS_SECONDS[self._checks]:
                self._check(now)
            return out

        # bloqueado: silêncio no lugar do som, e continua conferindo
        if quiet >= CLOSE_SILENCE_SECONDS:
            self._end(now)
        elif self._since_check >= RECHECK_SECONDS:
            self._interrupting = kira_speaking
            self._check(now)
        return out + [silence(frame)]

    def _end(self, now: float) -> None:
        self._frames.clear()
        self._reset()


__all__ = ["PHONE_MIC", "VoiceGate"]
