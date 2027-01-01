#!/usr/bin/env python3
"""Pruebas del guardado de los límites de uso (archivo para el widget de escritorio).

    python3 pruebas/test_limites.py [script]     (sin script prueba el de esta carpeta)

Cada caso usa su propio XDG_STATE_HOME y transcripts temporales: no toca el archivo real.
Con STATUSLINE_ANTERIOR=<ruta> compara además la salida con la de esa versión anterior."""
import json, os, random, signal, subprocess, sys, threading, time

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from comun import Checks, Runner, new_repo, payload, target, workdir

W = workdir("limites")
C = Checks("limites")
SCRIPT = target()
NOW = time.time()
FAR = int(NOW) + 10000  # un resets_at futuro y dentro del horizonte de 5 h
CASES = 0


class Case:
    """Un estado aislado: su XDG_STATE_HOME, sus transcripts y el script."""

    def __init__(self, script=SCRIPT):
        global CASES
        CASES += 1
        self.root = os.path.join(W, f"caso{CASES}")
        self.state = os.path.join(self.root, "estado")
        self.folder = os.path.join(self.state, "claude-limites")
        self.file = os.path.join(self.folder, "limites.json")
        os.makedirs(self.root)
        self.run = Runner(script, self.root)
        self.run.env["XDG_STATE_HOME"] = self.state
        self.count = 0

    def transcript(self, age=10.0):
        """Un transcript cuya última modificación fue hace age segundos; devuelve (ruta, mtime)."""
        self.count += 1
        path = os.path.join(self.root, f"transcript{self.count}.jsonl")
        open(path, "w").write("{}\n")
        when = time.time() - age
        os.utime(path, (when, when))
        return path, when

    def blob(self, five=None, week=None, path=None):
        """five y week: (porcentaje, resets_at). path: transcript_path (None: no se envía)."""
        d = payload("lim", self.root)
        d["rate_limits"] = {k: {"used_percentage": v[0], "resets_at": v[1]}
                            for k, v in (("five_hour", five), ("seven_day", week)) if v}
        if path is not None:
            d["transcript_path"] = path
        return d

    def send(self, five=None, week=None, age=10.0):
        """Ejecuta el script con un transcript de esa antigüedad; devuelve el mtime del transcript."""
        path, when = self.transcript(age)
        self.run.raw(self.blob(five, week, path), 156)
        return when

    def saved(self):
        try:
            with open(self.file, "rb") as f:
                return json.load(f)
        except (OSError, ValueError):
            return None

    def window(self, key="five_hour"):
        return (self.saved() or {}).get(key, {})

    def listing(self):
        return sorted(os.listdir(self.folder)) if os.path.isdir(self.folder) else []


def near(a, b, eps=0.01):
    return isinstance(a, (int, float)) and abs(a - b) <= eps


# 1. Escritura: permisos, esquema y ausencia de datos personales
c = Case()
when = c.send((23.5, FAR), (41.2, FAR + 5000), age=30)
doc = c.saved()
C.ok(doc is not None, "escribe el archivo de límites", c.listing())
if doc:
    mode = lambda p: os.stat(p).st_mode & 0o777
    C.ok(mode(c.file) == 0o600, f"el archivo tiene permisos 0600 (tiene {mode(c.file):o})")
    C.ok(mode(c.folder) == 0o700, f"la carpeta tiene permisos 0700 (tiene {mode(c.folder):o})")
    C.ok(c.listing() == ["limites.json", "limites.lock"], "solo quedan el archivo y el candado", c.listing())
    C.ok(set(doc) == {"version", "five_hour", "seven_day", "written_at"} and doc["version"] == 1,
         "esquema de primer nivel", doc)
    for key, (pct, reset) in (("five_hour", (23.5, FAR)), ("seven_day", (41.2, FAR + 5000))):
        w = doc.get(key, {})
        C.ok(set(w) == {"used_percentage", "resets_at", "observed_at"} and w["used_percentage"] == pct
             and w["resets_at"] == reset, f"{key}: campos y valores", w)
        C.ok(near(w.get("observed_at"), when, 0.001), f"{key}: observed_at es la hora del transcript", (w, when))
    C.ok(near(doc["written_at"], time.time(), 30), "written_at es de ahora")
    text = json.dumps(doc)
    C.ok(all(x not in text for x in (c.root, "lim-", "session", "cwd", "transcript")),
         "sin rutas ni identificadores", text)
