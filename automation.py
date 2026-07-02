"""
Motore di automazione per export da gestionali su terminali remoti (Parallels/RDP).
Usa riconoscimento immagini (pyautogui + opencv) per trovare e cliccare elementi UI.
"""

import json
import time
import shutil
from datetime import datetime, timedelta
from pathlib import Path

import pyautogui
import pandas as pd

# -------------------------- sicurezza --------------------------
pyautogui.FAILSAFE = True  # sposta il mouse in alto a sinistra per fermare tutto
pyautogui.PAUSE = 0.0      # nessuna pausa tra azioni (massima velocità)

# -------------------------- percorsi --------------------------
BASE_DIR = Path(__file__).parent
TEMPLATES_DIR = BASE_DIR / "templates"
CONFIGS_DIR = BASE_DIR / "configs"
OUTPUT_DIR = BASE_DIR / "output"
DOWNLOADS_DIR = Path.home() / "Downloads"

# -------------------------- helper --------------------------


def _get_window_rect(title_substring):
    """Trova il rettangolo (left, top, width, height) di una finestra."""
    for win in pyautogui.getWindowsWithTitle(title_substring):
        try:
            return win.left, win.top, win.width, win.height
        except Exception:
            continue
    return None


def focus_window(title_substring):
    """Porta in primo piano la finestra che contiene title_substring nel titolo."""
    for win in pyautogui.getWindowsWithTitle(title_substring):
        try:
            win.activate()
            time.sleep(0.5)
            return True
        except Exception:
            continue
    return False


def _template_path(gestionale, name):
    return TEMPLATES_DIR / gestionale / f"{name}.png"


def find_on_screen(gestionale, name, confidence=0.92, timeout=10):
    """Cerca un template sullo schermo. Restituisce le coordinate del centro o None."""
    path = _template_path(gestionale, name)
    if not path.exists():
        raise FileNotFoundError(f"Template non trovato: {path}")

    deadline = time.time() + timeout
    while time.time() < deadline:
        try:
            loc = pyautogui.locateCenterOnScreen(str(path), confidence=confidence, grayscale=True)
            if loc is not None:
                return loc
        except pyautogui.ImageNotFoundException:
            pass
        time.sleep(0.5)
    return None


def click_on(gestionale, name, confidence=0.85, timeout=10, right_click=False, debug=False):
    """Trova e clicca un elemento. Se non trovato entro timeout, solleva eccezione."""
    pos = find_on_screen(gestionale, name, confidence, timeout)
    if pos is None:
        raise TimeoutError(
            f"Elemento '{name}' non trovato su schermo entro {timeout}s"
        )
    if debug:
        # in debug: muovi il mouse lentamente e fermati 1.5s per far vedere dove ha matchato
        pyautogui.moveTo(pos, duration=0.5)
        print(f"    [DEBUG] Trovato a {pos}, attendi...")
        time.sleep(1.5)
    if right_click:
        pyautogui.rightClick(pos)
    else:
        pyautogui.click(pos)
    time.sleep(0.1)
    return pos


def capture_template(gestionale, name, width=300, height=100, countdown=4):
    """Cattura screenshot centrato sul cursore dopo un conto alla rovescia.
    Usa mss per supporto multi-monitor affidabile."""
    from mss import mss
    from PIL import Image

    dir_path = TEMPLATES_DIR / gestionale
    dir_path.mkdir(parents=True, exist_ok=True)

    print("    Posiziona il mouse sul CENTRO del pulsante, poi lascialo fermo.")
    for i in range(countdown, 0, -1):
        print(f"    {i}...")
        time.sleep(1)

    x, y = pyautogui.position()
    left = x - width // 2
    top = y - height // 2

    with mss() as sct:
        region = {"left": left, "top": top, "width": width, "height": height}
        raw = sct.grab(region)
        img = Image.frombytes("RGB", raw.size, raw.bgra, "raw", "BGRX")

    path = dir_path / f"{name}.png"
    img.save(str(path))
    print(f"    OK! ({x}, {y})\n")
    return left, top, width, height


