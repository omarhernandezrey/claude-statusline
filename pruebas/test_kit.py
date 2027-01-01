#!/usr/bin/env python3
"""Pruebas de instalar.sh, respaldar.sh, verificar.sh y el vigilante.

Cada caso ocurre en un mundo aparte: una copia de esta carpeta con su propio historial, una
carpeta de configuración de Claude Code de mentira y otra para la copia externa. Nada de lo
que hay instalado de verdad se toca.

    python3 pruebas/test_kit.py"""
import json, os, shutil, subprocess, sys, time
from concurrent.futures import ThreadPoolExecutor

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from comun import KIT, Checks, git, workdir

W = workdir("kit")
C = Checks("carpeta y vigilante")
MARK = "# vigilante del status line"
LINE = {"type": "command", "command": "~/.claude/statusline.sh", "refreshInterval": 1}


class World:
    def __init__(self, name):
        self.root = os.path.join(W, name)
        self.home = os.path.join(self.root, "home")
        self.kit = os.path.join(self.home, "personalProjects", "claude-statusline")
        self.cfg = os.path.join(self.home, ".claude")
        self.ext = os.path.join(self.root, "externa")
        shutil.copytree(KIT, self.kit, ignore=shutil.ignore_patterns(".git", ".estado", "__pycache__", "apartadas"))
        git(self.kit, "init", "-q", "-b", "main")
        git(self.kit, "add", "-A")
        git(self.kit, "commit", "-q", "-m", "inicio")
        os.makedirs(os.path.join(self.root, "run"))
        self.env = {"PATH": os.environ["PATH"], "HOME": self.home, "XDG_RUNTIME_DIR": os.path.join(self.root, "run"),
                    "CLAUDE_CONFIG_DIR": self.cfg, "STATUSLINE_COPIA_EXTERNA": self.ext, "LANG": "C.UTF-8",
                    "GIT_CONFIG_NOSYSTEM": "1"}
        self.script, self.source = os.path.join(self.cfg, "statusline.sh"), os.path.join(self.kit, "statusline.sh")
        self.settings = os.path.join(self.cfg, "settings.json")

    def run(self, tool, *args, env=None, kit=None):
        r = subprocess.run(["bash", os.path.join(kit or self.kit, tool), *args], env={**self.env, **(env or {})},
                           capture_output=True, text=True, stdin=subprocess.DEVNULL, timeout=120)
        return r.returncode, r.stdout, r.stderr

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


def fresh_install():
    w = World("instalacion-nueva")
    code, out, err = w.run("instalar.sh")
    C.ok(code == 0 and "Todo en orden." in out, "instalación nueva: termina bien", out + err)
    C.ok(same(w.script, w.source) and os.access(w.script, os.X_OK), "instalación nueva: script copiado y ejecutable")
    C.ok(w.data().get("statusLine") == LINE, "instalación nueva: clave statusLine", w.data())
    found = w.guards()
    C.ok(len(found) == 1 and found[0][0].get("matcher") == "startup|resume" and "vigilar.sh" in found[0][1]["command"]
         and found[0][1]["command"].startswith('k="$HOME/personalProjects/claude-statusline/vigilar.sh"'),
         "instalación nueva: vigilante registrado", w.data())
    C.ok(not [f for f in os.listdir(w.cfg) if "respaldo" in f or "previo" in f], "instalación nueva: sin copias de sobra",
         os.listdir(w.cfg))
    C.ok(same(os.path.join(w.ext, "statusline.sh"), w.source) and os.path.exists(os.path.join(w.ext, "instalar.sh")),
         "copia externa: archivos sueltos")
    bundle = subprocess.run(["git", "-C", w.kit, "bundle", "verify", os.path.join(w.ext, "claude-statusline.bundle")],
                            capture_output=True, text=True)
    C.ok(bundle.returncode == 0, "copia externa: el historial en un archivo es válido", bundle.stderr)
    C.ok(w.clean(), "instalación nueva: la carpeta queda sin cambios pendientes", git(w.kit, "status", "--porcelain"))
    before, listing, commits = read(w.settings), sorted(os.listdir(w.cfg)), w.commits()
    code, out, err = w.run("instalar.sh")
    C.ok(code == 0 and read(w.settings) == before and sorted(os.listdir(w.cfg)) == listing and w.commits() == commits
         and "ya estaba instalado" in out and "ya estaba al día" in out, "instalar dos veces no cambia nada", out + err)
    code, out, err = w.run("verificar.sh")
    C.ok(code == 0 and "[FALLA]" not in out and "[AVISO]" not in out and out.count("[ OK  ]") >= 7,
         "verificar: todo en orden tras instalar", out + err)

    # La orden del hook, tal como la ejecuta Claude Code
    command = w.guards()[0][1]["command"]
    stamp = os.path.join(w.kit, ".estado", "ultima-vigilancia")
    C.ok(not os.path.exists(stamp), "hook: el vigilante todavía no se ha ejecutado")
    r = subprocess.run(["sh", "-c", command], env=w.env, capture_output=True, text=True, input="{}")
    C.ok(r.returncode == 0 and r.stdout == "" and r.stderr == "" and os.path.exists(stamp)
         and abs(int(open(stamp).read()) - time.time()) < 30,
         "hook: ejecuta el vigilante sin decir nada", (r.returncode, r.stdout, r.stderr))
    r = subprocess.run(["sh", "-c", command], env={**w.env, "HOME": os.path.join(w.root, "otra-casa")},
                       capture_output=True, text=True, input="{}")
    C.ok(r.returncode == 0 and r.stdout == "" and r.stderr == "", "hook: si la carpeta ya no existe, no hace nada ni falla",
         (r.returncode, r.stdout, r.stderr))
    times = []
    for _ in range(5):
        start = time.time()
        code, message, noise = w.guard()
        times.append(time.time() - start)
        C.ok(code == 0 and not message and not noise, "vigilante: en silencio cuando todo coincide", noise)
    C.ok(sorted(times)[2] < 0.4, "vigilante: rápido cuando no hay nada que hacer", [round(t, 3) for t in times])