c2 = Case()
c2.send(week=(10, FAR))
d2 = c2.saved() or {}
C.ok("five_hour" not in d2 and "seven_day" in d2, "una ventana que falta se omite del archivo", d2)

# 2. Sin transcript válido no se escribe nada
c = Case()
blob = c.blob((10, FAR), (20, FAR))
folder = os.path.join(c.root, "carpeta")
os.makedirs(folder)
for label, extra in (("sin transcript_path", {}), ("transcript inexistente", {"transcript_path": c.root + "/no-existe"}),
                     ("transcript numérico", {"transcript_path": 123}), ("transcript vacío", {"transcript_path": ""}),
                     ("transcript que es una carpeta", {"transcript_path": folder}),
                     ("transcript nulo", {"transcript_path": None}), ("transcript con NUL", {"transcript_path": "a\0b"})):
    out = c.run.raw({**blob, **extra}, 156)
    C.ok(not os.path.exists(c.state) and out.count("\n") == 3, f"{label}: no crea nada y la barra sale", c.listing())
nolimits = c.blob(path=c.transcript()[0])
del nolimits["rate_limits"]
for label, data in (("sin rate_limits", nolimits), ("entrada vacía", "")):
    c.run.raw(data, 156)
    C.ok(not os.path.exists(c.state), f"{label}: no crea nada")
hum = Case()
r = subprocess.run([sys.executable, os.path.join(os.path.dirname(os.path.abspath(__file__)), "humo.py"), SCRIPT],
                   env={**hum.run.env}, capture_output=True, text=True)
C.ok(r.returncode == 0 and not os.path.exists(hum.state), "los ejemplos de la prueba rápida no crean nada",
     r.stdout[-300:])

# 3. Validación de cada ventana
c = Case()
c.send((150, FAR), (-5, FAR))
C.ok(c.window()["used_percentage"] == 100 and c.window("seven_day")["used_percentage"] == 0,
     "el porcentaje se recorta a [0, 100]", c.saved())
path = c.transcript()[0]
for label, limits in (
        ("un porcentaje que no es número", {"five_hour": {"used_percentage": "9", "resets_at": FAR},
                                           "seven_day": {"used_percentage": True, "resets_at": FAR}}),
        ("un resets_at que no es número o falta", {"five_hour": {"used_percentage": 10, "resets_at": "x"},
                                                   "seven_day": {"used_percentage": 10}}),
        ("NaN e infinito", {"five_hour": {"used_percentage": float("nan"), "resets_at": FAR},
                            "seven_day": {"used_percentage": 5, "resets_at": float("inf")}}),
        ("una ventana que no es un objeto", {"five_hour": 5, "seven_day": [1]}),
        ("rate_limits que no es un objeto", "no")):
    c = Case()
    path = c.transcript()[0]
    c.run.raw({**c.blob(path=path), "rate_limits": limits}, 156)
    C.ok(c.saved() is None, f"{label} se ignora", c.saved())
c = Case()
c.send((10, int(NOW) - 9 * 86400), (10, int(NOW) - 5))
C.ok(c.saved() is None, "una ventana vencida o de hace más de 8 días no se guarda", c.saved())
c.send((10, int(NOW) - 5), (33, FAR))
C.ok("seven_day" in (c.saved() or {}) and "five_hour" not in (c.saved() or {}),
     "la ventana vencida se omite y la vigente se guarda", c.saved())

