#!/usr/bin/env python3
"""Pruebas generales del status line: ejemplos, colores, anchos, git, textos y refuerzos.

    python3 pruebas/test_lineas.py [script]     (sin script prueba el de esta carpeta)"""
import datetime, json, os, pty, re, shutil, subprocess, sys, time
from concurrent.futures import ThreadPoolExecutor

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from comun import Checks, Runner, git, new_repo, payload, plain, target, wide, workdir

X = target()
W = workdir("lineas")
C = Checks("líneas")
REAL_GIT = shutil.which("git")


def wrapper(folder, body):
    """Un git de pega que anota cada llamada (y puede tardar) antes de llamar al de verdad."""
    os.makedirs(folder, exist_ok=True)
    with open(f"{folder}/git", "w") as f:
        f.write(f'#!/bin/sh\necho run >> {W}/gitlog\n{body}\nexec {REAL_GIT} "$@"\n')
    os.chmod(f"{folder}/git", 0o755)
    return folder


run = Runner(X, W, wrapper(f"{W}/bin", ""))
REPO = new_repo(f"{W}/repo")
PLAIN = f"{W}/sin"  # una carpeta sin repositorio
os.makedirs(PLAIN)
calls = lambda: len(open(f"{W}/gitlog").readlines()) if os.path.exists(f"{W}/gitlog") else 0
base = dict(model="Opus 5.6", effort="xhigh", usd=12.3456, ms=4980000)


def fresh(sid, cwd, **kw):
    return payload(sid, cwd, **{**base, **kw})


def until(make, wanted, tries=20):
    """Repite hasta que aparezca el texto: el recuento de git llega en segundo plano."""
    for _ in range(tries):
        lines = make()
        if re.search(wanted, "\n".join(lines)):
            return lines
        time.sleep(0.3)
    return lines


# 1. Los tres ejemplos del encargo, en varios anchos
cases = {
    "uso bajo": (fresh("bajo", REPO, ctx=12, tok=120000, five=(23.5, 7200), week=(41.2, 300000)), ("12 %", "23 %", "41 %")),
    "uso alto": (fresh("alto", REPO, ctx=85, tok=850000, five=(91, 7200), week=(79.9, 300000)), ("85 %", "91 %", "79 %")),
    "sin rate_limits": (fresh("sin", PLAIN, ctx=None, tok=0), ()),
}
for cols in (160, 130, 100, 80, 60):
    for name, (data, expected) in cases.items():
        lines = run(data, cols)
        text = "\n".join(lines)
        C.ok(len(lines) == 3, f"{name} a {cols}: deben ser 3 líneas", lines)
        C.ok(all(e in text for e in expected), f"{name} a {cols}: faltan porcentajes {expected}", lines)
        if name == "sin rate_limits":
            C.ok(text.count("—") >= 3 and not re.search(r"\b0 %", text),
                 f"{name} a {cols}: debe mostrar rayas y no ceros", lines)
        for label in ("Modelo", "Contexto", "5 h"):
            C.ok(label in text or cols < 80, f"{name} a {cols}: falta la etiqueta {label}", lines)

# 2. Colores por uso: verde por debajo de 50, amarillo de 50 a 79, rojo desde 80
names = {"114": "verde", "221": "amarillo", "203": "rojo"}
for pct, color in ((0.5, "verde"), (49.9, "verde"), (50, "amarillo"), (79.9, "amarillo"), (80, "rojo"), (100, "rojo")):
    got = {names[m] for m in re.findall(r"\x1b\[38;5;(114|221|203)m", run.raw(fresh("c", REPO, ctx=pct), 80))}
    C.ok(got == {color}, f"{pct} % debe salir en {color}", got)

# 3. Ninguna línea se pasa del ancho (COLUMNS - 4), con cualquier terminal
jobs = [(cols, name) for cols in range(20, 262, 3) for name in cases]
with ThreadPoolExecutor(8) as pool:
    over = [(cols, name) for (cols, name), lines in zip(jobs, pool.map(lambda j: run(cases[j[1]][0], j[0]), jobs))
            if len(lines) != 3 or max(map(wide, lines)) > cols - 4]
C.ok(not over, "líneas que se pasan del ancho", over[:5])
C.ok(len(run(cases["uso bajo"][0])) == 3, "sin COLUMNS debe funcionar igual")