def keeps_other_settings():
    w = World("ajustes-existentes")
    original = {"model": "fable", "permissions": {"allow": ["Bash(git *)"], "deny": []}, "env": {"X": "1"},
                "hooks": {"PreToolUse": [{"matcher": "Bash", "hooks": [{"type": "command", "command": "echo hola"}]}],
                          "SessionStart": [{"hooks": [{"type": "command", "command": "echo otro"}]}]},
                "statusLine": {"type": "command", "command": "otra-cosa.sh", "padding": 2}, "zeta": [1, 2, {"a": None}]}
    w.write_settings(original)
    raw = read(w.settings)
    os.chmod(w.settings, 0o600)
    with open(w.script, "w") as f:
        f.write("#!/bin/sh\necho version desconocida\n")
    unknown = read(w.script)
    code, out, err = w.run("instalar.sh")
    now = w.data()
    C.ok(code == 0, "ajustes existentes: instala", out + err)
    C.ok(list(now) == list(original), "ajustes existentes: mismas claves y en el mismo orden", list(now))
    C.ok(all(now[k] == original[k] for k in ("model", "permissions", "env", "zeta")) and
         now["hooks"]["PreToolUse"] == original["hooks"]["PreToolUse"] and
         now["hooks"]["SessionStart"][0] == original["hooks"]["SessionStart"][0],
         "ajustes existentes: no toca ninguna otra clave ni los hooks ajenos", now)
    C.ok(now["statusLine"] == LINE and len(w.guards()) == 1 and len(now["hooks"]["SessionStart"]) == 2,
         "ajustes existentes: statusLine y vigilante añadidos", now)
    backups = [f for f in os.listdir(w.cfg) if f.startswith("settings.json.respaldo-")]
    C.ok(len(backups) == 1 and read(os.path.join(w.cfg, backups[0])) == raw, "ajustes existentes: copia del archivo anterior",
         backups)
    C.ok(os.stat(w.settings).st_mode & 0o777 == 0o600, "ajustes existentes: conserva los permisos del archivo")
    saved = w.aside("reemplazada")
    C.ok(len(saved) == 1 and read(os.path.join(w.kit, "apartadas", saved[0])) == unknown and w.clean(),
         "la versión desconocida que había se guarda aparte y queda en el historial", saved)
    code, out, err = w.run("instalar.sh", "--quitar-vigilante")
    now = w.data()
    C.ok(code == 0 and not w.guards() and now["hooks"]["SessionStart"] == original["hooks"]["SessionStart"]
         and now["hooks"]["PreToolUse"] == original["hooks"]["PreToolUse"] and now["statusLine"] == LINE,
         "quitar el vigilante deja lo demás como estaba", now)
    code, out, err = w.run("instalar.sh", "--sin-vigilante")
    C.ok(code == 0 and not w.guards() and "[AVISO] el vigilante no está registrado" in out, "instalar sin vigilante", out + err)
    code, out, err = w.run("instalar.sh")
    code, out, err = w.run("instalar.sh")
    C.ok(len(w.guards()) == 1 and len(w.data()["hooks"]["SessionStart"]) == 2, "el vigilante no se duplica", w.data())
    # Cambiar un valor de statusLine a mano se respeta y se guarda
    now = w.data()
    now["statusLine"]["refreshInterval"] = 5
    w.write_settings(now)
    code, out, err = w.run("respaldar.sh")
    block = json.load(open(os.path.join(w.kit, "ajustes", "statusLine.json")))
    C.ok(block.get("refreshInterval") == 5 and w.clean(), "un cambio en statusLine se guarda en el respaldo", out + err)
    code, out, err = w.run("instalar.sh")
    C.ok(w.data()["statusLine"]["refreshInterval"] == 5, "y reinstalar lo conserva", w.data()["statusLine"])


