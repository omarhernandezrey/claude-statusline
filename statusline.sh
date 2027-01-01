#!/usr/bin/env bash
# Status line de Claude Code: usa solo el JSON recibido por stdin (sin red).
# El programa va entre comillas simples: no usar comillas simples dentro.
exec python3 -I -S -c '
import hashlib, json, math, os, subprocess, sys, time, unicodedata

RESET, BOLD = "\x1b[0m", "\x1b[1m"
# Paleta de 256 colores: tonos suaves, legibles en fondos oscuros.
LABEL, TRACK, SOFT, MODEL, FOLDER, BRANCH, GREEN, YELLOW, RED = (
    f"\x1b[38;5;{c}m" for c in (245, 239, 250, 216, 111, 176, 114, 221, 203))
DAYS = ("lun", "mar", "mié", "jue", "vie", "sáb", "dom")
NA = "—"
EFFORT = {"low": "bajo", "medium": "medio", "high": "alto", "xhigh": "muy alto", "max": "máximo"}
BRANCH_TTL = 30  # segundos; un cambio en .git/HEAD invalida antes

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


def git(cwd, *args):
    try:
        r = subprocess.run(
            ["git", "-C", cwd, *args], capture_output=True, text=True, timeout=2,
            env={**os.environ, "GIT_OPTIONAL_LOCKS": "0"},
        )
        return r.stdout.strip() if r.returncode == 0 else ""
    except (OSError, subprocess.SubprocessError, ValueError):
        return ""


def mtime(path):
    try:
        return os.stat(path).st_mtime_ns if path else None
    except OSError:
        return None


def branch_for(cwd, session):
    # XDG_RUNTIME_DIR es privado y se vacía al reiniciar: no acumula archivos.
    base = os.environ.get("XDG_RUNTIME_DIR", "")
    if not os.access(base, os.W_OK):
        base = os.path.expanduser("~/.cache")
    folder = os.path.join(base, "claude-statusline")
    path = os.path.join(folder, hashlib.sha256(session.encode()).hexdigest()[:24] + ".json")
    now = time.time()
    if session:
        try:
            with open(path, encoding="utf-8") as f:
                c = json.load(f)
            if (c["cwd"] == cwd and 0 <= now - c["ts"] < BRANCH_TTL
                    and c["mtime"] == mtime(c["head"])):
                return c["branch"]
        except (OSError, ValueError, KeyError, TypeError):
            pass
    head = git(cwd, "rev-parse", "--path-format=absolute", "--git-path", "HEAD")
    stamp = mtime(head)
    branch = ""
    if head:
        branch = git(cwd, "symbolic-ref", "--short", "-q", "HEAD")
        if not branch:
            sha = git(cwd, "rev-parse", "--short", "HEAD")
            branch = f"({sha})" if sha else ""
    if session:
        try:
            os.makedirs(folder, mode=0o700, exist_ok=True)
            tmp = f"{path}.{os.getpid()}"
            with open(tmp, "w", encoding="utf-8") as f:
                json.dump({"cwd": cwd, "ts": now, "head": head, "mtime": stamp, "branch": branch}, f)
            os.replace(tmp, path)
        except OSError:
            pass
    return branch


def gauge(pct, size):
    if pct is None:
        return [(TRACK, "━" * size + " " * bool(size)), (LABEL, f"{NA:>3}  ")]
    shown = max(0, int(pct + 1e-6))  # truncado: color y número siempre coinciden
    color = GREEN if shown < 50 else YELLOW if shown < 80 else RED
    half = max(0, min(size * 2, round(size * 2 * pct / 100)))  # precisión de media celda
    if pct > 0 and size:
        half = max(1, half)
    fill = "━" * (half // 2) + "╸" * (half % 2)
    return [(color, fill), (TRACK, "━" * (size - len(fill)) + " " * bool(size)),
            (BOLD + color, f"{shown:>3} %")]


def reset_label(epoch, weekly):
    try:
        t = time.localtime(epoch) if epoch is not None else None
    except (ValueError, OverflowError, OSError):
        t = None
    if t is None:
        return NA
    clock = time.strftime("%H:%M", t)
    return f"{DAYS[t.tm_wday]} {t.tm_mday:02d}/{t.tm_mon:02d} {clock}" if weekly else clock


def limit_data(data, key):
    pct = number(get(data, "rate_limits", key, "used_percentage"))
    reset = number(get(data, "rate_limits", key, "resets_at"))
    if reset is not None and reset <= time.time():
        return None, None  # ventana ya reiniciada: el dato recibido caducó
    return pct, reset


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
    # Línea 1
    model = text(get(data, "model", "display_name")) or NA
    level = text(get(data, "effort", "level"))
    effort = EFFORT.get(level, level) or NA
    raw_cwd = get(data, "workspace", "current_dir") or get(data, "cwd")
    raw_cwd = raw_cwd if isinstance(raw_cwd, str) else ""
    session = get(data, "session_id")
    branch = text(branch_for(raw_cwd, session if isinstance(session, str) else "")) if raw_cwd else ""
    home = os.path.expanduser("~")
    folder = raw_cwd
    if folder == home or folder.startswith(home + "/"):
        folder = "~" + folder[len(home):]
    folder = text(folder) or NA
    short = folder.rstrip("/").rsplit("/", 1)[-1] or folder

    def head(path, labels):
        a, e, b, c = ("Modelo    ", "Esfuerzo ", "Carpeta ", "Rama ") if labels else ("", "", "", "")
        line = [(LABEL, a), (BOLD + MODEL, model), sep, (LABEL, e), (SOFT, effort), sep, (LABEL, b), (FOLDER, path)]
        return line + [sep, (LABEL, c), (BRANCH, branch)] if branch else line

    print(first_fit([head(folder, True), head(short, True), head(short, False)], limit))

    # Línea 3: se calcula antes para que la barra de contexto mida lo mismo
    p5, r5 = limit_data(data, "five_hour")
    p7, r7 = limit_data(data, "seven_day")

    def window(label, pct, reset, weekly, word, size):
        line = [(LABEL, label)] + gauge(pct, size)
        if pct is None and reset is None:
            return line  # sin datos basta un solo guion
        return line + [(LABEL, word), (SOFT, reset_label(reset, weekly))]

    def limits(l5, l7, word, size, gap=sep):
        return window(l5, p5, r5, False, word, size) + [gap] + window(l7, p7, r7, True, word, size)

    full, tight = ("5 horas   ", "Semana  "), ("5 h ", "Sem ")
    slim = (TRACK, " │ ")
    options = ([(n, limits(*full, "  reinicia ", n)) for n in (20, 16, 12, 10)]
               + [(n, limits(*full, "  ↻ ", n)) for n in (12, 10, 8, 6)]
               + [(n, limits(*tight, " ↻ ", n, slim)) for n in (6, 4, 3, 0)])
    size, line3 = next((o for o in options if width(o[1]) <= limit), options[-1])

    # Línea 2
    ctx = number(get(data, "context_window", "used_percentage"))
    print(first_fit([[(LABEL, "Contexto  ")] + gauge(ctx, n) for n in (max(size, 6), 0)], limit))
    print(render(line3, limit))


main()
'
