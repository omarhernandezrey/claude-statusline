#!/usr/bin/env bash
# Status line de Claude Code: usa solo el JSON recibido por stdin (sin red).
# El programa va entre comillas simples: no usar comillas simples dentro.
exec python3 -I -S -c '
import hashlib, json, math, os, subprocess, sys, time, unicodedata

RESET, BOLD = "\x1b[0m", "\x1b[1m"
# Paleta de 256 colores: tonos suaves, legibles en fondos oscuros.
LABEL, TRACK, SOFT, MODEL, FOLDER, BRANCH, GREEN, YELLOW, RED = (
    f"\x1b[38;5;{c}m" for c in (245, 239, 250, 216, 111, 176, 114, 221, 203))
CLAWD_MIN = 73  # columnas que deben quedar para los datos; si no, no se dibuja a Clawd
DAYS = ("lun", "mar", "mié", "jue", "vie", "sáb", "dom")
NA = "—"
EFFORT = {"low": "bajo", "medium": "medio", "high": "alto", "xhigh": "muy alto", "max": "máximo"}
GIT_TTL = 10  # segundos; un cambio en HEAD o en el índice invalida antes

sys.stdout.reconfigure(encoding="utf-8", errors="replace")


def get(obj, *keys):
    for key in keys:
        obj = obj.get(key) if isinstance(obj, dict) else None
    return obj


def text(value):
    if not isinstance(value, str):
        return ""
    return "".join(c for c in value if unicodedata.category(c)[0] != "C")


def number(value):
    ok = isinstance(value, (int, float)) and not isinstance(value, bool) and math.isfinite(value)
    return value if ok else None


# Una línea es una lista de segmentos (color, texto): el ancho se mide sin ANSI.
def char_width(c):
    if unicodedata.combining(c):
        return 0
    return 2 if unicodedata.east_asian_width(c) in "WF" else 1


def width(segments):
    return sum(char_width(c) for _, s in segments for c in s)


def render(segments, limit):
    cut = width(segments) > limit
    room = limit - 1 if cut else limit
    out = []
    for color, s in segments:
        kept = ""
        for c in s:
            if char_width(c) > room:
                room = -1
                break
            room -= char_width(c)
            kept += c
        if kept:
            out.append(f"{color}{kept}{RESET}")
        if room < 0:
            break
    return "".join(out) + ("…" if cut else "")


def first_fit(variants, limit):
    for segments in variants:
        if width(segments) <= limit:
            break
    return render(segments, limit)


def git(cwd, *args, timeout=2):
    """Salida de git, o None si falla o tarda demasiado."""
    try:
        r = subprocess.run(
            ["git", "-c", "core.fsmonitor=false", "-C", cwd, *args], capture_output=True,
            encoding="utf-8", errors="replace", timeout=timeout, stdin=subprocess.DEVNULL,
            env={**os.environ, "GIT_OPTIONAL_LOCKS": "0"},
        )
        return r.stdout.rstrip("\n") if r.returncode == 0 else None
    except (OSError, subprocess.SubprocessError, ValueError):
        return None


def mtime(path):
    try:
        return os.stat(path).st_mtime_ns if path else None
    except OSError:
        return None