def refuses_bad_input():
    for name, content in (("json-roto", '{"model": '), ("json-lista", "[1, 2]"), ("json-vacio", "")):
        w = World(name)
        w.write_settings(content)
        code, out, err = w.run("instalar.sh")
        C.ok(code != 0 and read(w.settings).decode() == content and not os.path.exists(w.script),
             f"settings.json ilegible ({name}): no toca nada", out + err)
        code, message, noise = w.guard()
        C.ok(code == 0, f"vigilante con settings.json ilegible ({name}): no falla", noise)
    w = World("script-roto")
    with open(w.source, "w") as f:
        f.write("#!/bin/sh\nexit 1\n")
    code, out, err = w.run("instalar.sh")
    C.ok(code != 0 and not os.path.exists(w.script) and not os.path.exists(w.settings),
         "si el script de la carpeta no funciona, no se instala nada", out + err)


def guard_adopts_and_protects():
    w = World("vigilante")
    w.run("instalar.sh")
    good = read(w.source)
    commits = w.commits()
    # 1. Lo instalado cambia y funciona: pasa al respaldo
    append(w.script, "# un retoque hecho directamente en el archivo instalado\n")
    code, message, noise = w.guard()
    C.ok(code == 0 and "guardé en el respaldo la nueva versión instalada" in message, "cambio instalado: avisa", noise)
    C.ok(same(w.script, w.source) and w.commits() == commits + 1 and w.clean(), "cambio instalado: queda en el historial")
    C.ok(wait_for(lambda: same(os.path.join(w.ext, "statusline.sh"), w.source)), "cambio instalado: llega a la copia externa")
    C.ok(w.guard()[1] == "", "cambio instalado: la segunda vez ya no dice nada")
    C.ok(good in subprocess.run(["git", "-C", w.kit, "show", "HEAD~1:statusline.sh"], capture_output=True).stdout,
         "la versión anterior sigue en el historial")
    adopted = read(w.source)
    # 2. Lo instalado se rompe: se guarda aparte y el respaldo conserva la última buena
    with open(w.script, "w") as f:
        f.write("#!/bin/sh\nexit 3\n")
    code, message, noise = w.guard()
    C.ok(code == 0 and "no funciona" in message and read(w.source) == adopted, "versión rota: no entra en el respaldo", noise)
    saved = w.aside("no-funciona")
    C.ok(len(saved) == 1 and read(os.path.join(w.kit, "apartadas", saved[0])) == b"#!/bin/sh\nexit 3\n" and w.clean(),
         "versión rota: guardada aparte", saved)
    C.ok(w.guard()[1] == "" and len(w.aside("no-funciona")) == 1, "versión rota: no se repite el aviso ni la copia")
    code, out, err = w.run("verificar.sh")
    C.ok(code == 1 and "[FALLA] el script instalado no pasa la prueba rápida" in out, "verificar detecta el script roto", out)
    code, out, err = w.run("instalar.sh")
    C.ok(code == 0 and read(w.script) == adopted, "instalar devuelve la última versión buena", out + err)
    # 3. Cambia solo la carpeta (trabajo sin instalar): no se toca nada
    append(w.source, "# cambio en la carpeta, todavía sin instalar\n")
    edited, commits = read(w.source), w.commits()
    code, message, noise = w.guard()
    C.ok(code == 0 and "cambios sin instalar" in message and read(w.source) == edited and read(w.script) == adopted
         and w.commits() == commits, "cambio sin instalar: el vigilante no pisa ni registra nada", noise)
    # 4. Cambian los dos por separado: lo instalado se guarda aparte y nada se pisa
    append(w.script, "# y otro cambio distinto en lo instalado\n")
    installed = read(w.script)
    code, message, noise = w.guard()
    saved = w.aside("divergente")
    C.ok(code == 0 and "cambiaron por separado" in message and read(w.source) == edited and read(w.script) == installed
         and len(saved) == 1 and read(os.path.join(w.kit, "apartadas", saved[0])) == installed,
         "cambios por separado: se guarda aparte lo instalado sin pisar nada", noise)
    code, out, err = w.run("instalar.sh")
    C.ok(code == 0 and read(w.script) == edited and w.clean(), "instalar aplica la versión de la carpeta y la registra", out + err)
    # 5. Pierde el permiso de ejecución
    os.chmod(w.script, 0o644)
    code, message, noise = w.guard()
    C.ok("permiso de ejecución" in message and os.access(w.script, os.X_OK), "permiso perdido: se repone", noise)
    # 6. Una versión registrada a mano (sin pasar por respaldar): el vigilante lleva la copia externa al día
    append(os.path.join(w.kit, "LEEME.md"), "\nUna línea más.\n")
    git(w.kit, "commit", "-q", "-am", "cambio a mano")
    head = git(w.kit, "rev-parse", "HEAD").strip()
    code, message, noise = w.guard()
    stamp = os.path.join(w.kit, ".estado", "copia-externa-version")
    C.ok(code == 0 and not message and wait_for(lambda: open(stamp).read().strip() == head
                                                 and same(os.path.join(w.ext, "LEEME.md"), os.path.join(w.kit, "LEEME.md"))),
         "versión registrada a mano: el vigilante actualiza la copia externa", noise)
    # 7. Un archivo suelto en la carpeta: a mano se registra, el vigilante lo deja
    append(os.path.join(w.kit, "notas.txt"), "apunte\n")
    w.guard()
    C.ok(not w.clean(), "el vigilante no registra archivos que no tocó")
    code, out, err = w.run("respaldar.sh")
    C.ok(code == 0 and w.clean() and "nueva versión registrada" in out, "respaldar a mano registra todo", out + err)


