"""Utilidades comunes de las pruebas del status line."""
import json, os, re, subprocess, sys, time, unicodedata

KIT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
NOW = int(time.time())


def target():
    """El script a probar: el que se pase como argumento o, si no, el de esta carpeta."""
    args = [a for a in sys.argv[1:] if not a.startswith("--")]
    return os.path.abspath(os.path.expanduser(args[0])) if args else os.path.join(KIT, "statusline.sh")


def workdir(name):
    """Carpeta de trabajo nueva para esta ejecución. Va en la carpeta temporal del usuario,
    que el sistema vacía al reiniciar: las pruebas no borran nada por su cuenta."""
    base = os.environ.get("XDG_RUNTIME_DIR", "")
    if not (base and os.access(base, os.W_OK)):
        import tempfile
        base = tempfile.gettempdir()
    path = os.path.join(base, "claude-statusline-pruebas", f"{name}-{time.strftime('%Y%m%d-%H%M%S')}-{os.getpid()}")
    os.makedirs(path)
    return path


def plain(s):
    return re.sub(r"\x1b\[[0-9;]*m", "", s)


def wide(s):
    return sum(0 if unicodedata.combining(c) else 2 if unicodedata.east_asian_width(c) in "WF" else 1 for c in s)


def source(script):
    """El programa en Python que lleva dentro el script, sin la parte que lo ejecuta."""
    text = open(script, encoding="utf-8").read().split("-c '", 1)[1].rsplit("'", 1)[0]
    assert "\ndata = {}\ntry:\n" in text, "no encuentro el arranque del programa"
    return text.rsplit("\ndata = {}\ntry:\n", 1)[0]


def payload(sid, cwd, ctx=23, tok=92000, five=None, week=None, model="Fable 5.2", effort="max", usd=17.06,
            ms=3780000):
    """Un JSON como el que envía Claude Code. five y week: (porcentaje, segundos que faltan
    desde este instante)."""
    d = dict(session_id=f"{sid}-{NOW}-{os.getpid()}", model={"display_name": model}, workspace={"current_dir": cwd},
             context_window={"used_percentage": ctx, "total_input_tokens": tok},
             cost={"total_cost_usd": usd, "total_duration_ms": ms})
    if effort is not None:
        d["effort"] = {"level": effort}
    limits = {k: dict(used_percentage=v[0], resets_at=int(time.time()) + v[1])
              for k, v in (("five_hour", five), ("seven_day", week)) if v}
    if limits:
        d["rate_limits"] = limits
    return d


class Runner:
    """Ejecuta el script con un entorno aislado: su caché va a la carpeta de trabajo."""

    def __init__(self, script, work, path=None):
        self.script, self.work = script, work
        self.env = {**os.environ, "XDG_RUNTIME_DIR": os.path.join(work, "cache")}
        os.makedirs(self.env["XDG_RUNTIME_DIR"], exist_ok=True)
        if path:
            self.env["PATH"] = f"{path}:{os.environ['PATH']}"

    def raw(self, data, cols=None):
        env = dict(self.env)
        env.pop("COLUMNS", None)
        if cols:
            env["COLUMNS"] = str(cols)
        text = data if isinstance(data, str) else json.dumps(data)
        r = subprocess.run([self.script], input=text, env=env, capture_output=True, text=True)
        assert r.returncode == 0 and not r.stderr, (r.returncode, r.stderr[-400:])
        return r.stdout

    def __call__(self, data, cols=None):
        return plain(self.raw(data, cols)).splitlines()


class Checks:
    """Lleva la cuenta de las comprobaciones y de los fallos."""

    def __init__(self, title):
        self.title, self.total, self.fails = title, 0, []

    def ok(self, condition, what, detail=None):
        self.total += 1
        if not condition:
            extra = ""
            if detail is not None:
                lines = detail if isinstance(detail, (list, tuple)) else [detail]
                extra = "\n      " + "\n      ".join(str(x) for x in lines)
            self.fails.append(f"{what}{extra}")
        return bool(condition)

    def done(self):
        for f in self.fails[:15]:
            print("  FALLO:", f)
        print(f"{self.title}: {self.total} comprobaciones, {len(self.fails)} fallos")
        sys.exit(1 if self.fails else 0)


def git(cwd, *args):
    return subprocess.run(["git", "-c", "user.name=pruebas", "-c", "user.email=pruebas@example.com",
                           "-c", "init.defaultBranch=main", "-c", "commit.gpgsign=false", "-C", cwd, *args],
                          check=True, capture_output=True, text=True).stdout


def new_repo(path, branch="main"):
    os.makedirs(path, exist_ok=True)
    git(path, "init", "-q", "-b", branch)
    return path
