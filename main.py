"""
CLI per automazione export da gestionali remoti.

Modalita:
  teach   Cattura template e crea config per un gestionale
  run     Esegue l'export automatico
  merge   Unisce piu file esportati in un unico Excel
  list    Elenca le config disponibili
"""

import argparse
import sys
from pathlib import Path

BASE_DIR = Path(__file__).parent

sys.path.insert(0, str(BASE_DIR))
from automation import (
    teach_config,
    run_export,
    process_export,
    merge_exports,
    CONFIGS_DIR,
    TEMPLATES_DIR,
    OUTPUT_DIR,
)


def cmd_teach(args):
    """Cattura template e crea config per un gestionale."""
    teach_config(args.gestionale.lower(), append=args.append)


def cmd_run(args):
    """Esegue export automatico per un gestionale."""
    if args.silent:
        date_from = args.from_date or None
        date_to = args.to_date or None
    else:
        date_from = args.from_date or input("Data inizio (YYYY-MM-DD) [oggi]: ").strip() or None
        date_to = args.to_date or input("Data fine (YYYY-MM-DD) [oggi]: ").strip() or None

    if date_from and not date_to:
        date_to = date_from

    latest = run_export(args.gestionale.lower(), date_from, date_to, debug=args.debug, silent=args.silent)

    if latest and args.move:
        process_export(latest, args.gestionale.lower())


def cmd_edit(args):
    """Editor completo per un passo della config."""
    import json
    import time
    import pyautogui
    from automation import _get_window_rect

    path = CONFIGS_DIR / f"{args.gestionale.lower()}.json"
    if not path.exists():
        print(f"Config '{args.gestionale}' non trovata.")
        return

    with open(path) as f:
        cfg = json.load(f)

    steps = cfg.get("steps", [])
    if not steps:
        print("Nessun passo nella config.")
        return

    print(f"\nAzioni disponibili: click, right_click, double_click, drag, type, hotkey, press, wait, confirm, focus")
    print(f"\nPassi disponibili ({len(steps)}):")
    for i, s in enumerate(steps, 1):
        t = s.get("target", s.get("text", ""))
        extra = f"  wait={s.get('wait','-')}  repeat={s.get('repeat',1)}" if s.get('wait') or s.get('repeat',1) > 1 else ""
        print(f"  [{i}] {s['action']} -> {t}{extra}")

    n = input("\nNumero passo da modificare: ").strip()
    if not n.isdigit() or int(n) < 1 or int(n) > len(steps):
        print("Numero non valido.")
        return

    idx = int(n) - 1
    step = steps[idx]
    win_title = cfg.get("window_title", "")

    while True:
        print(f"\n  Modifica passo {int(n)}  [azioni: click | right_click | double_click | drag | type | hotkey | press | wait | confirm | focus]")
        print(f"    [1] Azione:  {step['action']}")
        print(f"    [2] Nome:    {step.get('target', step.get('text', '-'))}")
        if step["action"] in ("click", "right_click", "double_click", "drag"):
            off = step.get("offset", step.get("coords", "-"))
            print(f"    [3] Coord:   {off}")
        if step["action"] == "drag":
            off2 = step.get("offset_end", step.get("coords_end", "-"))
            print(f"    [4] Coord F: {off2}")
        if step["action"] in ("type", "hotkey", "press", "confirm"):
            print(f"    [3] Testo:   {step.get('text', '-')}")
        print(f"    [W] Attesa:  {step.get('wait', '-')}s")
        print(f"    [R] Ripeti:  {step.get('repeat', 1)}x")
        print(f"    [O] Opz:     {'sì' if step.get('optional') else 'no'}")
        print(f"    [I] Inserisci nuovo passo prima di questo")
        print(f"    [D] Elimina questo passo")
        print(f"    [0] Salva ed esci")
        print(f"    [X] Esci senza salvare")

        ch = input("  > ").strip().lower()

        if ch == "0":
            break
        elif ch == "x":
            return
        elif ch == "i":
            new_step = _capture_single_step(win_title)
            if new_step:
                steps.insert(idx, new_step)
                n = str(idx + 1)  # il nuovo passo ora è nella posizione corrente
                step = steps[idx]
                print(f"    Passo inserito alla posizione {idx+1}. Ora sei su questo nuovo passo.")
        elif ch == "d":
            if len(steps) <= 1:
                print("    Non puoi eliminare l'ultimo passo.")
            else:
                confirm = input(f"    Eliminare passo {idx+1} '{step.get('action')}'? (s/N): ").strip().lower()
                if confirm == "s":
                    del steps[idx]
                    if idx >= len(steps):
                        idx = len(steps) - 1
                        n = str(idx + 1)
                    step = steps[idx]
                    print(f"    Passo eliminato. Ora sei su passo {idx+1}.")
        elif ch == "1":
            print("    Azioni: click, right_click, double_click, drag, type, hotkey, press, wait, confirm")
            new_act = input("    Nuova azione: ").strip()
            if new_act in ("click", "right_click", "double_click", "drag", "type", "hotkey", "press", "wait", "confirm"):
                step["action"] = new_act
                step.pop("coords", None); step.pop("offset", None)
                step.pop("coords_end", None); step.pop("offset_end", None)
                step.pop("text", None); step.pop("target", None)
                print(f"    Azione cambiata in '{new_act}'. Ridefinisci nome/coord/testo.")
            else:
                print("    Azione non valida.")
        elif ch == "2":
            step["target"] = input("    Nuovo nome: ").strip()
            step.pop("text", None)
        elif ch == "3":
            if step["action"] in ("click", "right_click", "double_click", "drag"):
                _recapture_coords(step, win_title, is_drag=(step["action"] == "drag"))
            elif step["action"] in ("type", "hotkey", "press", "confirm"):
                step["text"] = input("    Nuovo testo: ").strip()
        elif ch == "4" and step["action"] == "drag":
            _recapture_coords(step, win_title, is_drag=True, only_end=True)
        elif ch == "w":
            step["wait"] = float(input("    Secondi: ") or 0.15)
        elif ch == "r":
            step["repeat"] = int(input("    Ripetizioni: ") or 1)
        elif ch == "o":
            step["optional"] = not step.get("optional")
            print(f"    Opzionale: {'sì' if step['optional'] else 'no'}")

    with open(path, "w", encoding="utf-8") as f:
        json.dump(cfg, f, indent=2, ensure_ascii=False)
    print(f"  Passo {n} salvato.")