def guard_restores_missing():
    w = World("falta-el-script")
    w.run("instalar.sh")
    for name, make in (("ausente", None), ("vacio", "")):
        cfg = os.path.join(w.root, f"config-{name}")
        os.makedirs(cfg)
        shutil.copy(w.settings, os.path.join(cfg, "settings.json"))
        script = os.path.join(cfg, "statusline.sh")
        if make is not None:
            open(script, "w").close()
        code, message, noise = w.guard(CLAUDE_CONFIG_DIR=cfg)
        C.ok(code == 0 and "lo restauré" in message and same(script, w.source) and os.access(script, os.X_OK),
             f"script {name}: el vigilante lo restaura", noise)
    cfg = os.path.join(w.root, "config-sin-carpeta")
    code, message, noise = w.guard(CLAUDE_CONFIG_DIR=cfg)
    C.ok(code == 0 and "no pude restaurarlo" in message, "sin carpeta de configuración: avisa y no falla", noise)
    # La clave statusLine desaparece: avisa una vez, y otra si vuelve a pasar
    w.write_settings({"model": "x"})
    code, message, noise = w.guard()
    C.ok("ya no tiene la clave statusLine" in message and "instalar.sh" in message, "clave perdida: avisa", noise)
    C.ok(w.guard()[1] == "", "clave perdida: no repite el aviso")
    C.ok(w.data() == {"model": "x"}, "clave perdida: el vigilante no cambia settings.json por su cuenta")
    code, out, err = w.run("verificar.sh")
    C.ok(code == 1 and "[FALLA] settings.json: falta la clave statusLine" in out, "verificar detecta la clave perdida", out)
    w.run("instalar.sh")
    C.ok(w.data()["model"] == "x" and w.data()["statusLine"] == LINE and w.guard()[1] == "", "instalar la recupera")
    w.write_settings({"model": "x"})
    C.ok("ya no tiene la clave statusLine" in w.guard()[1], "clave perdida otra vez: vuelve a avisar")
    # La clave pasa a ejecutar otro programa, o cambia de valores: avisa una vez y no toca nada
    other = {"model": "x", "statusLine": {"type": "command", "command": "otro-programa.sh"}}
    w.write_settings(other)
    C.ok("otro programa" in w.guard()[1] and w.guard()[1] == "" and w.data() == other, "statusLine con otro programa: avisa una vez")
    code, out, err = w.run("verificar.sh")
    C.ok(code == 1 and "[FALLA] settings.json: statusLine ejecuta otro programa" in out, "verificar detecta el otro programa", out)
    changed = {"model": "x", "statusLine": dict(LINE, refreshInterval=3)}
    w.write_settings(changed)
    commits = w.commits()
    C.ok("valores distintos" in w.guard()[1] and w.guard()[1] == "" and w.data() == changed and w.commits() == commits
         and w.clean(), "statusLine con otros valores: avisa una vez y no guarda ni cambia nada")
    code, out, err = w.run("verificar.sh")
    C.ok(code == 0 and "[AVISO] settings.json: statusLine ejecuta el script con valores distintos" in out,
         "verificar avisa de los valores distintos", out)
    code, out, err = w.run("instalar.sh")
    C.ok(code == 0 and w.data()["statusLine"] == LINE and w.data()["model"] == "x", "instalar vuelve a los valores guardados", out + err)


