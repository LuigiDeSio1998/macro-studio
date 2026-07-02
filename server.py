"""
Macro Studio — Dashboard web su localhost:5001.
"""

import json
import shutil
import subprocess
import sys
import threading
import time
from datetime import datetime
from pathlib import Path

from flask import Flask, jsonify, render_template, request

BASE_DIR = Path(__file__).parent
CONFIGS_DIR = BASE_DIR / "configs"

app = Flask(__name__)
_running = {}   # gestionale -> {status, output, proc}
_log = []       # [{ts, gestionale, status, output}]


# -------------------------- pagine --------------------------

@app.route("/")
def index():
    return render_template("dashboard.html")


# -------------------------- config CRUD --------------------------

@app.route("/api/configs")
def api_configs():
    configs = []
    for cfg in sorted(CONFIGS_DIR.glob("*.json")):
        with open(cfg) as f:
            data = json.load(f)
        configs.append({
            "id": cfg.stem,
            "name": cfg.stem.replace("_", " ").upper(),
            "steps": len(data.get("steps", [])),
            "window": data.get("window_title", ""),
            "status": _running.get(cfg.stem, {}).get("status", "idle"),
        })
    return jsonify(configs)


@app.route("/api/configs/<gestionale>", methods=["DELETE"])
def api_delete(gestionale):
    path = CONFIGS_DIR / f"{gestionale}.json"
    if not path.exists():
        return jsonify({"error": "Non trovata"}), 404
    path.unlink()
    return jsonify({"status": "deleted"})


@app.route("/api/configs/<gestionale>/duplicate", methods=["POST"])
def api_duplicate(gestionale):
    src = CONFIGS_DIR / f"{gestionale}.json"
    if not src.exists():
        return jsonify({"error": "Non trovata"}), 404
    data = request.json or {}
    new_name = data.get("name", gestionale + "_copia")
    dst = CONFIGS_DIR / f"{new_name}.json"
    if dst.exists():
        return jsonify({"error": f"'{new_name}' esiste gia"}), 409
    shutil.copy2(src, dst)
    return jsonify({"status": "duplicated", "id": new_name})


@app.route("/api/configs/<gestionale>/rename", methods=["PUT"])
def api_rename(gestionale):
    src = CONFIGS_DIR / f"{gestionale}.json"
    if not src.exists():
        return jsonify({"error": "Non trovata"}), 404
    data = request.json or {}
    new_name = data.get("name", "").strip()
    if not new_name:
        return jsonify({"error": "Nome vuoto"}), 400
    dst = CONFIGS_DIR / f"{new_name}.json"
    if dst.exists():
        return jsonify({"error": f"'{new_name}' esiste gia"}), 409
    src.rename(dst)
    return jsonify({"status": "renamed", "id": new_name})


# -------------------------- esecuzione --------------------------

@app.route("/api/run/<gestionale>", methods=["POST"])
def api_run(gestionale):
    cfg_path = CONFIGS_DIR / f"{gestionale}.json"
    if not cfg_path.exists():
        return jsonify({"error": "Config non trovata"}), 404

    debug = request.json.get("debug", False) if request.is_json else False

    entry = {"ts": datetime.now().strftime("%H:%M:%S"), "gestionale": gestionale, "status": "running", "output": ""}
    _log.insert(0, entry)
    if len(_log) > 50:
        _log.pop()

    def task():
        proc = None
        try:
            cmd = [sys.executable, str(BASE_DIR / "main.py"), "run", gestionale, "--silent"]
            if debug:
                cmd.append("--debug")
            proc = subprocess.Popen(cmd, cwd=str(BASE_DIR), stdout=subprocess.PIPE, stderr=subprocess.PIPE, text=True)
            _running[gestionale] = {"status": "running", "output": "", "proc": proc}
            stdout, stderr = proc.communicate(timeout=120)
            status = "done" if proc.returncode == 0 else "error"
            output = stdout[-2000:]
            _running[gestionale] = {"status": status, "output": output, "proc": None}
            entry["status"] = status
            entry["output"] = output[-500:]
        except subprocess.TimeoutExpired:
            if proc:
                proc.kill()
            _running[gestionale] = {"status": "error", "output": "Timeout (120s)", "proc": None}
            entry["status"] = "error"
            entry["output"] = "Timeout (120s)"
        except Exception as e:
            _running[gestionale] = {"status": "error", "output": str(e), "proc": None}
            entry["status"] = "error"
            entry["output"] = str(e)

    threading.Thread(target=task, daemon=True).start()
    return jsonify({"status": "started"})


@app.route("/api/stop/<gestionale>", methods=["POST"])
def api_stop(gestionale):
    info = _running.get(gestionale, {})
    proc = info.get("proc")
    if proc and info.get("status") == "running":
        proc.kill()
        info["status"] = "stopped"
        info["output"] = "Arrestato dall'utente"
        info["proc"] = None
        # update log
        for entry in _log:
            if entry["gestionale"] == gestionale and entry["status"] == "running":
                entry["status"] = "stopped"
                entry["output"] = "Arrestato dall'utente"
                break
        return jsonify({"status": "stopped"})
    return jsonify({"status": "nothing_to_stop"})


@app.route("/api/terminal/<gestionale>", methods=["POST"])
def api_terminal(gestionale):
    action = request.json.get("action", "edit") if request.is_json else "edit"
    cfg_path = CONFIGS_DIR / f"{gestionale}.json"
    exists = cfg_path.exists()

    if action == "debug":
        cmd = f"cd '{BASE_DIR}'; python main.py run '{gestionale}' --debug"
    elif action == "add":
        cmd = f"cd '{BASE_DIR}'; python main.py {'add' if exists else 'teach'} '{gestionale}'"
    else:
        cmd = f"cd '{BASE_DIR}'; python main.py edit '{gestionale}'"

    subprocess.Popen(
        ["powershell", "-NoExit", "-Command", cmd],
        creationflags=subprocess.CREATE_NEW_CONSOLE,
    )
    return jsonify({"status": "opened"})


# -------------------------- stato & log --------------------------

@app.route("/api/status/<gestionale>")
def api_status(gestionale):
    return jsonify(_running.get(gestionale, {"status": "idle", "output": ""}))


@app.route("/api/logs")
def api_logs():
    return jsonify(_log[:20])


if __name__ == "__main__":
    import webbrowser, threading
    print("\n  Macro Studio: http://localhost:5001\n")
    threading.Timer(0.8, lambda: webbrowser.open("http://localhost:5001")).start()
    app.run(host="127.0.0.1", port=5001, debug=False)