# -------------------------- engine --------------------------


class ExportStep:
    """Un singolo passo di automazione."""

    def __init__(self, gestionale, config_step):
        self.gestionale = gestionale
        self.action = config_step["action"]
        self.target = config_step.get("target")
        self.text = config_step.get("text")
        self.wait = config_step.get("wait", 0.02)
        self.timeout = config_step.get("timeout", 10)
        self.repeat = config_step.get("repeat", 1)
        self.optional = config_step.get("optional", False)
        self.coords = config_step.get("coords")
        self.offset = config_step.get("offset")
        self.coords_end = config_step.get("coords_end")    # per drag: punto arrivo assoluto
        self.offset_end = config_step.get("offset_end")    # per drag: punto arrivo relativo
        self.window_title = config_step.get("window_title")

    def _resolve_coords(self):
        """Converte offset o coords in coordinate assolute."""
        if self.offset and self.window_title:
            rect = _get_window_rect(self.window_title)
            if rect:
                return rect[0] + self.offset[0], rect[1] + self.offset[1]
        if self.coords:
            return self.coords[0], self.coords[1]
        return None, None

    def _resolve_coords_end(self):
        """Coordinate di arrivo per azioni drag."""
        if self.offset_end and self.window_title:
            rect = _get_window_rect(self.window_title)
            if rect:
                return rect[0] + self.offset_end[0], rect[1] + self.offset_end[1]
        if self.coords_end:
            return self.coords_end[0], self.coords_end[1]
        return None, None

    def run(self, debug=False):
        for _ in range(self.repeat):
            try:
                if self.action in ("click", "right_click", "double_click", "drag"):
                    x, y = self._resolve_coords()
                    if x is None:
                        raise TimeoutError(f"Coordinate non risolvibili per '{self.target}'")
                    if self.action == "drag":
                        x2, y2 = self._resolve_coords_end()
                        if x2 is None:
                            raise TimeoutError(f"Coordinate arrivo non risolvibili per '{self.target}'")
                        if debug:
                            pyautogui.moveTo(x, y, duration=0.15)
                            print(f"    [DEBUG] Drag da ({x},{y}) a ({x2},{y2})")
                            time.sleep(0.3)
                        pyautogui.moveTo(x, y)
                        pyautogui.mouseDown()
                        pyautogui.moveTo(x2, y2, duration=0.15)
                        pyautogui.mouseUp()
                    else:
                        if debug:
                            pyautogui.moveTo(x, y, duration=0.2)
                            print(f"    [DEBUG] Clicco ({x}, {y}), attendi...")
                            time.sleep(0.3)
                        if self.action == "right_click":
                            pyautogui.rightClick(x, y)
                        elif self.action == "double_click":
                            pyautogui.doubleClick(x, y)
                        else:
                            pyautogui.click(x, y)
                elif self.action == "confirm":
                    msg = self.text or "Procedere con il prossimo passo?"
                    res = pyautogui.confirm(text=msg, title="Conferma", buttons=["OK - Procedi", "Arresta"])
                    if res == "Arresta":
                        raise RuntimeError("Macro arrestata dall'utente")
                elif self.action == "type":
                    pyautogui.write(self.text, interval=0.05)
                elif self.action == "focus":
                    title = self.target or self.text or ""
                    if title:
                        focus_window(title)
                        time.sleep(0.3)
                elif self.action == "hotkey":
                    keys = self.text.split("+")
                    pyautogui.hotkey(*keys)
                elif self.action == "wait":
                    time.sleep(self.wait)
                elif self.action == "wait_for":
                    find_on_screen(self.gestionale, self.target, timeout=self.timeout)
                elif self.action == "press":
                    pyautogui.press(self.text)
                else:
                    raise ValueError(f"Azione sconosciuta: {self.action}")
            except TimeoutError:
                if not self.optional:
                    raise
                print(f"  [skip] elemento opzionale '{self.target}' non trovato")
            time.sleep(self.wait)


