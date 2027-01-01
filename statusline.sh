#!/usr/bin/env bash
# Status line de Claude Code: usa solo el JSON recibido por stdin (sin red).
# El programa va entre comillas simples: no usar comillas simples dentro.
exec python3 -I -S -c '
import hashlib, json, math, os, subprocess, sys, time, unicodedata

RESET, BOLD = "\x1b[0m", "\x1b[1m"
# Paleta de 256 colores: tonos suaves, legibles en fondos oscuros.
LABEL, TRACK, SOFT, MODEL, FOLDER, BRANCH, GREEN, YELLOW, RED = (
    f"\x1b[38;5;{c}m" for c in (245, 239, 250, 216, 111, 176, 114, 221, 203))
CRAB_MIN = 73  # columnas que deben quedar para los datos; si no, no hay cangrejo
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


# Clawd en pixel art. Cada celda son 2 píxeles (medio bloque: color de letra y de fondo),
# así que no depende de símbolos que cada fuente dibuja distinto.
WIDE, TALL = 11, 6  # lienzo en píxeles: 11 columnas por 3 filas
SHELL, EYE, LID, SAND, WATER, SKY, STEEL, GOLD, PINK, FLY = 173, 16, 130, 179, 74, 117, 247, 221, 211, 244
GAZE = {"front": (2, 6), "left": (2, 5), "right": (3, 6)}


def F(x=0, look="front", arms="", legs=0, y=0, fx=(), text=""):
    """Un cuadro: posición, mirada, pinzas arriba (L, R o LR), patas, altura, píxeles extra y texto."""
    return x, look, arms, legs, y, fx, text