def git_info(cwd, session):
    """(rama, archivos sin confirmar); rama vacía si no hay repo."""
    # XDG_RUNTIME_DIR es privado y se vacía al reiniciar: no acumula archivos.
    base = os.environ.get("XDG_RUNTIME_DIR", "")
    if not os.access(base, os.W_OK):
        base = os.path.expanduser("~/.cache")
    folder = os.path.join(base, "claude-statusline")
    path = os.path.join(folder, hashlib.sha256(session.encode()).hexdigest()[:24] + ".json")
    now = time.time()

    def load():
        try:
            with open(path, encoding="utf-8") as f:
                c = json.load(f)
            return c if c["cwd"] == cwd and now >= c["ts"] - 60 else {}
        except (OSError, ValueError, KeyError, TypeError):
            return {}

    def save(dirty, ttl):
        try:
            os.makedirs(folder, mode=0o700, exist_ok=True)
            tmp = f"{path}.{os.getpid()}"
            with open(tmp, "w", encoding="utf-8") as f:
                json.dump({"cwd": cwd, "ts": time.time(), "ttl": ttl, "files": files, "stamps": stamps,
                           "branch": branch, "dirty": dirty}, f)
            os.replace(tmp, path)
        except OSError:
            pass

    old = load()
    if old and now - old["ts"] < old["ttl"] and old["stamps"] == [mtime(f) for f in old["files"]]:
        return old["branch"], old["dirty"]

    files = (git(cwd, "rev-parse", "--path-format=absolute", "--git-path", "HEAD",
                 "--git-path", "index") or "").splitlines()
    stamps = [mtime(f) for f in files]
    if not files:
        branch = ""
        save(None, GIT_TTL)
        return branch, None
    branch = git(cwd, "symbolic-ref", "--short", "-q", "HEAD") or ""
    if not branch:
        sha = git(cwd, "rev-parse", "--short", "HEAD")
        branch = f"({sha})" if sha else ""

    # Contar cambios puede ser lento: lo hace un proceso aparte que sobrevive aunque
    # Claude Code cancele este. Mientras termina se muestra el último valor conocido.
    dirty = old.get("dirty")
    save(dirty, 30)
    try:
        pid = os.fork()
    except OSError:
        return branch, dirty
    if pid == 0:
        try:
            os.setsid()
            null = os.open(os.devnull, os.O_RDWR)
            for fd in (0, 1, 2):
                os.dup2(null, fd)
            status = git(cwd, "status", "--porcelain", "--untracked-files=all", timeout=25)
            count = None if status is None else len(status.splitlines())
            save(count, max(GIT_TTL, 20 * (time.time() - now)))
        finally:
            os._exit(0)
    deadline = time.monotonic() + 0.25
    while time.monotonic() < deadline:
        if os.waitpid(pid, os.WNOHANG)[0]:
            return branch, load().get("dirty")
        time.sleep(0.004)
    return branch, dirty