# 4. Reglas de fusión
c = Case()
c.send((50, FAR), age=100)
before = c.saved()
c.send((90, FAR - 500), age=95)  # otra ventana anterior, con más uso, pero observada solo 5 s después
C.ok(c.saved() == before, "distinta ventana anterior sin observación claramente más nueva: se conserva lo guardado", c.saved())
c.send((5, FAR - 500), age=1)  # anterior, pero observada 99 s después: el servidor adelantó el reinicio
C.ok(c.window().get("resets_at") == FAR - 500 and c.window().get("used_percentage") == 5,
     "un reinicio adelantado con observación más nueva (30 s o más) se acepta", c.window())
c.send((70, FAR + 500), age=3000)  # ventana posterior: se acepta aunque su transcript sea más viejo
C.ok(c.window().get("resets_at") == FAR + 500 and c.window().get("used_percentage") == 70,
     "se acepta una ventana posterior (más de 120 s después)", c.window())

c = Case()
seen = c.send((50, FAR), age=1000)
before = c.saved()
c.send((30, FAR), age=1)  # sesión inactiva con transcript más nuevo, pero menos uso
C.ok(c.saved() == before, "misma ventana: menos uso no baja el valor aunque el transcript sea más nuevo", c.saved())
c.send((60, FAR), age=5000)  # más uso, aunque su transcript sea más viejo
C.ok(c.window().get("used_percentage") == 60 and near(c.window().get("observed_at"), seen, 0.001),
     "misma ventana: más uso se acepta aunque su transcript sea más viejo (observed_at es el máximo)", c.window())
c.send((60, FAR), age=2)  # igual uso y observación más nueva: se acepta y sube observed_at
C.ok(c.window().get("used_percentage") == 60 and c.window().get("observed_at", 0) > seen + 900,
     "misma ventana: igual uso se acepta y observed_at sube", c.window())

c = Case()
c.send((50, FAR), age=10)
before = c.saved()
c.send((40, FAR + 60), age=500)  # 60 s de diferencia: misma ventana, con menos uso
C.ok(c.saved() == before, "tolerancia: un resets_at distinto en 60 s es la misma ventana (menos uso se rechaza)", c.saved())
c.send((70, FAR + 60), age=500)  # misma ventana con más uso: se acepta, pero se conserva el resets_at guardado
C.ok(c.window().get("used_percentage") == 70 and c.window().get("resets_at") == FAR,
     "tolerancia: más uso se acepta y se conserva el resets_at guardado (sin deriva)", c.window())
c.send((10, FAR + 260), age=900)  # 260 s más: ventana posterior, aunque con menos uso y más vieja
C.ok(c.window().get("used_percentage") == 10 and c.window().get("resets_at") == FAR + 260,
     "fuera de la tolerancia y posterior es otra ventana", c.window())

c = Case()
os.makedirs(c.folder)
past = int(time.time()) - 100
with open(c.file, "w") as f:
    json.dump({"version": 1, "five_hour": {"used_percentage": 99, "resets_at": past, "observed_at": past - 50}}, f)
c.send((5, FAR), age=1)
C.ok(c.window().get("used_percentage") == 5 and c.window().get("resets_at") == FAR,
     "lo guardado ya vencido se reemplaza por lo nuevo", c.window())
with open(c.file, "w") as f:
    json.dump({"version": 1, "five_hour": {"used_percentage": 99, "resets_at": past, "observed_at": past - 50},
               "seven_day": {"used_percentage": 3, "resets_at": FAR, "observed_at": past}, "written_at": past}, f)
c.send(week=(4, FAR))
C.ok(c.window().get("used_percentage") == 99 and c.window().get("resets_at") == past,
     "una ventana guardada ya vencida se conserva (el widget la usa para mostrar el reinicio)", c.saved())

# Sin fcntl la barra sigue y no se guarda nada
NOFCNTL = os.path.join(W, "sin-fcntl.sh")
src = open(SCRIPT, encoding="utf-8").read()
C.ok("    import fcntl\n" in src, "el script importa fcntl dentro de un try")
with open(NOFCNTL, "w", encoding="utf-8") as f:
    f.write(src.replace("    import fcntl\n", "    import fcntl_que_no_existe as fcntl\n", 1))
