"""Utilidades comunes de las pruebas del status line."""
import json, os, re, shutil, subprocess, sys, time, unicodedata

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


MARK = "# vigilante del status line"
LINE = {"type": "command", "command": "~/.claude/statusline.sh", "refreshInterval": 1}


class World:
    """Un equipo de mentira: su carpeta personal, su configuración de Claude Code, su copia
    externa y, si kit es verdadero, una copia de esta carpeta con historial propio.
    Las pruebas fijan World.base (su carpeta de trabajo) antes de crear ninguno."""
    base = None

    def __init__(self, name, kit=True, external=True):
        self.root = os.path.join(self.base, name)
        self.home = os.path.join(self.root, "home")
        self.kit = os.path.join(self.home, "personalProjects", "claude-statusline")
        self.cfg = os.path.join(self.home, ".claude")
        self.ext = os.path.join(self.root, "externa")
        os.makedirs(os.path.join(self.root, "run"))
        os.makedirs(self.home)
        if kit:
            shutil.copytree(KIT, self.kit, ignore=shutil.ignore_patterns(".git", ".estado", "__pycache__", "apartadas",
                                                                         "portable"))
            git(self.kit, "init", "-q", "-b", "main")
            git(self.kit, "add", "-A")
            git(self.kit, "commit", "-q", "-m", "inicio")
        self.env = {"PATH": os.environ["PATH"], "HOME": self.home, "XDG_RUNTIME_DIR": os.path.join(self.root, "run"),
                    "CLAUDE_CONFIG_DIR": self.cfg, "STATUSLINE_COPIA_EXTERNA": self.ext if external else "",
                    "STATUSLINE_VERSION_CLAUDE": "9.9.9", "LANG": "C.UTF-8", "GIT_CONFIG_NOSYSTEM": "1"}
        self.script, self.source = os.path.join(self.cfg, "statusline.sh"), os.path.join(self.kit, "statusline.sh")
        self.settings = os.path.join(self.cfg, "settings.json")

    def bash(self, path, *args, env=None):
        r = subprocess.run(["bash", path, *args], env={**self.env, **(env or {})}, capture_output=True, text=True,
                           stdin=subprocess.DEVNULL, timeout=180)
        return r.returncode, r.stdout, r.stderr

    def run(self, tool, *args, env=None, kit=None):
        return self.bash(os.path.join(kit or self.kit, tool), *args, env=env)

    def guard(self, **env):
        """Ejecuta el vigilante como lo hace Claude Code; devuelve (código, aviso, salida)."""
        code, out, err = self.run("vigilar.sh", env=env)
        message = ""
        if out.strip():
            try:
                message = json.loads(out)["systemMessage"]
            except (ValueError, KeyError, TypeError):
                message = f"SALIDA INESPERADA: {out!r}"
        return code, message, out + err

    def data(self):
        return json.load(open(self.settings, encoding="utf-8"))

    def write_settings(self, value):
        os.makedirs(self.cfg, exist_ok=True)
        with open(self.settings, "w", encoding="utf-8") as f:
            f.write(value if isinstance(value, str) else json.dumps(value, indent=2) + "\n")

    def guards(self):
        groups = self.data().get("hooks", {}).get("SessionStart", [])
        return [(g, h) for g in groups for h in g.get("hooks", []) if MARK in h.get("command", "")]

    def head(self):
        return git(self.kit, "rev-parse", "HEAD").strip()

    def commits(self):
        return int(git(self.kit, "rev-list", "--count", "HEAD"))

    def clean(self):
        return git(self.kit, "status", "--porcelain") == ""

    def aside(self, kind):
        folder = os.path.join(self.kit, "apartadas")
        return sorted(f for f in os.listdir(folder) if f.startswith(kind)) if os.path.isdir(folder) else []


def read(path):
    with open(path, "rb") as f:
        return f.read()


def same(a, b):
    return os.path.exists(a) and os.path.exists(b) and read(a) == read(b)


def append(path, text):
    with open(path, "a", encoding="utf-8") as f:
        f.write(text)


def wait_for(condition, seconds=15):
    end = time.time() + seconds
    while time.time() < end:
        if condition():
            return True
        time.sleep(0.2)
    return condition()