# 4. Entradas rotas o raras: nunca falla ni inventa ceros
for odd in ("x", "", "null", "[]", '"texto"', "{}", '{"model": 5, "context_window": "x", "rate_limits": [1, 2]}',
            '{"cost": {"total_cost_usd": "NaN", "total_duration_ms": -5}, "workspace": {"current_dir": 7}}',
            '{"context_window": {"used_percentage": 1e999}, "effort": {"level": ["a"]}, "session_id": 3}',
            json.dumps({"context_window": {"used_percentage": 250}, "rate_limits": {"five_hour": {"used_percentage": -3}}})):
    for cols in (156, 80, 30):
        lines = run(odd, cols)
        C.ok(len(lines) == 3 and max(map(wide, lines)) <= cols - 4, f"entrada rara {odd[:40]!r} a {cols}", lines)
lines = run('{"rate_limits":{"five_hour":{"used_percentage":30}}}')
C.ok("30 %" in lines[2] and "—" in lines[2], "límite sin hora de reinicio: porcentaje y raya", lines)
lines = run("x")
C.ok(all("—" in line for line in lines), "JSON inválido: todo con rayas", lines)

# 5. Caché de git por sesión: tras la primera vez no se vuelve a llamar a git
d = fresh("cache", REPO)
time.sleep(0.8)
before = calls()
run(d)
time.sleep(0.8)
first = calls()
run(d), run(d), run(d)
C.ok(0 < first - before <= 4 and calls() == first, "la rama sale de la caché", (before, first, calls()))
C.ok("Rama main" in run(d, 200)[0], "la rama se ve en la primera línea", run(d, 200)[0])
git(REPO, "checkout", "-q", "-B", "feature/x")
C.ok("feature/x" in until(lambda: run(d, 200), "feature/x", 5)[0], "un cambio de rama se ve enseguida", run(d, 200))
C.ok(calls() - first <= 4, "el cambio de rama cuesta una sola consulta", calls() - first)

# 6. Esfuerzo
for level, word in (("low", "bajo"), ("medium", "medio"), ("high", "alto"), ("xhigh", "muy alto"), ("max", "máximo"),
                    ("nuevo", "nuevo"), (None, "—")):
    lines = run(fresh("e", REPO, effort=level), 156)
    C.ok(f"Esfuerzo {word}" in lines[0], f"esfuerzo {level} -> {word}", lines[0])

# 7. Cuándo se reinicia la semana y cuánto falta
DAYS = ("lun", "mar", "mié", "jue", "vie", "sáb", "dom")
for secs, left in ((60, "en 1 min"), (1800, "en 30 min"), (22 * 3600, "en 22 h"), (26 * 3600, "en 1 d 2 h"),
                   (6 * 86400, "en 6 d")):
    d = fresh("r", REPO, week=(41, secs))
    when = datetime.datetime.fromtimestamp(d["rate_limits"]["seven_day"]["resets_at"])
    days = (when.date() - datetime.date.today()).days
    day = {0: "hoy", 1: "mañana"}.get(days, f"{DAYS[when.weekday()]} {when:%d/%m}")
    lines = run(d, 156)
    C.ok(f"reinicia {day} {when:%H:%M} ({left})" in lines[2], f"reinicio en {secs} s", lines[2])
d = fresh("r5", REPO, five=(23, 7200))
when = datetime.datetime.fromtimestamp(d["rate_limits"]["five_hour"]["resets_at"])
C.ok(f"reinicia {when:%H:%M} (en 2 h)" in run(d, 156)[2], "reinicio de las 5 horas con hora local", run(d, 156)[2])
d = fresh("pasado", REPO, five=(23, -30))
C.ok(" —" in run(d, 156)[2].split("│")[0] and "23 %" not in run(d, 156)[2], "un límite ya reiniciado no se muestra", run(d, 156)[2])

# 8. Costo y duración
for value, shown in ((0, "US$ 0,00"), (0.004, "US$ 0,00"), (1.5, "US$ 1,50"), (1234.5, "US$ 1234,50"), (None, "Costo    —")):
    C.ok(shown in run(fresh("usd", REPO, usd=value), 156)[1], f"costo {value} -> {shown}", run(fresh("usd", REPO, usd=value), 156)[1])
