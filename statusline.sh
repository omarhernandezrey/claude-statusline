#!/usr/bin/env bash
# Status line de Claude Code: usa solo el JSON recibido por stdin (sin red).
# El programa va entre comillas simples: no usar comillas simples dentro.
exec python3 -I -S -c '
import hashlib, json, math, os, subprocess, sys, time, unicodedata

RESET, BOLD = "\x1b[0m", "\x1b[1m"
# Paleta de 256 colores: tonos suaves, legibles en fondos oscuros.
LABEL, TRACK, SOFT, MODEL, FOLDER, BRANCH, GREEN, YELLOW, RED = (
    f"\x1b[38;5;{c}m" for c in (245, 239, 250, 216, 111, 176, 114, 221, 203))
CRAB = "\x1b[38;5;173m"
CRAB_MIN = 76  # columnas que deben quedar para los datos; si no, no hay cangrejo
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


# Clawd en miniatura: cada pose son 2 filas de 5 celdas; la tercera fila
# queda libre arriba (efectos) o abajo (cuando salta).
POSES = {
    "front": (" ▛█▜ ", "▀▛▀▜▀"),
    "blink": (" ███ ", "▀▛▀▜▀"),
    "left": (" ▜█▜ ", "▀▛▀▜▀"),
    "right": (" ▛█▛ ", "▀▛▀▜▀"),
    "step": (" ▛█▜ ", "▀▜▀▛▀"),
    "stepl": (" ▜█▜ ", "▀▜▀▛▀"),
    "stepr": (" ▛█▛ ", "▀▜▀▛▀"),
    "wavel": ("▄▛█▜ ", " ▛▀▜▀"),
    "waver": (" ▛█▜▄", "▀▛▀▜ "),
    "up": ("▄▛█▜▄", " ▛▀▜ "),
    "snip": ("▀▛█▜▀", " ▛▀▜ "),
    "crouch": (" ▄▄▄ ", "▀███▀"),
    "sleep": (" ▄▄▄ ", "▄███▄"),
    "push": ("▄███▄", " ▛▀▜ "),
    "thin": (" ▐█▌ ", " ▀█▀ "),
    "sink": ("     ", "▁▛█▜▁"),
    "sand": ("     ", "▁▁▁▁▁"),
}
ROOM = 3  # celdas que puede caminar
# Cada escena es una lista de (pose, posición, efecto); un cuadro por segundo.
# Todas empiezan y terminan en la posición 0, así que se pueden mezclar.
# El efecto "^" significa que está en el aire.
SCENES = {
    "mira": (("front", 0, ""), ("blink", 0, ""), ("left", 0, ""), ("right", 0, ""), ("front", 0, "")),
    "pasea": (("stepr", 1, ""), ("right", 2, ""), ("stepr", 3, ""), ("blink", 3, ""),
              ("stepl", 2, ""), ("left", 1, ""), ("stepl", 0, "")),
    "saluda": (("waver", 0, ""), ("front", 0, ""), ("waver", 0, ""), ("blink", 0, "")),
    "baila": (("wavel", 0, "♪"), ("waver", 1, "    ♪"), ("wavel", 0, "♪"), ("waver", 1, "    ♪"),
              ("up", 0, "♪   ♪")),
    "salta": (("crouch", 0, ""), ("up", 1, "^"), ("crouch", 2, ""), ("up", 1, "^"), ("crouch", 0, "")),
    "pinzas": (("snip", 0, ""), ("up", 0, ""), ("snip", 0, ""), ("up", 0, "")),
    "burbuja": (("front", 0, "   ·"), ("front", 0, "   •"), ("front", 0, "   ○"), ("up", 0, "  ✦")),
    "duerme": (("blink", 0, ""), ("sleep", 0, "   z"), ("sleep", 0, "   zZ"), ("sleep", 0, "   z"),
               ("sleep", 0, "   zZ"), ("up", 0, "  !")),
    "moonwalk": (("left", 0, "♪"), ("stepl", 1, "    ♪"), ("left", 2, "♪"), ("stepl", 3, "    ♪"),
                 ("thin", 3, ""), ("right", 2, "♪"), ("stepr", 1, "    ♪"), ("up", 0, "  ✦")),
    "pesas": (("crouch", 0, ""), ("push", 0, "▐━━━▌"), ("up", 0, "▐━━━▌"), ("push", 0, "▐━━━▌"),
              ("up", 0, "▐━━━▌"), ("blink", 0, "")),
    "flexiones": (("crouch", 0, "  1"), ("front", 0, "  1"), ("crouch", 0, "  2"), ("front", 0, "  2"),
                  ("crouch", 0, "  3"), ("up", 0, "  ✦")),
    "malabares": (("wavel", 0, "•  · "), ("up", 0, " • ·"), ("waver", 0, " ·  •"), ("up", 0, "· • "),
                  ("wavel", 0, "•  · "), ("up", 0, " • ·"), ("waver", 0, " ·  •")),
    "paraguas": (("left", 0, "\"  \"  \""), ("up", 0, "▗▄▄▄▖ \""), ("up", 0, "▗▄▄▄▖\""),
                 ("up", 0, "▗▄▄▄▖ \""), ("up", 0, "▗▄▄▄▖\""), ("right", 0, "")),
    "piensa": (("left", 0, "  ?"), ("left", 0, "  ."), ("blink", 0, "  .."), ("right", 0, "  ..."),
               ("up", 0, "  !")),
    "mosca": (("left", 0, "∙"), ("front", 0, "  ∙"), ("right", 0, "    ∙"), ("right", 0, "      ∙"),
              ("crouch", 0, "    ∙"), ("snip", 0, "^"), ("blink", 0, "")),
    "escondite": (("crouch", 0, ""), ("sink", 0, ""), ("sand", 0, ""), ("sand", 0, ""), ("sink", 0, ""),
                  ("sand", 0, ""), ("up", 0, "^"), ("front", 0, "")),
    "estornudo": (("blink", 0, "a..."), ("blink", 0, "aa..."), ("crouch", 0, "¡CHÍS!"), ("front", 0, "")),
    "gira": (("right", 0, ""), ("thin", 0, ""), ("blink", 0, ""), ("thin", 0, ""), ("left", 0, ""),
             ("front", 0, "")),
}
# Solo el 31 de diciembre y el 1 de enero
FIESTA = (("crouch", 0, "   ·"), ("right", 0, "   ✦"), ("up", 0, " ✦ · ✦"), ("up", 0, "· ✦ ·"), ("snip", 0, "✦ · ✦"))
ALERT = (("up", 0, "  !"), ("snip", 0, "  !"), ("step", 1, ""), ("up", 2, "^"), ("snip", 2, "  !"), ("step", 1, ""))


def pad(row, shift):
    return (" " * shift + row).ljust(5 + ROOM)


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
    pose, shift, effect = ALERT[tick % len(ALERT)] if alert else calm_frame(tick)
    top, bottom = POSES[pose]
    body = [(CRAB, top), (CRAB, bottom)]
    rows = body + [(CRAB, "")] if effect == "^" else [(RED if alert else SOFT, effect), *body]
    # El color va antes de los espacios para que no se recorten al inicio de la línea
    return [f"{color}{pad(row, shift)}{RESET}  " for color, row in rows]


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
    if limit - ROOM - 7 >= CRAB_MIN:
        limit -= ROOM + 7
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