class ExportConfig:
    """Configurazione esportazione per un gestionale."""

    def __init__(self, gestionale):
        path = CONFIGS_DIR / f"{gestionale}.json"
        if not path.exists():
            raise FileNotFoundError(
                f"Config non trovata: {path}\n"
                f"  Esegui 'python main.py teach {gestionale}' per crearla."
            )
        with open(path) as f:
            data = json.load(f)

        self.gestionale = gestionale
        self.window_title = data.get("window_title", "")
        self.steps = [ExportStep(gestionale, s) for s in data.get("steps", [])]
        # propaga window_title agli step per risoluzione offset
        for s in self.steps:
            if not s.window_title:
                s.window_title = self.window_title

    def to_dict(self):
        return {
            "window_title": self.window_title,
            "steps": [
                {
                    "action": s.action,
                    "target": s.target,
                    "text": s.text,
                    "wait": s.wait,
                    "timeout": s.timeout,
                    "repeat": s.repeat,
                    "optional": s.optional,
                }
                for s in self.steps
            ],
        }


def _resolve_placeholders(steps):
    """Cerca {placeholder} nei campi text dei passi e li sostituisce chiedendo all'utente."""
    import re
    placeholders = set()
    for s in steps:
        for match in re.finditer(r"\{(\w+)\}", s.get("text", "")):
            placeholders.add(match.group(1))
    if not placeholders:
        return steps
    print("Valori richiesti:")
    values = {}
    for p in sorted(placeholders):
        values[p] = input(f"  {p}: ").strip()
    for s in steps:
        if "text" in s:
            for k, v in values.items():
                s["text"] = s["text"].replace(f"{{{k}}}", v)
    return steps


def run_export(gestionale, date_from=None, date_to=None, debug=False, silent=False):
    """Esegue l'automazione completa per un gestionale."""
    path = CONFIGS_DIR / f"{gestionale}.json"
    with open(path) as f:
        raw = json.load(f)
    if not silent:
        raw["steps"] = _resolve_placeholders(raw.get("steps", []))

    cfg = ExportConfig(gestionale)
    for i, s in enumerate(raw["steps"]):
        if "text" in s:
            cfg.steps[i].text = s["text"]

    print(f"\n{'='*60}")
    print(f"  EXPORT: {gestionale}")
    if date_from:
        print(f"  Periodo: {date_from} -> {date_to or 'oggi'}")
    if debug:
        print(f"  DEBUG: ON")
    print(f"{'='*60}\n")

    # 1) focus finestra sessione remota
    if cfg.window_title:
        print(f"[1] Focus finestra: '{cfg.window_title}'")
        if not focus_window(cfg.window_title):
            if silent:
                print(f"  Finestra '{cfg.window_title}' non trovata, proseguo...")
            else:
                print(f"  ATTENZIONE: finestra '{cfg.window_title}' non trovata.")
                print("  Assicurati che la sessione remota sia aperta e visibile.")
                input("  Premi ENTER per continuare comunque...")

    # 2) esegui i passi
    for i, step in enumerate(cfg.steps, 1):
        desc = f"{step.action}"
        if step.target:
            desc += f" -> {step.target}"
        if step.text:
            desc += f" '{step.text}'"
        print(f"[{i}] {desc}")
        step.run(debug=debug)

    # 3) cerca il file piu recente nei Downloads
    print(f"\n[OK] Automazione completata per {gestionale}")
    return find_latest_download()


def find_latest_download(extensions=(".csv", ".xlsx", ".xls")):
    """Trova il file piu recente nella cartella Download."""
    files = []
    for ext in extensions:
        files.extend(DOWNLOADS_DIR.glob(f"*{ext}"))
    if not files:
        print("  Nessun file .csv/.xlsx trovato nei Download.")
        return None
    latest = max(files, key=lambda p: p.stat().st_mtime)
    age = datetime.now() - datetime.fromtimestamp(latest.stat().st_mtime)
    if age > timedelta(minutes=5):
        print(f"  Il file piu recente ({latest.name}) risale a {age.seconds}s fa. Potrebbe non essere quello giusto.")
    return latest


# -------------------------- teach mode --------------------------


