#!/usr/bin/env python3
"""Prueba rápida del status line con tres JSON de ejemplo: uso bajo, uso alto y sin límites.

    python3 pruebas/humo.py [script]             comprueba; sale con 0 si todo va bien
    python3 pruebas/humo.py [script] --mostrar   además enseña la salida de los tres ejemplos

Sin script prueba el instalado. No depende de nada más de esta carpeta: la usan instalar.sh,
respaldar.sh y el vigilante para no dar por buena una versión que no funciona."""
import json, os, re, shutil, subprocess, sys, tempfile, time, unicodedata

ARGS = [a for a in sys.argv[1:] if not a.startswith("--")]
SHOW = "--mostrar" in sys.argv
CONFIG = os.environ.get("CLAUDE_CONFIG_DIR") or os.path.expanduser("~/.claude")
SCRIPT = os.path.abspath(os.path.expanduser(ARGS[0])) if ARGS else os.path.join(CONFIG, "statusline.sh")
NOW = int(time.time())
HERE = os.path.dirname(os.path.abspath(__file__))


def example(name, ctx, limits):
    d = {"session_id": f"humo-{name}-{os.getpid()}", "model": {"display_name": "Fable 5.2"},
         "effort": {"level": "high"}, "workspace": {"current_dir": HERE},
         "context_window": {"used_percentage": ctx, "total_input_tokens": int((ctx or 0) * 4000)},
         "cost": {"total_cost_usd": 3.5, "total_duration_ms": 4980000}}
    if limits:
        d["rate_limits"] = {key: {"used_percentage": pct, "resets_at": NOW + secs}
                            for key, (pct, secs) in zip(("five_hour", "seven_day"), limits)}
    return d


EXAMPLES = {
    "uso bajo": (example("bajo", 12, ((23.5, 7200), (41.2, 300000))), ("12 %", "23 %", "41 %")),
    "uso alto (más de 80 %)": (example("alto", 85, ((91, 7200), (79.9, 300000))), ("85 %", "91 %", "79 %")),
    "sin rate_limits": (example("sin", None, None), ("—",)),
}


def wide(s):
    return sum(0 if unicodedata.combining(c) else 2 if unicodedata.east_asian_width(c) in "WF" else 1 for c in s)


def main():
    if not os.path.isfile(SCRIPT):
        print(f"no existe {SCRIPT}")
        return 1
    # La caché del script va a una carpeta temporal fija: no ensucia la real ni se acumula
    cache = os.path.join(os.environ.get("XDG_RUNTIME_DIR") or tempfile.gettempdir(), "claude-statusline-humo")
    os.makedirs(cache, exist_ok=True)
    env = {**os.environ, "XDG_RUNTIME_DIR": cache}
    widths = [shutil.get_terminal_size((156, 24)).columns] if SHOW else [156, 60]
    problems = []
    for name, (data, expected) in EXAMPLES.items():
        for cols in widths:
            try:
                r = subprocess.run(["bash", SCRIPT], input=json.dumps(data), env={**env, "COLUMNS": str(cols)},
                                   capture_output=True, text=True, timeout=20)
            except subprocess.TimeoutExpired:
                problems.append(f"{name} a {cols} columnas: no terminó en 20 segundos")
                continue
            lines = re.sub(r"\x1b\[[0-9;]*m", "", r.stdout).splitlines()
            if SHOW:
                print(f"== {name}")
                sys.stdout.write(r.stdout)
            tag = f"{name} a {cols} columnas"
            if r.returncode != 0 or r.stderr:
                problems.append(f"{tag}: terminó con código {r.returncode} {r.stderr.strip()[-200:]}")
            if len(lines) != 3:
                problems.append(f"{tag}: salieron {len(lines)} líneas en vez de 3")
            if "modo seguro" in r.stdout:
                problems.append(f"{tag}: el script entró en modo seguro (fallo interno)")
            if any(wide(line) > cols - 4 for line in lines):
                problems.append(f"{tag}: una línea se pasa del ancho")
            missing = [e for e in expected if e not in "\n".join(lines)]
            if missing:
                problems.append(f"{tag}: falta {missing}")
    for p in problems:
        print("FALLO:", p)
    if not problems and not SHOW:
        print("prueba rápida: los tres ejemplos salen bien")
    return 1 if problems else 0


sys.exit(main())