def gauge(pct, size):
    if pct is None:
        return [(TRACK, "─" * size + " " * bool(size)), (LABEL, f"{NA:>3}  ")]
    shown = max(0, int(pct + 1e-6))  # truncado: color y número siempre coinciden
    color = GREEN if shown < 50 else YELLOW if shown < 80 else RED
    half = max(0, min(size * 2, round(size * 2 * pct / 100)))  # precisión de media celda
    if pct > 0 and size:
        half = max(1, half)
    fill = "━" * (half // 2) + "╸" * (half % 2)
    return [(color, fill), (TRACK, "─" * (size - len(fill)) + " " * bool(size)),
            (BOLD + color, f"{shown:>3} %")]


def reset_label(epoch, weekly):
    try:
        t = time.localtime(epoch) if epoch is not None else None
    except (ValueError, OverflowError, OSError):
        t = None
    if t is None:
        return NA
    clock = time.strftime("%H:%M", t)
    if not weekly:
        return clock
    now = time.localtime()
    noon = lambda d: time.mktime((d.tm_year, d.tm_mon, d.tm_mday, 12, 0, 0, 0, 0, -1))
    days = round((noon(t) - noon(now)) / 86400)
    day = {0: "hoy", 1: "mañana"}.get(days, f"{DAYS[t.tm_wday]} {t.tm_mday:02d}/{t.tm_mon:02d}")
    return f"{day} {clock}"


def span(minutes):
    d, h, m = minutes // 1440, minutes // 60 % 24, minutes % 60
    parts = [(d, "d"), (h, "h")] if d else [(h, "h"), (m, "min")]
    return " ".join(f"{n} {u}" for n, u in parts if n) or "<1 min"


def remaining(epoch):
    return "" if epoch is None else f" (en {span(max(1, math.ceil((epoch - time.time()) / 60)))})"


def tokens(n):
    if n < 1000:
        return str(int(n))
    if n < 999500:
        return f"{n / 1000:.0f}k"
    return f"{n / 1e6:.1f}".removesuffix(".0").replace(".", ",") + "M"


def limit_data(data, key):
    pct = number(get(data, "rate_limits", key, "used_percentage"))
    reset = number(get(data, "rate_limits", key, "resets_at"))
    if reset is not None and reset <= time.time():
        return None, None  # ventana ya reiniciada: el dato recibido caducó
    return pct, reset


# Clawd, la mascota de Claude Code. Tiene la forma exacta que dibuja el programa en su
# pantalla de bienvenida: cada celda de texto son 2 x 2 píxeles (caracteres de cuadrante)
# y los ojos son fondo negro dentro de la cabeza. El lienzo de 11 x 3 celdas mide 22 x 6.
WIDE = 11
QUADS = " ▘▝▀▖▌▞▛▗▚▐▜▄▙▟█"  # índice: arriba-izq 1 + arriba-der 2 + abajo-izq 4 + abajo-der 8
# Tintas en RGB. Claude Code las adapta a los colores de la terminal igual que hace con su
# propio Clawd, así que el cuerpo sale del mismo tono que el de la pantalla de bienvenida.
INKS = {
    "body": (215, 119, 87), "eye": (0, 0, 0), "lid": (150, 70, 60), "steel": (168, 168, 168),
    "gold": (255, 204, 60), "sky": (125, 200, 255), "rain": (95, 165, 245), "pink": (255, 125, 175),
    "white": (240, 240, 240), "puff": (190, 190, 190), "red": (255, 70, 70),
}
ORDER = tuple(INKS)
# Giro oficial de Clawd, de frente a espaldas: (ancho del cuerpo, columnas de los ojos).
SPIN = ((13, (5, 13)), (13, (5, 12)), (11, (5, 11)), (9, (6, 9)), (7, (7,)),
        (5, ()), (7, ()), (9, ()), (11, ()), (13, ()))
L1, L2, L3, L4, SIDE, BACK, R4, R3, R2, R1 = 1, 2, 3, 4, 5, 9, 14, 15, 16, 17
# Brazos: píxeles (distancia al cuerpo, fila) de cada postura.
ARMS = {"-": ((1, 2), (2, 2)), "^": ((1, 1), (2, 1)), "U": ((1, 1), (2, 1), (2, 0)),
        "T": ((1, 0), (2, 0)), "v": ((1, 3), (2, 3))}


def ink(name, layer=38):
    return f"{layer};2;" + ";".join(map(str, INKS[name]))


def F(x=2, y=1, t=0, eyes=1, arms="--", legs=3, fx=(), txt=()):
    """Un cuadro. x: 0 a 4. y: 0 en el aire, 1 de pie, 2 agachado. t: giro (None lo oculta).
    eyes: 0 cerrados, 1 abiertos, 2 de susto. arms, uno por lado: - normal, ^ subido,
    U en alto, T sobre la cabeza, v bajado. legs: 3 todas, 1 y 2 un paso. fx: píxeles
    sueltos. txt: letras."""
    return x, y, t, eyes, arms, legs, fx, txt


def paint(frame):
    """Píxeles (columna, fila) -> tinta y letras (celda, línea) -> (carácter, tinta)."""
    x, y, t, eyes, arms, legs, fx, txt = frame
    px = {}
    if t is not None:
        width, look = SPIN[min(t, 18 - t)]
        if t > 9:
            look = tuple(18 - col for col in look)
        left, right = 9 - width // 2, 9 + width // 2
        for row in range(4):
            for col in range(left, right + 1):
                px[x + col, y + row] = "body"
        for col in look:
            for row in range(1, 3 if eyes == 2 else 2):
                px[x + col, y + row] = "eye" if eyes else "lid"
        for side, kind in zip((-1, 1), arms):
            for reach, row in ARMS.get(kind, ()):
                if reach <= (width - 9) // 2:
                    px[x + (left - reach if side < 0 else right + reach), y + row] = "body"
        feet = sorted({left, right} | ({left + 2, right - 2} if width >= 9 else set()))
        for i, col in enumerate(feet):
            if legs >> i % 2 & 1:
                px[x + col, y + 4] = "body"
    for col, row, name in fx:
        px[col, row] = name
    px = {spot: name for spot, name in px.items() if 0 <= spot[0] < 2 * WIDE and 0 <= spot[1] < 6}
    letters = {(cell + i, line): (char, name) for cell, line, word, name in txt for i, char in enumerate(word)}
    return px, letters


def draw(frame):
    px, letters = paint(frame)
    lines = []
    for line in range(3):
        out, last = RESET, None  # el código inicial evita que se recorten los espacios
        for cell in range(WIDE):
            quad = [px.get((2 * cell + dx, 2 * line + dy)) for dy in (0, 1) for dx in (0, 1)]
            inks = sorted({q for q in quad if q}, key=lambda q: (-quad.count(q), ORDER.index(q)))
            style, glyph = None, " "
            if inks:
                # Una celda admite dos tintas (letra y fondo); si hay hueco, solo una.
                solid = len(inks) > 1 and None not in quad
                style = ink(inks[0]) + (";" + ink(inks[1], 48) if solid else "")
                glyph = QUADS[sum(1 << i for i, q in enumerate(quad) if q == inks[0])]
            elif (cell, line) in letters:
                glyph, name = letters[cell, line]
                style = "1;" + ink(name)
            if style != last:
                out += (RESET if last else "") + (f"\x1b[{style}m" if style else "")
                last = style
            out += glyph
        lines.append(out + (RESET if last else "") + "  ")
    return lines


def dots(name, *points):
    return tuple((col, row, name) for col, row in points)


def box(name, left, right, top, bottom):
    return tuple((col, row, name) for col in range(left, right + 1) for row in range(top, bottom + 1))


def say(cell, word, name="white"):
    return ((cell, 0, word, name),)


def bar(row):
    return box("steel", 3, 19, row, row) + box("steel", 2, 2, 0, 1) + box("steel", 20, 20, 0, 1)


def ball(name, spot):
    return box(name, *((2, 3, 1, 1), (8, 9, 0, 0), (14, 15, 0, 0), (20, 21, 1, 1))[spot % 4])


def juggle(step):
    spots = {(step + k) % 4 for k in range(3)}
    return F(arms=("^" if 0 in spots else "-") + ("^" if 3 in spots else "-"),
             fx=ball("gold", step) + ball("sky", step + 1) + ball("pink", step + 2))


RAIN_A = dots("rain", (0, 0), (3, 1), (21, 1), (1, 3), (20, 4))
RAIN_B = dots("rain", (1, 1), (2, 0), (20, 0), (21, 3), (0, 5))
UMBRELLA = box("pink", 6, 17, 0, 0) + tuple(
    spot for cell in range(2, 10) for spot in box("white" if cell % 2 else "pink", 2 * cell, 2 * cell + 1, 1, 1))
CLOUD = (box("puff", 7, 10, 1, 1) + box("puff", 13, 16, 1, 1) + box("puff", 5, 18, 2, 2) + box("puff", 4, 19, 3, 3)
         + box("puff", 5, 18, 4, 4) + box("puff", 7, 10, 5, 5) + box("puff", 12, 16, 5, 5))
WISPS = dots("puff", (5, 1), (9, 0), (14, 1), (18, 2), (4, 4), (10, 3), (16, 5), (20, 4), (12, 2))
SPARKS = dots("gold", (8, 1), (15, 3), (11, 4))
PAUSE = (F(), F())
# Cada escena es una lista de cuadros, uno por segundo. Todas acaban cerca del centro,
# así que se pueden mezclar; entre una y otra Clawd descansa en su pose oficial.
SCENES = {
    "mira": (F(eyes=0), F(t=L1), F(t=L2), F(t=L1), F(), F(t=R1), F(t=R2), F(t=R1)),
    "pasea": (F(t=R2), F(3, t=R2, legs=1), F(4, t=R2, legs=2), F(4), F(4, eyes=0), F(4, t=L2),
              F(3, t=L2, legs=2), F(2, t=L2, legs=1), F(1, t=L2, legs=2), F(0, t=L2, legs=1), F(0),
              F(0, t=R2), F(1, t=R2, legs=1), F(2, t=R2, legs=2)),
    "saluda": (F(arms="-^"), F(arms="-U"), F(arms="-^"), F(arms="-U"), F(arms="-^"), F(eyes=0)),
    "baila": (F(1, t=L1, arms="^v", legs=1), F(3, t=R1, arms="v^", legs=2), F(1, t=L1, arms="^v", legs=1),
              F(3, t=R1, arms="v^", legs=2), F(y=0, arms="UU"), F(y=2)),
    "salta": (F(y=2), F(y=0, arms="UU"), F(y=2), F(y=0, arms="UU"), F(y=2, fx=box("gold", 10, 11, 0, 0)),
              F(txt=say(9, "+1", "gold"))),
    "pesas": (F(y=2, arms="TT", fx=bar(1)), F(eyes=0, arms="TT", fx=bar(0)), F(y=2, arms="TT", fx=bar(1)),
              F(eyes=0, arms="TT", fx=bar(0)), F(y=2, arms="TT", fx=bar(1)), F(eyes=0)),
    "malabares": tuple(juggle(step) for step in range(6)),
    "paraguas": (F(fx=RAIN_A), F(eyes=0, fx=RAIN_B), F(y=2, fx=UMBRELLA + RAIN_A), F(y=2, fx=UMBRELLA + RAIN_B),
                 F(y=2, fx=UMBRELLA + RAIN_A), F(y=2, eyes=0, fx=UMBRELLA + RAIN_B), F(y=2, fx=UMBRELLA)),
    "piensa": (F(t=L1, txt=say(10, "?")), F(t=R1, txt=say(9, ".")), F(eyes=0, txt=say(9, "..")),
               F(arms="UU", txt=say(10, "!", "gold"))),
    "mosca": (F(t=L1, fx=dots("white", (0, 1))), F(t=L2, fx=dots("white", (1, 3))),
              F(t=R1, fx=dots("white", (21, 4))), F(t=R2, fx=dots("white", (20, 2))),
              F(y=2, t=R2, fx=dots("white", (21, 0))), F(y=0, arms="-U"), F(eyes=0)),
    "asoma": (F(y=2), F(y=4), F(y=6), F(y=4), F(y=4, t=L1), F(y=4, t=R1), F(y=0, arms="UU")),
    "estornudo": (F(eyes=0, txt=say(9, "a")), F(y=0, eyes=0, txt=say(9, "aa")),
                  F(y=2, eyes=0, arms="vv", txt=say(2, "¡ACHÍS!")), F(eyes=0)),
    "gira": (F(t=L2), F(t=L4), F(t=6), F(t=BACK), F(t=12), F(t=R4), F(t=R2)),
    "duerme": (F(eyes=0), F(y=2, eyes=0, txt=say(9, "z")), F(y=2, eyes=0, txt=say(9, "zZ")),
               F(y=2, eyes=0, txt=say(9, "z")), F(y=2, eyes=0, txt=say(9, "zZ")),
               F(y=0, eyes=2, txt=say(10, "!"))),
    "burbuja": (F(t=R1, fx=box("sky", 20, 21, 3, 3)), F(t=R1, fx=box("sky", 20, 21, 1, 2)),
                F(t=R1, fx=box("sky", 18, 21, 0, 1)), F(t=R1, eyes=2, fx=dots("sky", (18, 0), (21, 0), (20, 2))),
                F(eyes=0)),
    "magia": (F(t=None, fx=CLOUD), F(t=None, fx=WISPS), F(t=None, fx=SPARKS), F(t=None, fx=CLOUD), F(arms="UU")),
    "cabecea": (F(t=R1, fx=box("white", 20, 21, 0, 0)), F(y=2, fx=box("white", 14, 15, 0, 0)),
                F(fx=box("white", 10, 11, 0, 0)), F(t=L1, arms="^^", fx=box("white", 2, 3, 0, 0)),
                F(t=L2, fx=box("white", 0, 1, 1, 1))),
}
ALERT = (F(eyes=2, arms="UU", txt=say(10, "!", "red")), F(3, t=R2, legs=1), F(4, t=R2, legs=2, txt=say(0, "!", "red")),
         F(4, 0, eyes=2, arms="UU", txt=say(0, "!", "red")), F(3, t=L2, legs=1), F(2, t=L2, legs=2),
         F(1, t=L2, legs=1), F(0, t=L2, legs=2, txt=say(10, "!", "red")),
         F(0, 0, eyes=2, arms="UU", txt=say(10, "!", "red")), F(1, t=R2, legs=1))


def fiesta(year):
    """Fuegos artificiales del 31 de diciembre y el 1 de enero."""
    label = ((3, 0, f"¡{year}!", "gold"),)
    one = (dots("gold", (0, 0), (1, 1), (21, 0)) + dots("pink", (3, 0), (18, 1), (0, 3))
           + dots("sky", (4, 1), (21, 2), (20, 5)))
    two = (dots("pink", (1, 0), (20, 1), (21, 4)) + dots("sky", (2, 1), (19, 0), (0, 4))
           + dots("gold", (5, 0), (1, 2), (20, 3)))
    return (F(t=R1, fx=dots("gold", (21, 5))), F(t=R1, fx=dots("gold", (21, 3))), F(y=2, fx=one, txt=label),
            F(y=2, eyes=0, fx=two, txt=label), F(y=2, fx=one, txt=label),
            F(y=0, arms="UU", fx=dots("gold", (0, 1), (20, 4)) + dots("pink", (21, 0)) + dots("sky", (1, 3))))


def calm_frame(tick):
    """Recorre todas las escenas y las baraja de nuevo en cada vuelta."""
    scenes = dict(SCENES)
    today = time.localtime(tick)
    if (today.tm_mon, today.tm_mday) in ((12, 31), (1, 1)):
        scenes["fiesta"] = fiesta(today.tm_year + (today.tm_mon == 12))
    turn, left = divmod(tick, sum(len(frames) + len(PAUSE) for frames in scenes.values()))
    for name in sorted(scenes, key=lambda n: hashlib.sha256(f"{turn}{n}".encode()).digest()):
        frames = scenes[name] + PAUSE
        if left < len(frames):
            return frames[left]
        left -= len(frames)


def clawd_rows(alert, tick):
    return draw(ALERT[tick % len(ALERT)] if alert else calm_frame(tick))


def main():
    try:
        data = json.loads(sys.stdin.buffer.read())
    except ValueError:
        data = {}
    try:
        cols = int(os.environ.get("COLUMNS", ""))
    except ValueError:
        cols = 0
    limit = max(10, (cols if cols > 0 else 80) - 4)
    sep = (TRACK, "  │  ")
    ctx = number(get(data, "context_window", "used_percentage"))
    p5, r5 = limit_data(data, "five_hour")
    p7, r7 = limit_data(data, "seven_day")
    clawd = ["", "", ""]
    if limit - WIDE - 2 >= CLAWD_MIN:
        limit -= WIDE + 2
        clawd = clawd_rows(max(ctx or 0, p5 or 0, p7 or 0) >= 80, int(time.time()))
    # Línea 1
    model = text(get(data, "model", "display_name")) or NA
    level = text(get(data, "effort", "level"))
    effort = EFFORT.get(level, level) or NA
    raw_cwd = get(data, "workspace", "current_dir") or get(data, "cwd")
    raw_cwd = raw_cwd if isinstance(raw_cwd, str) else ""
    session = get(data, "session_id")
    branch, dirty = git_info(raw_cwd, session if isinstance(session, str) else "") if raw_cwd else ("", None)
    branch = text(branch)
    home = os.path.expanduser("~")
    folder = raw_cwd
    if folder == home or folder.startswith(home + "/"):
        folder = "~" + folder[len(home):]
    folder = text(folder) or NA
    short = folder.rstrip("/").rsplit("/", 1)[-1] or folder

    count = NA if dirty is None else str(dirty)
    changes = [(LABEL, "  todo confirmado")] if dirty == 0 else [(SOFT, f"  {count}"), (LABEL, " sin confirmar")]
    brief = [] if dirty == 0 else [(SOFT, f" ±{count}")]

    def head(path, labels, state):
        a, e, b, c = ("Modelo    ", "Esfuerzo ", "Carpeta ", "Rama ") if labels else ("", "", "", "")
        line = [(LABEL, a), (BOLD + MODEL, model), sep, (LABEL, e), (SOFT, effort), sep, (LABEL, b), (FOLDER, path)]
        return line + [sep, (LABEL, c), (BRANCH, branch)] + state if branch else line

    print(clawd[0] + first_fit([head(folder, True, changes), head(short, True, changes),
                     head(short, True, brief), head(short, False, brief)], limit))

    # Línea 3: se calcula antes para que la barra de contexto mida lo mismo

    def window(label, pct, reset, weekly, word, size, left):
        line = [(LABEL, label)] + gauge(pct, size)
        if pct is None and reset is None:
            return line  # sin datos basta un solo guion
        return line + [(LABEL, word), (SOFT, reset_label(reset, weekly)),
                       (LABEL, remaining(reset) if left else "")]

    def limits(l5, l7, word, size, gap=sep, left=False):
        return window(l5, p5, r5, False, word, size, left) + [gap] + window(l7, p7, r7, True, word, size, left)

    full, tight = ("5 horas   ", "Semana  "), ("5 h ", "Sem ")
    slim = (TRACK, " │ ")
    options = ([(n, limits(*full, "  reinicia ", n, left=True)) for n in (20, 16, 12, 10)]
               + [(n, limits(*full, "  reinicia ", n)) for n in (16, 12, 10)]
               + [(n, limits(*full, "  ↻ ", n)) for n in (12, 10, 8, 6)]
               + [(n, limits(*tight, " ↻ ", n, slim)) for n in (6, 4, 3, 0)])
    size, line3 = next((o for o in options if width(o[1]) <= limit), options[-1])

    # Línea 2
    used = number(get(data, "context_window", "total_input_tokens"))
    detail = []
    if ctx is not None and used:
        # Sin «de N»: el porcentaje es sobre el umbral de autocompactación, no sobre la ventana total
        detail = [(SOFT, f"  {tokens(used)}"), (LABEL, " tokens")]
    usd = number(get(data, "cost", "total_cost_usd"))
    money = NA if usd is None else "US$ " + f"{usd:.2f}".replace(".", ",")
    cost = [sep, (LABEL, "Costo  "), (SOFT, money)]
    ms = number(get(data, "cost", "total_duration_ms"))
    elapsed = [sep, (LABEL, "Sesión  "), (SOFT, NA if ms is None else span(max(0, int(ms // 60000))))]
    bar = max(size, 6)
    print(clawd[1] + first_fit([[(LABEL, "Contexto  ")] + gauge(ctx, n) + extra for n, extra in (
        (bar, detail + cost + elapsed), (bar, detail[:1] + cost + elapsed), (bar, cost + elapsed),
        (bar, cost), (0, cost), (0, []))], limit))
    print(clawd[2] + render(line3, limit))


main()
'