for value, shown in ((0, "<1 min"), (59999, "<1 min"), (60000, "1 min"), (2700000, "45 min"), (3600000, "1 h"),
                     (4980000, "1 h 23 min"), (93600000, "1 d 2 h"), (None, "—")):
    line = run(fresh("ms", REPO, ms=value), 156)[1]
    C.ok(line.rstrip().endswith(f"Sesión {shown}"), f"duración {value} -> {shown}", line)
for value, shown in ((999, "999 tokens"), (1000, "1k tokens"), (337000, "337k tokens"), (999499, "999k tokens"),
                     (999500, "1M tokens"), (1250000, "1,2M tokens")):
    C.ok(shown in run(fresh("tok", REPO, tok=value), 156)[1], f"tokens {value} -> {shown}", run(fresh("tok", REPO, tok=value), 156)[1])

# 9. Archivos sin confirmar en git
G = new_repo(f"{W}/cambios")
q = fresh("g1", G)
state = lambda sid, wanted, cols=200: until(lambda: run({**q, "session_id": f"{sid}-{os.getpid()}"}, cols), wanted)[0]
C.ok("Rama main  todo confirmado" in state("g1", "todo confirmado"), "repo vacío", state("g1", "todo confirmado"))
os.makedirs(f"{G}/dir con espacio")
for name in ("a", "b", "dir con espacio/ñ", "dir con espacio/d"):
    open(f"{G}/{name}", "w").write("x")
C.ok("4 sin confirmar" in state("g2", "4 sin"), "4 archivos nuevos", state("g2", "4 sin"))
git(G, "add", "-A")
C.ok("4 sin confirmar" in state("g2", "4 sin"), "tras git add siguen sin confirmar", state("g2", "4 sin"))
git(G, "commit", "-q", "-m", "x")
C.ok("todo confirmado" in state("g2", "todo confirmado"), "tras el commit queda limpio", state("g2", "todo"))
open(f"{G}/a", "w").write("y")
git(G, "mv", "b", "c")
C.ok("2 sin confirmar" in state("g2", "2 sin"), "un modificado y un renombrado", state("g2", "2 sin"))
C.ok("main ±2" in state("g2", "±2", 100), "a 100 columnas el estado va abreviado", state("g2", "±2", 100))
git(G, "checkout", "-q", "--detach")
C.ok(re.search(r"Rama \([0-9a-f]{7,}\)", state("g2", r"Rama \(")), "HEAD suelto muestra el commit", state("g2", r"Rama \("))
C.ok("Rama" not in run(fresh("norepo", "/"), 156)[0], "sin repo no hay rama", run(fresh("norepo", "/"), 156)[0])

# 10. Clawd y el texto: las etiquetas empiezan siempre en la columna 13
for name, (data, _) in cases.items():
    for _ in range(3):
        lines = run(data, 130)
        C.ok({line.find(w) for line, w in zip(lines, ("Modelo", "Contexto", "5 horas"))} == {13},
             f"{name}: etiquetas alineadas con Clawd", lines)
        time.sleep(0.35)
C.ok(run(cases["uso bajo"][0], 89)[0].startswith("Modelo"), "por debajo de 90 columnas no se dibuja a Clawd")

# 11. Un git lento no frena el status line: lo que falta llega después
slow = Runner(X, W, wrapper(f"{W}/lento", 'case " $* " in *" status "*) sleep 1.5;; esac'))
q = {**q, "session_id": f"lento-{os.getpid()}"}
start = time.time()
lines = slow(q, 200)
C.ok(time.time() - start < 1.0 and re.search(r"Rama \(\w+\)  — sin confirmar", lines[0]),
     "recuento lento: responde enseguida con la rama y una raya", (round(time.time() - start, 2), lines[0]))
time.sleep(1.8)
C.ok(re.search(r"\d+ sin confirmar", until(lambda: slow(q, 200), r"\d+ sin")[0]), "recuento lento: aparece después")

stuck = Runner(X, W, wrapper(f"{W}/atascado", "sleep 1.5"))  # cada orden de git tarda 1,5 s
q = {**q, "session_id": f"atascado-{os.getpid()}"}
times = []
for _ in range(4):
    start = time.time()
    lines = stuck(q, 200)
    times.append(round(time.time() - start, 2))
    time.sleep(0.3)
C.ok(max(times) < 1.0 and len(lines) == 3 and "cambios" in lines[0] and "Rama" not in lines[0],
     "git atascado: el status line sigue saliendo a tiempo", (times, lines[0]))