os.chmod(NOFCNTL, 0o755)
c = Case(NOFCNTL)
c.send((10, FAR))
C.ok(c.saved() is None and not os.path.exists(c.state), "sin fcntl la barra sale bien y no guarda nada")

# Horizonte: un resets_at absurdo (p. ej. en milisegundos) se ignora y un archivo envenenado se cura
c = Case()
MS = int(time.time() * 1000)
c.send((10, MS), (10, MS))
C.ok(c.saved() is None, "un resets_at en milisegundos se ignora", c.saved())
t1 = int(time.time())
c.send((10, t1 + 5 * 3600 + 660), (10, t1 + 7 * 86400 + 7300))
C.ok(c.saved() is None, "más allá de 5 h + 10 min (5 h) o 7 d + 1 h (semana) se ignora", c.saved())
c.send((10, int(time.time()) + 5 * 3600 + 300), (10, int(time.time()) + 7 * 86400 + 1800))
C.ok(set(c.saved() or {}) >= {"five_hour", "seven_day"}, "dentro del horizonte se guarda", c.saved())
c = Case()
os.makedirs(c.folder)
poison = {"version": 1, "five_hour": {"used_percentage": 40, "resets_at": MS, "observed_at": time.time()},
          "seven_day": {"used_percentage": 3, "resets_at": FAR + 9000, "observed_at": time.time() - 10},
          "written_at": time.time()}
with open(c.file, "w") as f:
    json.dump(poison, f)
c.send((12, FAR), age=1)
C.ok(c.window().get("used_percentage") == 12 and c.window().get("resets_at") == FAR,
     "un archivo envenenado (resets_at en ms) se cura con el primer dato válido", c.saved())
C.ok(c.window("seven_day").get("used_percentage") == 3, "al curarlo se conserva la otra ventana", c.saved())
with open(c.file, "w") as f:
    json.dump(poison, f)
c.send(week=(4, FAR + 9000), age=1)  # solo llega la semana: la ventana envenenada se descarta de todos modos
C.ok("five_hour" not in (c.saved() or {}) and c.window("seven_day").get("used_percentage") == 4,
     "el archivo envenenado se limpia aunque el dato nuevo sea de otra ventana", c.saved())

c = Case()
c.send((50, FAR), (20, FAR + 9000))
c.send((51, FAR), age=1)  # falta seven_day
C.ok(c.window("seven_day").get("used_percentage") == 20 and c.window().get("used_percentage") == 51,
     "una ventana ausente conserva la guardada", c.saved())
c = Case()
c.send((50, FAR))
c.send((99, int(time.time()) - 5), (7, FAR + 9000), age=1)  # five_hour vencida
C.ok(c.window().get("used_percentage") == 50 and c.window("seven_day").get("used_percentage") == 7,
     "una ventana vencida no pisa lo guardado", c.saved())

c = Case()
os.makedirs(c.folder)
for label, junk in (("vacío", b""), ("truncado", b'{"version":1,"five_h'), ("que no es un objeto", b"[1,2]"),
                    ("de otra versión", b'{"version":9,"five_hour":{"used_percentage":99,"resets_at":%d,'
                                        b'"observed_at":1}}' % FAR)):
    with open(c.file, "wb") as f:
        f.write(junk)
    c.send((12, FAR), age=5)
    C.ok(c.window().get("used_percentage") == 12, f"archivo existente {label}: se trata como vacío y se sobrescribe",
         c.saved())
    os.unlink(c.file)

# 5. Umbral de 30 s para no reescribir (se comprueba por el mtime del archivo)
c = Case()
c.send((50, FAR), age=100)
SENTINEL = 1_000_000_000


def stamp():
    os.utime(c.file, (SENTINEL, SENTINEL))


def rewritten():
    return int(os.stat(c.file).st_mtime) != SENTINEL