def draw(frame):
    x, look, arms, legs, y, fx, text = frame
    grid = {}

    def put(px, py, color):
        if 0 <= px < WIDE and 0 <= py < TALL:
            grid[px, py] = color

    top = 2 - y
    if look == "spin":  # de perfil
        for py in range(4):
            for px in (3, 4, 5) if py < 3 else (3, 5):
                put(x + px, top + py, SHELL)
    elif look != "none":
        low = legs == "sit"
        top += low
        for py in range(3):
            for px in range(1, 8):
                put(x + px, top + py, SHELL)
        for side, px in (("L", 0), ("R", 8)):
            for py in (-1, 0) if side in arms else (2,):
                put(x + px, top + py, SHELL)
        if not low:
            for px in ((1, 3, 5, 7), (2, 4, 6), (1, 2, 6, 7))[legs]:
                put(x + px, top + 3, SHELL)
        for px in GAZE.get(look, GAZE["front"]):
            put(x + px, top + 1, LID if look == "blink" else EYE)
    for px, py, color in fx:
        put(px, py, color)

    rows = []
    for row in range(TALL // 2):
        line = RESET
        for px in range(WIDE):
            up, down = grid.get((px, row * 2)), grid.get((px, row * 2 + 1))
            letter = text[px:px + 1].strip() if row == 0 else ""
            if up is None and down is None:
                line += f"\x1b[1;38;5;252m{letter}{RESET}" if letter else " "
            elif up == down:
                line += f"\x1b[48;5;{up}m {RESET}"
            elif down is None:
                line += f"\x1b[38;5;{up}m▀{RESET}"
            elif up is None:
                line += f"\x1b[38;5;{down}m▄{RESET}"
            else:
                line += f"\x1b[38;5;{up};48;5;{down}m▀{RESET}"
        rows.append(line + "  ")
    return rows


def dots(color, *points):
    return tuple((px, py, color) for px, py in points)


def beach(*bumps):
    return tuple((px, 5, SAND) for px in range(9)) + tuple((px, 4, SAND) for px in bumps)


BAR = dots(STEEL, *((px, 0) for px in range(1, 8))) + dots(FLY, (0, 0), (8, 0))
UMBRELLA = dots(PINK, (2, 0), (4, 0), (6, 0), (1, 1), (3, 1), (5, 1), (7, 1)) + dots(255, (3, 0), (5, 0), (2, 1), (4, 1), (6, 1))
# Cada escena es una lista de cuadros, uno por segundo. Todas terminan en la posición 0,
# así que se pueden mezclar.
SCENES = {
    "mira": (F(), F(look="blink"), F(look="left"), F(look="right"), F()),
    "pasea": (F(1, "right", legs=1), F(2, "right"), F(2, "blink"), F(1, "left", legs=1), F(0, "left")),
    "saluda": (F(arms="R"), F(), F(arms="R"), F(look="blink")),
    "baila": (F(0, "left", "L", 1), F(2, "right", "R", 2), F(0, "left", "L", 1), F(2, "right", "R", 2),
              F(1, arms="LR", y=1), F()),
    "salta": (F(legs="sit"), F(1, arms="LR", legs=2, y=1), F(2, legs="sit"), F(1, arms="LR", legs=2, y=1),
              F(legs="sit")),
    "pinzas": (F(arms="L"), F(arms="R"), F(arms="LR"), F(), F(arms="LR"), F()),
    "burbuja": (F(fx=dots(SKY, (6, 1))), F(fx=dots(SKY, (6, 0), (7, 0), (6, 1), (7, 1))),
                F(look="right", fx=dots(SKY, (8, 0), (9, 0), (8, 1), (9, 1))),
                F(look="right", arms="LR", fx=dots(SKY, (7, 0), (10, 0), (10, 2)))),
    "duerme": (F(look="blink"), F(look="blink", legs="sit", text="      z"), F(look="blink", legs="sit", text="      zZ"),
               F(look="blink", legs="sit", text="      z"), F(look="blink", legs="sit", text="      zZ"),
               F(arms="LR", text="    !")),
    "moonwalk": (F(0, "left"), F(1, "left", legs=1), F(2, "left"), F(2, "spin"), F(2, "right"),
                 F(1, "right", legs=1), F(0, "right"), F(arms="LR")),
    "pesas": (F(legs="sit"), F(arms="LR", fx=BAR), F(look="blink", arms="LR", fx=BAR), F(arms="LR", fx=BAR),
              F(look="blink")),
    "flexiones": (F(legs="sit", text="    1"), F(text="    1"), F(legs="sit", text="    2"), F(text="    2"),
                  F(legs="sit", text="    3"), F(arms="LR", y=1)),
    "malabares": (F(look="left", arms="L", fx=dots(GOLD, (1, 0)) + dots(SKY, (5, 0)) + dots(PINK, (8, 1))),
                  F(arms="LR", fx=dots(GOLD, (4, 0)) + dots(SKY, (8, 1)) + dots(PINK, (1, 0))),
                  F(look="right", arms="R", fx=dots(GOLD, (8, 1)) + dots(SKY, (1, 0)) + dots(PINK, (5, 0))),
                  F(look="left", arms="L", fx=dots(GOLD, (1, 0)) + dots(SKY, (5, 0)) + dots(PINK, (8, 1))),
                  F(arms="LR", fx=dots(GOLD, (4, 0)) + dots(SKY, (8, 1)) + dots(PINK, (1, 0)))),
    "paraguas": (F(look="left", fx=dots(WATER, (1, 0), (5, 1), (9, 0))),
                 F(look="right", fx=dots(WATER, (3, 1), (7, 0), (10, 2))),
                 F(arms="LR", fx=UMBRELLA + dots(WATER, (10, 1), (9, 4))),
                 F(arms="LR", fx=UMBRELLA + dots(WATER, (9, 0), (10, 3))),
                 F(look="blink", arms="LR", fx=UMBRELLA + dots(WATER, (10, 1), (9, 4))), F()),
    "piensa": (F(look="left", text="    ?"), F(look="left", text="   ."), F(look="blink", text="   .."),
               F(look="right", text="   ..."), F(arms="LR", text="    !")),
    "mosca": (F(look="left", fx=dots(FLY, (0, 0))), F(fx=dots(FLY, (4, 1))), F(look="right", fx=dots(FLY, (8, 0))),
              F(look="right", fx=dots(FLY, (10, 1))), F(legs="sit", fx=dots(FLY, (7, 0))),
              F(arms="LR", legs=2, y=1), F(look="blink")),
    "escondite": (F(legs="sit", fx=beach()), F(y=-1, fx=beach()), F(look="none", fx=beach(3, 4, 5)),
                  F(look="none", fx=beach(3, 4, 5)), F(look="left", y=-1, fx=beach()),
                  F(look="right", y=-1, fx=beach()), F(arms="LR", legs=2, y=1, fx=beach()), F()),
    "estornudo": (F(look="blink", text="  a..."), F(look="blink", arms="LR", text="  aaa"),
                  F(look="blink", legs="sit", text=" CHIS!"), F()),
    "gira": (F(look="right"), F(look="spin"), F(look="left"), F(look="spin"), F(look="right"), F()),
}
# Solo el 31 de diciembre y el 1 de enero
FIESTA = (
    F(legs="sit", fx=dots(GOLD, (4, 1))), F(arms="LR", fx=dots(GOLD, (4, 0), (2, 0), (6, 0)) + dots(PINK, (3, 1), (5, 1))),
    F(1, arms="L", legs=1, fx=dots(SKY, (4, 0), (8, 0)) + dots(PINK, (6, 0), (6, 1))),
    F(arms="LR", fx=dots(GOLD, (1, 0), (7, 0)) + dots(SKY, (3, 1), (5, 0)) + dots(PINK, (9, 1), (10, 3))),
    F(look="blink", arms="LR", fx=dots(PINK, (2, 0), (6, 1)) + dots(GOLD, (4, 0), (9, 0), (10, 2))),
)
ALERT = (F(arms="LR", text="    !"), F(arms="L", legs=1, text="    !"), F(1, "right", legs=2),
         F(2, arms="LR", legs=2, y=1), F(2, arms="R", text="      !"), F(1, "left", legs=2))


def calm_frame(tick):
    """Recorre todas las escenas y las baraja de nuevo en cada vuelta."""
    scenes = dict(SCENES)
    today = time.localtime(tick)
    if (today.tm_mon, today.tm_mday) in ((12, 31), (1, 1)):
        scenes["fiesta"] = FIESTA
    turn, left = divmod(tick, sum(map(len, scenes.values())))
    for name in sorted(scenes, key=lambda n: hashlib.sha256(f"{turn}{n}".encode()).digest()):
        if left < len(scenes[name]):
            return scenes[name][left]
        left -= len(scenes[name])


def crab_rows(alert, tick):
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
    crab = ["", "", ""]
    if limit - WIDE - 2 >= CRAB_MIN:
        limit -= WIDE + 2
        crab = crab_rows(max(ctx or 0, p5 or 0, p7 or 0) >= 80, int(time.time()))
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

    print(crab[0] + first_fit([head(folder, True, changes), head(short, True, changes),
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
    print(crab[1] + first_fit([[(LABEL, "Contexto  ")] + gauge(ctx, n) + extra for n, extra in (
        (bar, detail + cost + elapsed), (bar, detail[:1] + cost + elapsed), (bar, cost + elapsed),
        (bar, cost), (0, cost), (0, []))], limit))
    print(crab[2] + render(line3, limit))


main()
'