seen = until(lambda: stuck(q, 200), r"Rama \(\w+\)  \d+ sin confirmar", 40)
C.ok(re.search(r"Rama \(\w+\)  \d+ sin confirmar", seen[0]), "git atascado: rama y recuento llegan después", seen[0])

# Una caché dañada se descarta en vez de romper el status line
import glob, hashlib
bad = os.path.join(run.env["XDG_RUNTIME_DIR"], "claude-statusline",
                   hashlib.sha256(f"danada-{os.getpid()}".encode()).hexdigest()[:24] + ".json")
for junk in ('{"cwd": "%s", "ts": 1e18, "ttl": 9, "files": 5, "stamps": [], "branch": "x", "dirty": 1}' % G,
             '{"cwd": "%s", "ts": "ayer", "ttl": "x", "files": [], "stamps": {}, "branch": 3, "dirty": "z"}' % G,
             "esto no es json", ""):
    open(bad, "w").write(junk)
    lines = until(lambda: run({**q, "session_id": f"danada-{os.getpid()}"}, 200), r"Rama \(", 10)
    C.ok(len(lines) == 3 and "modo seguro" not in lines[0] and "Rama (" in lines[0], f"caché dañada: {junk[:30]!r}", lines[0])

# 12. Refuerzos: nunca deja vacío el status line ni escribe errores
broken = f"{W}/roto.sh"
text = open(X, encoding="utf-8").read()
assert text.count("    limit = usable_width()\n") == 1
open(broken, "w", encoding="utf-8").write(text.replace("    limit = usable_width()\n", "    limit = usable_width() // 0\n"))
os.chmod(broken, 0o755)
r = subprocess.run([broken], input=json.dumps(cases["uso bajo"][0]), env={**run.env, "COLUMNS": "200"},
                   capture_output=True, text=True)
out = plain(r.stdout).splitlines()
C.ok(r.returncode == 0 and not r.stderr and len(out) == 1 and "modo seguro" in out[0] and "ZeroDivisionError" in out[0]
     and "Opus 5.6" in out[0], "fallo interno: sale la línea de rescate", (r.returncode, r.stderr, out))
log = os.path.join(run.env["XDG_RUNTIME_DIR"], "claude-statusline", "error.log")
C.ok(os.path.exists(log) and "Traceback" in open(log).read(), "fallo interno: el detalle queda en error.log")
r = subprocess.run([broken], input="{}", env={**run.env, "COLUMNS": "30"}, capture_output=True, text=True)
C.ok(r.returncode == 0 and wide(plain(r.stdout).rstrip("\n")) <= 26, "la línea de rescate también respeta el ancho", r.stdout)

nopy = f"{W}/sinpython"
os.makedirs(nopy)
os.symlink(shutil.which("bash"), f"{nopy}/bash")
r = subprocess.run([shutil.which("bash"), X], input="{}", env={**run.env, "PATH": nopy}, capture_output=True, text=True)
C.ok(r.returncode == 0 and "falta python3" in r.stdout, "sin python3 avisa en vez de fallar", (r.returncode, r.stdout, r.stderr))

r = subprocess.run([X], stdin=subprocess.DEVNULL, env={**run.env, "COLUMNS": "120"}, capture_output=True, text=True)
C.ok(r.returncode == 0 and not r.stderr and len(r.stdout.splitlines()) == 3, "sin entrada muestra las tres líneas con rayas")
master, slave = pty.openpty()
try:
    r = subprocess.run([X], stdin=slave, env={**run.env, "COLUMNS": "120"}, capture_output=True, text=True, timeout=10)
    C.ok(r.returncode == 0 and len(r.stdout.splitlines()) == 3, "ejecutado a mano desde la terminal no se queda esperando")
except subprocess.TimeoutExpired:
    C.ok(False, "ejecutado a mano desde la terminal no se queda esperando")
finally:
    os.close(master), os.close(slave)

quiet = set()
for _ in range(15):
    p = subprocess.Popen([X], stdin=subprocess.PIPE, stdout=subprocess.PIPE, stderr=subprocess.PIPE,
                         env={**run.env, "COLUMNS": "156"})
    p.stdout.close()  # Claude Code cancela y deja de leer
    p.stdin.write(json.dumps(cases["uso alto"][0]).encode())
    p.stdin.close()
    quiet.add((p.stderr.read().decode().strip()[:80], p.wait()))
C.ok(quiet == {("", 0)}, "si el lector se va, termina sin errores", quiet)

C.done()
