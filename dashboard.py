"""
Dashboard — click sul pulsante = esecuzione immediata senza terminale.
"""

import json
import subprocess
import sys
import threading
import tkinter as tk
from pathlib import Path

BASE_DIR = Path(__file__).parent
CONFIGS_DIR = BASE_DIR / "configs"


def run_script(gestionale, status_callback):
    """Esegue lo script in subprocess, chiama callback quando finisce."""
    result = subprocess.run(
        [sys.executable, str(BASE_DIR / "main.py"), "run", gestionale, "--silent"],
        cwd=str(BASE_DIR),
        capture_output=True,
        text=True,
    )
    status_callback(gestionale, result.returncode == 0, result.stdout)


class Dashboard:
    def __init__(self):
        self.root = tk.Tk()
        self.root.title("Terminal Export")
        self.root.geometry("380x400")
        self.root.resizable(False, False)

        tk.Label(
            self.root, text="Gestionali disponibili",
            font=("Segoe UI", 14, "bold"), pady=15
        ).pack()

        self.btn_frame = tk.Frame(self.root)
        self.btn_frame.pack(pady=10)

        self.status = tk.Label(
            self.root, text="Pronto", fg="gray", font=("Segoe UI", 9)
        )
        self.status.pack(side="bottom", pady=10)

        self.build_buttons()
        self.root.mainloop()

    def build_buttons(self):
        for widget in self.btn_frame.winfo_children():
            widget.destroy()

        configs = sorted(CONFIGS_DIR.glob("*.json"))
        for cfg in configs:
            with open(cfg) as f:
                data = json.load(f)
            steps = len(data.get("steps", []))
            name = cfg.stem.replace("_", " ").upper()

            row = tk.Frame(self.btn_frame)
            row.pack(fill="x", padx=30, pady=5)

            btn = tk.Button(
                row, text=f"▶  {name}",
                font=("Segoe UI", 11), width=22,
                command=lambda c=cfg.stem: self.execute(c),
            )
            btn.pack(side="left", padx=5)

            tk.Label(row, text=f"({steps} passi)", fg="gray", font=("Segoe UI", 9)).pack(side="left")

        tk.Button(
            self.btn_frame, text="Aggiorna",
            font=("Segoe UI", 9), command=self.build_buttons
        ).pack(pady=15)

    def execute(self, gestionale):
        self.status.config(text=f"In esecuzione: {gestionale}...", fg="orange")
        self.root.iconify()  # minimizza la dashboard
        self.root.update()

        def task():
            run_script(gestionale, self.on_done)

        threading.Thread(target=task, daemon=True).start()

    def on_done(self, gestionale, success, output):
        self.root.after(0, self._restore, gestionale, success)

    def _restore(self, gestionale, success):
        self.root.deiconify()  # ripristina
        self.root.lift()
        if success:
            self.status.config(text=f"Completato: {gestionale}", fg="green")
        else:
            self.status.config(text=f"Errore: {gestionale}", fg="red")


if __name__ == "__main__":
    Dashboard()