def restores_from_external_copy():
    w = World("desastre")
    w.run("instalar.sh")
    append(w.script, "# una versión posterior\n")
    w.guard()
    C.ok(wait_for(lambda: same(os.path.join(w.ext, "statusline.sh"), w.script)), "la copia externa sigue a los cambios")
    time.sleep(0.5)
    # Se pierde todo Ubuntu: casa nueva, sin carpeta ni configuración; solo queda la copia externa
    home = os.path.join(w.root, "casa-nueva")
    os.makedirs(home)
    env = {"HOME": home, "CLAUDE_CONFIG_DIR": os.path.join(home, ".claude"), "XDG_RUNTIME_DIR": os.path.join(w.root, "run")}
    code, out, err = w.run("instalar.sh", env=env, kit=w.ext)
    kit = os.path.join(home, "personalProjects", "claude-statusline")
    installed = os.path.join(home, ".claude", "statusline.sh")
    C.ok(code == 0 and "Carpeta recuperada" in out and "Todo en orden." in out, "desastre: un solo comando lo recupera todo", out + err)
    C.ok(same(installed, w.script) and os.access(installed, os.X_OK), "desastre: vuelve la última versión instalada")
    C.ok(int(git(kit, "rev-list", "--count", "HEAD")) == w.commits(), "desastre: vuelve el historial completo")
    settings = json.load(open(os.path.join(home, ".claude", "settings.json")))
    C.ok(settings["statusLine"] == LINE and MARK in json.dumps(settings), "desastre: vuelven statusLine y el vigilante", settings)
    # Con la carpeta ya presente, la copia externa instala sin registrar el vigilante
    home2 = os.path.join(w.root, "casa-con-carpeta")
    os.makedirs(os.path.join(home2, "personalProjects", "claude-statusline"))
    env = {"HOME": home2, "CLAUDE_CONFIG_DIR": os.path.join(home2, ".claude"), "XDG_RUNTIME_DIR": os.path.join(w.root, "run")}
    code, out, err = w.run("instalar.sh", env=env, kit=w.ext)
    settings = json.load(open(os.path.join(home2, ".claude", "settings.json")))
    C.ok(code == 0 and "copia sin historial" in out and settings["statusLine"] == LINE and "hooks" not in settings,
         "copia suelta: instala el script sin vigilante", out + err)
    C.ok("copia suelta, sin historial" in out and "vigilante no está registrado" not in out
         and "vigilante registrado" not in out, "copia suelta: la comprobación lo explica sin pedir el vigilante", out)
    C.ok(not os.path.exists(os.path.join(w.ext, ".estado")) and not os.path.exists(os.path.join(w.ext, "apartadas")),
         "copia suelta: instalar desde ella no escribe nada dentro", os.listdir(w.ext))
    # Si en el destino hay una versión desconocida, se guarda junto a ella antes de reemplazarla
    home3 = os.path.join(w.root, "casa-con-otra-version")
    os.makedirs(os.path.join(home3, "personalProjects", "claude-statusline"))
    os.makedirs(os.path.join(home3, ".claude"))
    with open(os.path.join(home3, ".claude", "statusline.sh"), "w") as f:
        f.write("#!/bin/sh\necho otra version\n")
    env = {"HOME": home3, "CLAUDE_CONFIG_DIR": os.path.join(home3, ".claude"), "XDG_RUNTIME_DIR": os.path.join(w.root, "run")}
    code, out, err = w.run("instalar.sh", env=env, kit=w.ext)
    kept = [f for f in os.listdir(os.path.join(home3, ".claude")) if f.startswith("statusline.sh.reemplazado-")]
    C.ok(code == 0 and len(kept) == 1 and read(os.path.join(home3, ".claude", kept[0])) == b"#!/bin/sh\necho otra version\n"
         and same(os.path.join(home3, ".claude", "statusline.sh"), w.script),
         "copia suelta: guarda la versión que reemplaza junto a la instalada", out + err)


