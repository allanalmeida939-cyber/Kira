"""Camada por cima da tela durante a missão: faixa com o que a Kira está fazendo + anel onde ela vai clicar.

Transparente para o mouse (WS_EX_TRANSPARENT), nunca rouba o foco (WS_EX_NOACTIVATE) e fica FORA das capturas
(SetWindowDisplayAffinity WDA_EXCLUDEFROMCAPTURE), então o Gemini não vê a faixa por cima dos botões.
Tudo em tkinter (já vem com o Python): leve e só existe enquanto a missão roda."""

from __future__ import annotations

import ctypes
import queue
import tkinter as tk

user32 = ctypes.WinDLL("user32", use_last_error=True)
GWL_EXSTYLE = -20
WS_EX_LAYERED, WS_EX_TRANSPARENT, WS_EX_TOOLWINDOW, WS_EX_NOACTIVATE, WS_EX_TOPMOST = 0x80000, 0x20, 0x80, 0x08000000, 0x8
WDA_EXCLUDEFROMCAPTURE = 0x11
CHAVE = "#010203"  # cor que vira transparente


def _passa_clique(win: tk.Misc) -> None:
    hwnd = user32.GetParent(win.winfo_id()) or win.winfo_id()
    st = user32.GetWindowLongW(hwnd, GWL_EXSTYLE)
    user32.SetWindowLongW(hwnd, GWL_EXSTYLE, st | WS_EX_LAYERED | WS_EX_TRANSPARENT | WS_EX_TOOLWINDOW | WS_EX_NOACTIVATE | WS_EX_TOPMOST)
    try:
        user32.SetWindowDisplayAffinity(hwnd, WDA_EXCLUDEFROMCAPTURE)
    except Exception:
        pass


class Overlay:
    def __init__(self) -> None:
        self.fila: "queue.SimpleQueue[tuple]" = queue.SimpleQueue()
        antes = user32.GetForegroundWindow()  # o tkinter rouba o foco ao criar janelas: devolve depois
        self.root = tk.Tk()
        self.root.withdraw()
        sw, sh = self.root.winfo_screenwidth(), self.root.winfo_screenheight()
        # faixa no alto
        self.faixa = tk.Toplevel(self.root)
        self.faixa.overrideredirect(True)
        self.faixa.attributes("-topmost", True)
        self.faixa.attributes("-alpha", 0.92)
        w = min(760, sw - 40)
        self.faixa.geometry(f"{w}x46+{(sw - w) // 2}+8")
        self.faixa.configure(bg="#140A26")
        self.titulo = tk.Label(self.faixa, text="KIRA · MISSÃO", fg="#E879F9", bg="#140A26", font=("Segoe UI", 9, "bold"))
        self.titulo.place(x=14, y=4)
        self.dica = tk.Label(self.faixa, text="Esc Esc para parar", fg="#8F86B8", bg="#140A26", font=("Segoe UI", 8))
        self.dica.place(relx=1.0, x=-12, y=5, anchor="ne")
        self.texto = tk.Label(self.faixa, text="começando…", fg="#F5F3FF", bg="#140A26", font=("Segoe UI", 10),
                              anchor="w", width=95)
        self.texto.place(x=14, y=22)
        # anel do clique (janela quadrada com fundo transparente)
        self.anel = tk.Toplevel(self.root)
        self.anel.overrideredirect(True)
        self.anel.attributes("-topmost", True)
        self.anel.attributes("-transparentcolor", CHAVE)
        self.anel.configure(bg=CHAVE)
        self.cv = tk.Canvas(self.anel, width=64, height=64, bg=CHAVE, highlightthickness=0)
        self.cv.pack()
        self.anel.withdraw()
        self.root.update_idletasks()
        _passa_clique(self.faixa)
        _passa_clique(self.anel)
        import os as _os
        if _os.getenv("KIRA_MISSAO_SEM_FAIXA") == "1":  # progresso vai na barra rápida; fica só o anel do clique
            self.faixa.withdraw()
        if antes:
            user32.SetForegroundWindow(antes)
        self._anel_ate = 0
        self.root.after(40, self._bombear)

    # chamadas de outras threads (só põem na fila)
    def status(self, texto: str) -> None:
        self.fila.put(("status", texto))

    def clique(self, x: int, y: int) -> None:
        self.fila.put(("clique", x, y))

    def fim(self, texto: str) -> None:
        self.fila.put(("fim", texto))

    def _bombear(self) -> None:
        try:
            while True:
                item = self.fila.get_nowait()
                if item[0] == "status":
                    self.texto.configure(text=str(item[1])[:110])
                elif item[0] == "clique":
                    self._mostra_anel(item[1], item[2])
                elif item[0] == "fim":
                    self.texto.configure(text=str(item[1])[:110])
                    self.root.after(3500, self.root.destroy)
                    return
        except queue.Empty:
            pass
        self.root.after(40, self._bombear)

    def _mostra_anel(self, x: int, y: int) -> None:
        self.anel.geometry(f"64x64+{int(x) - 32}+{int(y) - 32}")
        frente = user32.GetForegroundWindow()
        self.anel.deiconify()
        if frente:
            user32.SetForegroundWindow(frente)
        _passa_clique(self.anel)
        self._pulso(0)

    def _pulso(self, k: int) -> None:
        self.cv.delete("all")
        if k > 9:
            self.anel.withdraw()
            return
        r = 8 + k * 2.4
        self.cv.create_oval(32 - r, 32 - r, 32 + r, 32 + r, outline="#E879F9", width=3)
        self.cv.create_oval(29, 29, 35, 35, fill="#22D3EE", outline="")
        self.root.after(45, lambda: self._pulso(k + 1))

    def rodar(self) -> None:
        self.root.mainloop()