stamp()
c.send((50, FAR), age=90)  # observed_at avanza 10 s
C.ok(not rewritten(), "avanzar 10 s la observación no reescribe")
c.send((50, FAR), age=75)  # 25 s
C.ok(not rewritten(), "avanzar 25 s la observación no reescribe")
inode = os.stat(c.file).st_ino
c.send((50, FAR), age=60)  # 40 s
C.ok(rewritten(), "avanzar 40 s la observación reescribe")
C.ok(os.stat(c.file).st_ino != inode, "la escritura es atómica: un archivo nuevo que reemplaza al anterior (rename)")
C.ok(near(c.window().get("observed_at"), time.time() - 60, 5), "observed_at quedó actualizado", c.window())
stamp()
c.send((50, FAR), age=60)  # idéntico: nada que escribir
C.ok(not rewritten(), "un dato idéntico no reescribe")
c.send((50.5, FAR), age=60)  # mismo transcript, más uso
C.ok(rewritten(), "un cambio de uso reescribe aunque observed_at no avance")
stamp()
c.send((50.5, FAR + 7), age=60)  # misma ventana: se conserva el resets_at guardado, sin cambio que escribir
C.ok(not rewritten() and c.window().get("resets_at") == FAR, "un resets_at que solo deriva no reescribe", c.window())
c.send((60, FAR + 7), age=60)
C.ok(rewritten() and c.window().get("resets_at") == FAR and c.window().get("used_percentage") == 60,
     "más uso reescribe y conserva el resets_at guardado", c.window())

# 6. Concurrencia: 20 procesos a la vez con datos distintos
c = Case()
base = time.time() - 600
blobs = []
for i in range(20):
    path = os.path.join(c.root, f"c{i}.jsonl")
    open(path, "w").write("{}\n")
    os.utime(path, (base + i, base + i))  # más uso y observación más reciente a la vez: no depende del orden
    blobs.append(json.dumps(c.blob((i + 1, FAR), (30 + i, FAR + 9000), path)).encode())
bad_reads, stop = [], threading.Event()


def reader():
    while not stop.is_set():
        try:
            with open(c.file, "rb") as f:
                json.load(f)
        except FileNotFoundError:
            pass
        except ValueError as e:
            bad_reads.append(str(e))


def expected():
    return c.window().get("used_percentage") == 20 and c.window("seven_day").get("used_percentage") == 49


t = threading.Thread(target=reader)
t.start()
waves, failures = 0, []
while waves < 5 and not expected():  # una barra puede omitir un ciclo si no logra el candado: se repite la oleada
    waves += 1
    ps = [subprocess.Popen([SCRIPT], stdin=subprocess.PIPE, stdout=subprocess.PIPE, stderr=subprocess.PIPE,
                           env={**c.run.env, "COLUMNS": "156"}) for _ in blobs]
    for p, text in zip(ps, blobs):
        p.stdin.write(text)
        p.stdin.close()
    for p in ps:
        out, err = p.stdout.read(), p.stderr.read()
        if p.wait() != 0 or err or out.count(b"\n") != 3:
            failures.append((p.returncode, err[-200:]))
stop.set()
t.join()
C.ok(not failures, "concurrencia: los 20 procesos terminan bien y sin errores", failures[:3])
C.ok(not bad_reads, "concurrencia: ninguna lectura vio un JSON incompleto", bad_reads[:3])
C.ok(expected(), f"concurrencia: queda el mayor uso de cada ventana (oleadas: {waves})", c.saved())
C.ok(near(c.window().get("observed_at"), base + 19, 0.001), "concurrencia: observed_at es el más reciente", c.saved())
C.ok(c.listing() == ["limites.json", "limites.lock"], "concurrencia: no quedan temporales", c.listing())