def _recapture_coords(step, win_title, is_drag=False, only_end=False):
    """Helper per ricatturare coordinate/offset."""
    import time
    import pyautogui
    from automation import _get_window_rect

    while True:
        if is_drag and not only_end:
            print(f"    >> PUNTO INIZIO: posiziona il mouse <<")
            for i in range(4, 0, -1):
                print(f"    {i}...")
                time.sleep(1)
            x1, y1 = pyautogui.position()
        if is_drag:
            print(f"    >> PUNTO FINE: posiziona il mouse <<")
            for i in range(4, 0, -1):
                print(f"    {i}...")
                time.sleep(1)
            x2, y2 = pyautogui.position()
        if not is_drag:
            print(f"    >> Posiziona il mouse su '{step.get('target', '')}' <<")
            for i in range(4, 0, -1):
                print(f"    {i}...")
                time.sleep(1)
            x, y = pyautogui.position()

        rect = _get_window_rect(win_title) if win_title else None
        if is_drag and not only_end:
            if rect:
                step["offset"] = [int(x1 - rect[0]), int(y1 - rect[1])]
                step["offset_end"] = [int(x2 - rect[0]), int(y2 - rect[1])]
            else:
                step["coords"] = [int(x1), int(y1)]
                step["coords_end"] = [int(x2), int(y2)]
        elif is_drag and only_end:
            if rect:
                step["offset_end"] = [int(x2 - rect[0]), int(y2 - rect[1])]
            else:
                step["coords_end"] = [int(x2), int(y2)]
        else:
            if rect:
                step["offset"] = [int(x - rect[0]), int(y - rect[1])]
                step.pop("coords", None)
            else:
                step["coords"] = [int(x), int(y)]
        ok = input("    OK? (s=conferma / r=rifai): ").strip().lower()
        if ok != "r":
            break