def without_baseline():
    """Carpeta recién recuperada, sin apuntes: no se adopta nada a ciegas."""
    w = World("sin-apuntes")
    old = read(w.source)
    append(w.source, "# versión nueva de la carpeta\n")
    git(w.kit, "commit", "-q", "-am", "versión nueva")
    new = read(w.source)
    os.makedirs(w.cfg)
    with open(w.script, "wb") as f:  # lo instalado es una versión antigua, que ya está en el historial
        f.write(old)
    os.chmod(w.script, 0o755)
    code, message, noise = w.guard()
    C.ok(code == 0 and "cambios sin instalar" in message and read(w.source) == new and read(w.script) == old
         and not w.aside("") and w.clean(), "sin apuntes: una versión antigua instalada no pisa la de la carpeta", noise)
    w2 = World("sin-apuntes-desconocida")
    new = read(w2.source)
    os.makedirs(w2.cfg)
    shutil.copy(w2.source, w2.script)
    append(w2.script, "# versión que la carpeta no conoce\n")
    unknown = read(w2.script)
    code, message, noise = w2.guard()
    saved = w2.aside("divergente")
    C.ok(code == 0 and "cambiaron por separado" in message and read(w2.source) == new and read(w2.script) == unknown
         and len(saved) == 1 and read(os.path.join(w2.kit, "apartadas", saved[0])) == unknown,
         "sin apuntes: una versión desconocida se guarda aparte y no pisa nada", noise)
    code, out, err = w2.run("instalar.sh")
    C.ok(code == 0 and read(w2.script) == new and w2.clean(), "sin apuntes: instalar deja la versión de la carpeta", out + err)


def no_external_copy():
    w = World("sin-copia-externa")
    code, out, err = w.run("instalar.sh", env={"STATUSLINE_COPIA_EXTERNA": ""})
    C.ok(code == 0 and "no hay dónde hacerla" in out and not os.path.exists(w.ext), "sin copia externa: instala igual y avisa",
         out + err)
    blocked = os.path.join(w.root, "archivo")
    open(blocked, "w").close()
    code, out, err = w.run("respaldar.sh", env={"STATUSLINE_COPIA_EXTERNA": os.path.join(blocked, "dentro")})
    C.ok(code == 0 and "no pude actualizar la copia externa" in out, "copia externa imposible: lo dice y no falla", out + err)


cases = (fresh_install, keeps_other_settings, refuses_bad_input, guard_adopts_and_protects, guard_restores_missing,
         restores_from_external_copy, without_baseline, no_external_copy)
with ThreadPoolExecutor(len(cases)) as pool:
    for case, future in [(case, pool.submit(case)) for case in cases]:
        try:
            future.result()
        except Exception as error:
            import traceback
            C.ok(False, f"{case.__name__} se interrumpió: {error!r}", traceback.format_exc().splitlines()[-6:])
C.done()