# 7. Resistencia: matar procesos con SIGKILL mientras escriben
c = Case()
c.send((1, FAR), age=900)
C.ok(c.saved() is not None, "resistencia: hay un archivo inicial")
rng, broken, killed = random.Random(7), [], 0
for i in range(50):
    path, _ = c.transcript(age=1)
    p = subprocess.Popen([SCRIPT], stdin=subprocess.PIPE, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL,
                         env={**c.run.env, "COLUMNS": "156"})
    p.stdin.write(json.dumps(c.blob((2 + i, FAR), path=path)).encode())
    p.stdin.close()
    time.sleep(rng.uniform(0.02, 0.12))
    p.send_signal(signal.SIGKILL)
    killed += p.wait() == -signal.SIGKILL
    doc = c.saved()
    if not (isinstance(doc, dict) and doc.get("version") == 1
            and isinstance(doc.get("five_hour", {}).get("used_percentage"), (int, float))):
        broken.append((i, doc))
C.ok(not broken, f"resistencia: tras cada una de 50 muertes el archivo es JSON válido ({killed} procesos muertos)",
     broken[:3])
for f in c.listing():  # un temporal de más de 5 minutos es un resto: se limpia
    full = os.path.join(c.folder, f)
    if f.endswith(".tmp") and time.time() - os.stat(full).st_mtime > 300:
        os.unlink(full)
c.send((99, FAR), age=1)  # el candado quedó libre y un proceso normal escribe
C.ok(c.window().get("used_percentage") == 99, "resistencia: el candado no queda retenido y se puede escribir",
     c.saved())
C.ok(c.listing() == ["limites.json", "limites.lock"], "resistencia: sin temporales huérfanos al terminar", c.listing())

# 8. La salida no cambia: idéntica byte a byte con y sin la función
text = open(SCRIPT, encoding="utf-8").read()
CALL = "try:\n    save_limits(data)\nexcept Exception:\n    pass\n'"
C.ok(CALL in text, "el script llama a save_limits al final, en su propio try")
OFF = os.path.join(W, "sin-limites.sh")
with open(OFF, "w", encoding="utf-8") as f:
    f.write(text.replace(CALL, "pass\n'"))
os.chmod(OFF, 0o755)
versions = {"la misma sin guardar": OFF}
if os.environ.get("STATUSLINE_ANTERIOR"):
    versions["la versión anterior"] = os.path.abspath(os.environ["STATUSLINE_ANTERIOR"])
c = Case()
tpath = c.transcript(age=20)[0]
repo = new_repo(f"{W}/repo")
plain_dir = f"{W}/simple"
os.makedirs(plain_dir)
t0 = int(time.time())
SAMPLES = {
    "dos límites": c.blob((41, t0 + 8000), (62, t0 + 400000), tpath),
    "con cwd repo": {**payload("r", repo, five=(41, 8000), week=(62, 400000)), "transcript_path": tpath},
    "uso alto": {**payload("a", plain_dir, 91, 337000, five=(97, 1500), week=(88, 78960)), "transcript_path": tpath},
    "solo semana": {**payload("s", plain_dir, week=(62, 78960)), "transcript_path": tpath},
    "sin límites": {**payload("n", plain_dir), "transcript_path": tpath},
    "sin datos": {**payload("d", plain_dir, None, 0), "transcript_path": tpath},
    "transcript inexistente": {**payload("x", plain_dir, five=(10, 5000)), "transcript_path": "/no/existe"},
    "límites ilegibles": {**payload("i", plain_dir), "rate_limits": "no", "transcript_path": tpath},
    "no es un objeto": "[1, 2, 3]",
    "JSON roto": "{esto no es json",
}
for version, other in versions.items():
    ref = Case(other)
    for name, data in SAMPLES.items():
        for cols in (156, 60):
            for _ in range(5):  # Clawd y los minutos restantes cambian con el reloj: se repite si se cruza un segundo
                a, b = c.run.raw(data, cols), ref.run.raw(data, cols)
                if a == b:
                    break
            C.ok(a == b, f"salida idéntica a {version}: {name} a {cols} columnas", (a[:200], b[:200]))

C.done()