def teach_config(gestionale, append=False):
    """Guida interattiva per creare la config di un gestionale."""
    existing_steps = []
    window_title = ""

    if append:
        path = CONFIGS_DIR / f"{gestionale}.json"
        if path.exists():
            with open(path) as f:
                data = json.load(f)
            existing_steps = data.get("steps", [])
            window_title = data.get("window_title", "")
            print(f"\n  Caricati {len(existing_steps)} passi esistenti da {path}")
        else:
            print(f"\n  Nessuna config esistente per '{gestionale}', creo nuova.")

    print(f"\n{'='*60}")
    print(f"  TEACH MODE - {gestionale.upper()}")
    if append:
        print(f"  (aggiunta passi - {len(existing_steps)} esistente/i)")
    print(f"{'='*60}")
    print()
    print("Per click/right_click: registro le coordinate esatte del mouse.")
    print()
    print("Azioni disponibili:")
    print("  click       -> clicca col tasto sinistro su un elemento")
    print("  right_click -> clicca col tasto destro")
    print("  double_click-> doppio click")
    print("  drag        -> clicca e trascina (scroll)")
    print("  type        -> digita del testo")
    print("  hotkey      -> combinazione tasti (es. ctrl+v)")
    print("  press       -> premi un tasto (es. enter, tab, down)")
    print("  wait        -> pausa in secondi")
    print("  wait_for    -> aspetta che un elemento appaia sullo schermo")
    print("  focus       -> porta in primo piano una finestra")
    print("  confirm     -> chiede conferma prima di proseguire")
    print()

    # --- finestra remota ---
    if not append:
        print("Come si chiama la finestra del client remoto?")
        print("(es. 'Parallels Client', 'XME', 'Connessione Desktop remoto')")
        window_title = input("Nome finestra [lascia vuoto per saltare]: ").strip()

    # --- passi ---
    print(f"\nOra definiamo i passi. Al termine lascia vuoto e premi ENTER.\n")

    steps = list(existing_steps)
    step_num = len(steps) + 1
    while True:
        action = input(f"  Passo {step_num} - azione: ").strip()
        if not action:
            break

        if action == "r":
            if not steps:
                print("    Nessun passo da rifare.")
                continue
            removed = steps.pop()
            step_num -= 1
            print(f"    Rimosso passo {step_num}: {removed.get('action')} -> {removed.get('target', removed.get('text', ''))}")
            continue

        if action not in ("click", "right_click", "double_click", "drag", "type", "hotkey", "press", "wait", "wait_for", "focus", "confirm"):
            print(f"    Azione '{action}' non valida. Azioni: click, right_click, double_click, drag, type, hotkey, press, wait, wait_for, focus, confirm, r (rifai)")
            continue

        step = {"action": action}

        if action == "drag":
            name = input("    Nome elemento (es. scroll_pagina): ").strip()
            step["target"] = name
            while True:
                print(f"    >> PUNTO INIZIO: posiziona il mouse e NON muoverlo <<")
                for i in range(4, 0, -1):
                    print(f"    {i}...")
                    time.sleep(1)
                x1, y1 = pyautogui.position()
                print(f"    >> PUNTO FINE: posiziona il mouse e NON muoverlo <<")
                for i in range(4, 0, -1):
                    print(f"    {i}...")
                    time.sleep(1)
                x2, y2 = pyautogui.position()
                rect = _get_window_rect(window_title) if window_title else None
                if rect:
                    step["offset"] = [int(x1 - rect[0]), int(y1 - rect[1])]
                    step["offset_end"] = [int(x2 - rect[0]), int(y2 - rect[1])]
                    print(f"    Offset: inizio=({step['offset'][0]},{step['offset'][1]}) fine=({step['offset_end'][0]},{step['offset_end'][1]})")
                else:
                    step["coords"] = [int(x1), int(y1)]
                    step["coords_end"] = [int(x2), int(y2)]
                    print(f"    Coordinate: inizio=({x1},{y1}) fine=({x2},{y2})")
                ok = input("    OK? (s=conferma / r=rifai): ").strip().lower()
                if ok != "r":
                    break

        elif action in ("click", "right_click", "double_click"):
            name = input("    Nome elemento (es. btn_cerca): ").strip()
            step["target"] = name
            while True:
                print(f"    >> Torna nel gestionale, posiziona il mouse su '{name}' e NON muoverlo <<")
                for i in range(4, 0, -1):
                    print(f"    {i}...")
                    time.sleep(1)
                x, y = pyautogui.position()
                # calcola offset dalla finestra per portabilità tra monitor
                rect = _get_window_rect(window_title) if window_title else None
                if rect:
                    ox, oy = x - rect[0], y - rect[1]
                    step["offset"] = [int(ox), int(oy)]
                    print(f"    Offset: ({ox}, {oy})  [finestra a ({rect[0]}, {rect[1]})]")
                else:
                    step["coords"] = [int(x), int(y)]
                    print(f"    Coordinate assolute: ({x}, {y})  [finestra non trovata]")
                ok = input("    OK? (s=conferma / r=rifai): ").strip().lower()
                if ok != "r":
                    break

        elif action == "wait_for":
            name = input("    Nome elemento (es. btn_cerca): ").strip()
            step["target"] = name
            while True:
                print(f"    >> Torna nel gestionale, posiziona il mouse su '{name}' <<")
                capture_template(gestionale, name)
                ok = input("    OK? (s=conferma / r=rifai): ").strip().lower()
                if ok != "r":
                    break

        elif action == "type":
            step["text"] = input("    Testo da digitare: ")

        elif action == "hotkey":
            step["text"] = input("    Combinazione (es. ctrl+s): ").strip()

        elif action == "press":
            step["text"] = input("    Tasto (es. enter, tab, down): ").strip()

        elif action == "focus":
            step["target"] = input("    Nome finestra (es. Blocco note): ").strip()

        elif action == "confirm":
            step["text"] = input("    Messaggio [Procedere?]: ").strip() or "Procedere?"

        elif action == "wait":
            step["wait"] = float(input("    Secondi [1.0]: ") or 1.0)

        rep = input("    Ripeti quante volte? [1]: ").strip()
        if rep and rep != "1":
            step["repeat"] = int(rep)

        opt = input("    Opzionale? (s/N): ").strip().lower()
        if opt == "s":
            step["optional"] = True

        steps.append(step)
        step_num += 1
        print()

    # --- salva ---
    config = {"window_title": window_title, "steps": steps}

    path = CONFIGS_DIR / f"{gestionale}.json"
    with open(path, "w", encoding="utf-8") as f:
        json.dump(config, f, indent=2, ensure_ascii=False)

    print(f"  Config salvata: {path}")
    print(f"  Template: {len(steps)} passi in {TEMPLATES_DIR / gestionale}/")
    print(f"\n  Per eseguire: python main.py run {gestionale} --from-date YYYY-MM-DD")
    return config


# -------------------------- post-processing --------------------------


def merge_exports(files, output_name="unificato"):
    """Unisce piu file CSV/Excel in un unico Excel."""
    dfs = []
    for f in files:
        f = Path(f)
        if f.suffix == ".csv":
            dfs.append(pd.read_csv(f, encoding="utf-8-sig"))
        else:
            dfs.append(pd.read_excel(f))
    merged = pd.concat(dfs, ignore_index=True)
    out = OUTPUT_DIR / f"{output_name}_{datetime.now():%Y%m%d_%H%M%S}.xlsx"
    merged.to_excel(out, index=False)
    print(f"  Unificato salvato: {out}  ({len(merged)} righe, {len(merged.columns)} colonne)")
    return out


def process_export(filepath, gestionale):
    """Sposta il file esportato nella cartella output rinominandolo."""
    src = Path(filepath)
    ts = datetime.now().strftime("%Y%m%d_%H%M%S")
    dst = OUTPUT_DIR / f"{gestionale}_{ts}{src.suffix}"
    shutil.move(str(src), str(dst))
    print(f"  File archiviato: {dst}")
    return dst