def _capture_single_step(window_title):
    """Cattura un singolo passo interattivamente per inserimento."""
    import time
    import pyautogui
    from automation import _get_window_rect

    print("\n  Azioni: click, right_click, double_click, drag, type, hotkey, press, wait, confirm")
    action = input("  Azione: ").strip()
    if not action:
        return None

    if action not in ("click", "right_click", "double_click", "drag", "type", "hotkey", "press", "wait", "confirm"):
        print(f"  Azione '{action}' non valida.")
        return None

    step = {"action": action}

    if action == "drag":
        name = input("  Nome (es. scroll_pagina): ").strip()
        step["target"] = name
        while True:
            print(f"  >> PUNTO INIZIO: posiziona il mouse <<")
            for i in range(4, 0, -1):
                print(f"  {i}...")
                time.sleep(1)
            x1, y1 = pyautogui.position()
            print(f"  >> PUNTO FINE: posiziona il mouse <<")
            for i in range(4, 0, -1):
                print(f"  {i}...")
                time.sleep(1)
            x2, y2 = pyautogui.position()
            rect = _get_window_rect(window_title) if window_title else None
            if rect:
                step["offset"] = [int(x1 - rect[0]), int(y1 - rect[1])]
                step["offset_end"] = [int(x2 - rect[0]), int(y2 - rect[1])]
            else:
                step["coords"] = [int(x1), int(y1)]
                step["coords_end"] = [int(x2), int(y2)]
            ok = input("  OK? (s=conferma / r=rifai): ").strip().lower()
            if ok != "r":
                break

    elif action in ("click", "right_click", "double_click"):
        name = input("  Nome (es. btn_cerca): ").strip()
        step["target"] = name
        while True:
            print(f"  >> Posiziona il mouse su '{name}' <<")
            for i in range(4, 0, -1):
                print(f"  {i}...")
                time.sleep(1)
            x, y = pyautogui.position()
            rect = _get_window_rect(window_title) if window_title else None
            if rect:
                step["offset"] = [int(x - rect[0]), int(y - rect[1])]
            else:
                step["coords"] = [int(x), int(y)]
            ok = input("  OK? (s=conferma / r=rifai): ").strip().lower()
            if ok != "r":
                break

    elif action == "type":
        step["text"] = input("  Testo da digitare: ")

    elif action == "hotkey":
        step["text"] = input("  Combinazione (es. ctrl+s): ").strip()

    elif action == "press":
        step["text"] = input("  Tasto (es. enter, tab): ").strip()

    elif action == "focus":
        step["target"] = input("  Nome finestra (es. Blocco note): ").strip()

    elif action == "wait":
        step["wait"] = float(input("  Secondi [1.0]: ") or 1.0)

    elif action == "confirm":
        step["text"] = input("  Testo (es. {pin}): ").strip()

    rep = input("  Ripeti quante volte? [1]: ").strip()
    if rep and rep != "1":
        step["repeat"] = int(rep)

    opt = input("  Opzionale? (s/N): ").strip().lower()
    if opt == "s":
        step["optional"] = True

    return step


def cmd_merge(args):
    """Unisce file export nella cartella output."""
    files = list(OUTPUT_DIR.glob("*"))
    if args.files:
        files = [Path(f) for f in args.files]
    files = [f for f in files if f.suffix in (".csv", ".xlsx", ".xls")]
    if not files:
        print("Nessun file .csv/.xlsx trovato.")
        return
    print(f"File da unire: {len(files)}")
    for f in files:
        print(f"  {f.name}")
    merge_exports(files, args.name or "unificato")


def cmd_list(args):
    """Elenca le config disponibili."""
    configs = sorted(CONFIGS_DIR.glob("*.json"))
    if not configs:
        print("Nessuna config trovata. Usa 'python main.py teach <nome>' per crearne una.")
        return
    print(f"\nConfig disponibili ({len(configs)}):")
    for c in configs:
        print(f"  {c.stem}")
        import json
        with open(c) as f:
            data = json.load(f)
        print(f"    Passi: {len(data.get('steps', []))} | Finestra: {data.get('window_title', '-')}")
        tpl_dir = TEMPLATES_DIR / c.stem
        if tpl_dir.exists():
            print(f"    Template: {len(list(tpl_dir.glob('*.png')))}")
    print()


def main():
    parser = argparse.ArgumentParser(description="Automazione export gestionali remoti")
    sub = parser.add_subparsers(dest="command")

    p_teach = sub.add_parser("teach", help="Crea nuova config (sovrascrive)")
    p_teach.add_argument("gestionale", help="Nome gestionale (es. xme, fenice, interacta)")
    p_teach.add_argument("--append", action="store_true", help="Aggiungi passi a config esistente")

    p_add = sub.add_parser("add", help="Aggiungi passi a config esistente")
    p_add.add_argument("gestionale", help="Nome gestionale configurato")
    p_add.set_defaults(append=True)

    p_run = sub.add_parser("run", help="Esegue export automatico")
    p_run.add_argument("gestionale", help="Nome gestionale configurato")
    p_run.add_argument("--from-date", help="Data inizio (YYYY-MM-DD)")
    p_run.add_argument("--to-date", help="Data fine (YYYY-MM-DD)")
    p_run.add_argument("--move", action="store_true", help="Sposta il file in output/ dopo export")
    p_run.add_argument("--debug", action="store_true", help="Mostra dove trova ogni elemento prima di cliccare")
    p_run.add_argument("--silent", action="store_true", help="Salta tutti i prompt (per dashboard)")

    p_merge = sub.add_parser("merge", help="Unisce file esportati")
    p_merge.add_argument("--files", nargs="*", help="File da unire (default: tutti in output/)")
    p_merge.add_argument("--name", help="Nome file unificato (default: unificato)")

    p_edit = sub.add_parser("edit", help="Modifica un passo specifico")
    p_edit.add_argument("gestionale", help="Nome gestionale configurato")

    sub.add_parser("list", help="Elenca config disponibili")

    args = parser.parse_args()

    if not args.command:
        parser.print_help()
        return

    commands = {
        "teach": cmd_teach,
        "add": cmd_teach,
        "edit": cmd_edit,
        "run": cmd_run,
        "merge": cmd_merge,
        "list": cmd_list,
    }
    commands[args.command](args)


if __name__ == "__main__":
    main()
