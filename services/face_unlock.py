"""Desbloqueio da Kira pelo rosto (UniFace: RetinaFace + ArcFace, ONNX, CPU). 2026-11-24.

Cadastro só com a senha atual. Guarda só os vetores do rosto (não a foto) em runtime/kira_face.json, fora do git.
Os modelos carregam na 1ª vez que alguém usa e saem da memória depois de 2 min parados.
Rosto não deu -> a tela continua pedindo a senha digitada (o rosto nunca é a única saída).
"""

from __future__ import annotations

import json
import threading
import time
from pathlib import Path
from typing import Any

import numpy as np

ROOT = Path(__file__).resolve().parents[1]
STORE = ROOT / "runtime" / "kira_face.json"
MATCH = 0.45  # semelhança mínima do ArcFace (cosseno) para abrir
IDLE_S = 120


class FaceUnlock:
    def __init__(self, store: Path = STORE) -> None:
        self.store = store
        self._lock = threading.Lock()
        self._det = self._rec = None
        self._used = 0.0
        self._timer: threading.Timer | None = None

    @property
    def has_face(self) -> bool:
        return bool(self._vectors())

    def _vectors(self) -> list[np.ndarray]:
        try:
            data = json.loads(self.store.read_text(encoding="utf-8"))
            return [np.asarray(v, dtype=np.float32) for v in data.get("vetores") or []]
        except (OSError, ValueError):
            return []

    def _models(self):
        if self._det is None:
            from uniface import ArcFace, RetinaFace

            self._det = RetinaFace(confidence_threshold=0.6, input_size=(320, 320))
            self._rec = ArcFace()
        self._used = time.monotonic()
        if self._timer is None:
            self._timer = threading.Timer(IDLE_S, self._maybe_unload)
            self._timer.daemon = True
            self._timer.start()
        return self._det, self._rec

    def _maybe_unload(self) -> None:
        with self._lock:
            self._timer = None
            if time.monotonic() - self._used >= IDLE_S - 1:
                self._det = self._rec = None  # devolve a RAM
            else:
                self._models()

    def _embed(self, frame: np.ndarray) -> tuple[np.ndarray | None, str]:
        det, rec = self._models()
        faces = det.detect(frame, max_num=2)
        if not faces:
            return None, "Não achei rosto na câmera."
        if len(faces) > 1:
            return None, "Tem mais de um rosto na câmera."
        vec = rec.get_normalized_embedding(frame, faces[0].landmarks)
        return np.asarray(vec, dtype=np.float32).ravel(), ""

    def warm(self) -> None:
        with self._lock:
            self._models()

    def sample(self, frame: np.ndarray) -> dict[str, Any]:
        """Um passo do cadastro com câmera ao vivo: vetor (ou motivo) + a imagem com o quadro do rosto, em JPEG base64."""
        import base64

        import cv2

        with self._lock:
            det, rec = self._models()
            faces = det.detect(frame, max_num=2)
            vec, msg = None, ""
            if not faces:
                msg = "Procurando seu rosto…"
            elif len(faces) > 1:
                msg = "Tem mais de um rosto na câmera."
            else:
                vec = np.asarray(rec.get_normalized_embedding(frame, faces[0].landmarks), dtype=np.float32).ravel()
        view = frame.copy()
        for f in faces or []:
            x1, y1, x2, y2 = [int(v) for v in f.bbox[:4]]
            cv2.rectangle(view, (x1, y1), (x2, y2), (250, 139, 167) if vec is None else (153, 211, 52), 3)
        h, w = view.shape[:2]
        if w > 480:
            view = cv2.resize(view, (480, int(h * 480 / w)))
        ok, jpg = cv2.imencode(".jpg", view, [int(cv2.IMWRITE_JPEG_QUALITY), 70])
        return {"vec": vec, "msg": msg, "jpg": base64.b64encode(jpg.tobytes()).decode() if ok else ""}

    def save(self, vecs: list[np.ndarray]) -> None:
        self.store.parent.mkdir(parents=True, exist_ok=True)
        self.store.write_text(json.dumps({"vetores": [v.round(5).tolist() for v in vecs], "t": time.time()}), encoding="utf-8")

    def enroll(self, frames: list[np.ndarray]) -> dict[str, Any]:
        with self._lock:
            vecs = [v for v, _ in (self._embed(f) for f in frames) if v is not None]
        if len(vecs) < 3:
            return {"ok": False, "error": "Não vi seu rosto direito. Olhe para a câmera, com luz no rosto, e tente de novo."}
        self.store.parent.mkdir(parents=True, exist_ok=True)
        self.store.write_text(json.dumps({"vetores": [v.round(5).tolist() for v in vecs], "t": time.time()}), encoding="utf-8")
        return {"ok": True, "amostras": len(vecs)}

    def verify(self, frame: np.ndarray) -> dict[str, Any]:
        saved = self._vectors()
        if not saved:
            return {"ok": False, "error": "Nenhum rosto cadastrado."}
        with self._lock:
            vec, err = self._embed(frame)
        if vec is None:
            return {"ok": False, "error": err}
        score = max(float(np.dot(vec, s) / (np.linalg.norm(vec) * np.linalg.norm(s) + 1e-9)) for s in saved)
        return {"ok": score >= MATCH, "score": round(score, 3), "error": "" if score >= MATCH else "Rosto não reconhecido. Use a senha."}

    def forget(self) -> None:
        self.store.unlink(missing_ok=True)
