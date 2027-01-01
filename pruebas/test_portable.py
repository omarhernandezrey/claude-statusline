#!/usr/bin/env python3
"""Pruebas de portar.sh, del instalador portátil, de actualizar.sh y de la copia remota.

Cada caso usa equipos de mentira (carpetas personales aparte): uno de origen, donde se
prepara el archivo, y otros de destino, donde se instala. El repositorio remoto es una
carpeta local. Nada de lo instalado de verdad se toca ni se usa la red.

    python3 pruebas/test_portable.py"""
import hashlib, os, shutil, subprocess, sys, time
from concurrent.futures import ThreadPoolExecutor

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from comun import LINE, Checks, World, append, git, read, same, wait_for, workdir

W = workdir("portable")
C = Checks("archivo portátil y copia remota")
World.base = W
NAME = "claude-statusline-portable.sh"


def sha(path):
    return hashlib.sha256(read(path)).hexdigest()


def build(world, label):
    """Ejecuta portar.sh y aparta el resultado para que otra ejecución no lo pise."""
    code, out, err = world.run("portar.sh")
    assert code == 0, out + err
    folder = os.path.join(world.root, f"portable-{label}")
    shutil.copytree(os.path.join(world.kit, "portable"), folder)
    return os.path.join(folder, NAME), os.path.join(folder, "PROMPT.md"), out


def target(name):
    """Un equipo de destino: sin carpeta, sin configuración y sin copia externa."""
    return World(name, kit=False, external=False)


def listing(path):
    return sorted(os.listdir(path)) if os.path.isdir(path) else []


def new_version(world, note):
    """Una versión nueva del script en ese equipo, instalada y registrada."""
    append(world.source, f"# {note}\n")
    code, out, err = world.run("instalar.sh")
    assert code == 0, out + err


def preparing():
    a = World("origen")
    a.run("instalar.sh")
    append(os.path.join(a.kit, "LEEME.md"), "\nsin registrar\n")
    code, out, err = a.run("portar.sh")
    C.ok(code != 0 and "cambios sin registrar" in err and not os.path.exists(os.path.join(a.kit, "portable")),
         "portar: no prepara nada si hay cambios sin registrar", out + err)
    a.run("respaldar.sh")
    installer, prompt, out = build(a, "1")
    text, guide = read(installer).decode(), read(prompt).decode()
    C.ok(a.clean(), "portar: no deja cambios pendientes en la carpeta (portable/ no va al historial)")
    C.ok(same(installer, os.path.join(a.ext, "portable", NAME)) and same(prompt, os.path.join(a.ext, "portable", "PROMPT.md"))
         and "Copia:" in out, "portar: copia los dos archivos a la copia externa", out)
    C.ok(sha(installer) in guide and hashlib.sha256(read(a.source)).hexdigest() in guide and a.head()[:7] in guide,
         "prompt: lleva la huella del archivo, la del script y la versión")
    C.ok("{{" not in guide and "<!--" not in guide and "@VERSION@" not in text and "@PROMPT@" not in text
         and "9.9.9" in guide, "portar: no queda nada sin rellenar", guide[:300])
    C.ok("Vía A" not in guide and "sin él no sigas" in guide and "No descargues nada de internet para esto ni subas nada a ningún servicio." in guide,
         "prompt sin repositorio remoto: una sola vía")
    C.ok(text.splitlines().count("__CARGA__") == 1 and "\r" not in text and os.access(installer, os.X_OK),
         "instalador: una sola marca de carga, sin retornos de carro y ejecutable")
    b = target("solo-mirar")
    code, out, err = b.bash(installer, "--prompt")
    C.ok(code == 0 and out.startswith("Instala en este equipo mi status line") and "{{" not in out and "<!--" not in out
         and "Es el mismo archivo que ha impreso estas instrucciones" in out and "sha256sum` del archivo debe dar" not in out,
         "instalador --prompt: imprime las instrucciones", out[:300] + err)
    code, out, err = b.bash(installer, "--help")
    C.ok(code == 0 and "--verificar" in out and "--extraer" in out and "set -euo" not in out, "instalador --help", out + err)
    code, out, err = b.bash(installer, "--verificar")
    C.ok(code == 0 and "está entero" in out and "No se ha instalado nada" in out and listing(b.home) == [],
         "instalador --verificar: comprueba y no instala nada", out + err + str(listing(b.home)))
    aside = os.path.join(b.root, "mirar")
    code, out, err = b.bash(installer, "--extraer", aside)
    C.ok(code == 0 and same(os.path.join(aside, "statusline.sh"), a.source) and listing(b.home) == []
         and git(aside, "rev-parse", "HEAD").strip() == a.head() and git(aside, "remote") == "",
         "instalador --extraer: deja el contenido aparte sin instalar", out + err)
    code, out, err = b.bash(installer, "--extraer", aside)
    C.ok(code != 0 and "ya existe" in err, "instalador --extraer: no pisa una carpeta que ya existe", out + err)
    return a, installer


def installing(a, installer):
    b = target("destino")
    code, out, err = b.bash(installer)
    C.ok(code == 0 and "Carpeta creada" in out and "Todo en orden." in out, "instalación en un equipo nuevo", out + err)
    C.ok(same(b.script, a.source) and os.access(b.script, os.X_OK), "equipo nuevo: el mismo script, byte a byte")
    C.ok(b.data().get("statusLine") == LINE and len(b.guards()) == 1 and list(b.data()) == ["statusLine", "hooks"],
         "equipo nuevo: statusLine y vigilante en settings.json", b.data() if os.path.exists(b.settings) else None)
    C.ok(b.head() == a.head() and b.commits() == a.commits() and b.clean() and git(b.kit, "remote") == "",
         "equipo nuevo: la carpeta llega con el mismo historial y sin remotos")
    C.ok("[AVISO] copia externa: no hay dónde hacerla" in out and "[FALLA]" not in out, "equipo nuevo: solo avisa de la copia externa", out)
    code, message, noise = b.guard()
    C.ok(code == 0 and not message and not noise, "equipo nuevo: el vigilante funciona y calla", noise)
    before, commits = read(b.settings), b.commits()
    code, out, err = b.bash(installer)
    C.ok(code == 0 and "ya tiene esa versión" in out and "Todo en orden." in out and read(b.settings) == before
         and b.commits() == commits, "repetir la instalación no cambia nada", out + err)

    # Un destino con configuración propia y otro status line: se conserva todo lo ajeno
    c = target("destino-con-cosas")
    c.write_settings({"model": "opus", "statusLine": {"type": "command", "command": "otro.sh"}, "env": {"A": "1"}})
    with open(c.script, "w") as f:
        f.write("#!/bin/sh\necho el de antes\n")
    code, out, err = c.bash(installer)
    kept = c.aside("reemplazada")
    C.ok(code == 0 and c.data()["model"] == "opus" and c.data()["env"] == {"A": "1"} and c.data()["statusLine"] == LINE
         and len(kept) == 1 and read(os.path.join(c.kit, "apartadas", kept[0])) == b"#!/bin/sh\necho el de antes\n"
         and len([f for f in os.listdir(c.cfg) if f.startswith("settings.json.respaldo-")]) == 1,
         "destino con otro status line: lo guarda aparte y conserva las demás claves", out + err)

    # Otra ruta para la carpeta
    d = target("otra-ruta")
    place = os.path.join(d.home, "cosas", "mi-statusline")
    code, out, err = d.bash(installer, env={"STATUSLINE_CARPETA": place})
    C.ok(code == 0 and os.path.exists(os.path.join(place, "instalar.sh")) and not os.path.exists(d.kit)
         and place in d.guards()[0][1]["command"].replace("$HOME", d.home), "STATUSLINE_CARPETA: instala en otra ruta",
         out + err)
    return b


def updating(a, first, b):
    # En el destino se hace algo propio; en el origen sale una versión nueva
    append(os.path.join(b.kit, "notas-de-este-equipo.txt"), "algo local\n")
    b.run("respaldar.sh")
    local = b.head()
    conflict, dirty = target("choque"), target("a-medias")
    for world in (conflict, dirty):
        world.bash(first)
    new_version(a, "versión nueva del origen")
    second, _, _ = build(a, "2")

    code, out, err = b.bash(second)
    log = git(b.kit, "log", "--format=%H")
    C.ok(code == 0 and "Carpeta actualizada" in out and "Todo en orden." in out, "actualización: trae la versión nueva", out + err)
    C.ok(same(b.script, a.source) and a.head() in log and local in log and b.clean()
         and os.path.exists(os.path.join(b.kit, "notas-de-este-equipo.txt")),
         "actualización: instala lo nuevo y conserva lo hecho en el destino")
    code, out, err = b.bash(first)
    C.ok(code == 0 and "ya tiene esa versión" in out and same(b.script, a.source), "un archivo antiguo no hace retroceder", out + err)

    # Los dos equipos cambiaron las mismas líneas
    new_version(conflict, "cambio hecho en el destino")
    head, installed = conflict.head(), read(conflict.script)
    code, out, err = conflict.bash(second)
    C.ok(code != 0 and "tocan las mismas líneas" in err and conflict.head() == head and conflict.clean()
         and read(conflict.script) == installed, "choque: se detiene y lo deja todo como estaba", out + err)

    # Cambios sin registrar en el destino
    append(os.path.join(dirty.kit, "LEEME.md"), "\na medias\n")
    head = dirty.head()
    code, out, err = dirty.bash(second)
    C.ok(code != 0 and "cambios sin registrar" in err and dirty.head() == head and "a medias" in read(os.path.join(dirty.kit, "LEEME.md")).decode(),
         "destino con cambios sin registrar: no mezcla nada", out + err)
    return second


def refusing(a, installer):
    # La ruta existe y no es la carpeta del status line
    plain = target("carpeta-ajena")
    os.makedirs(plain.kit)
    append(os.path.join(plain.kit, "mis-cosas.txt"), "no tocar\n")
    code, out, err = plain.bash(installer)
    C.ok(code != 0 and "no es la carpeta de este status line" in err and listing(plain.kit) == ["mis-cosas.txt"]
         and not os.path.exists(plain.cfg), "carpeta ajena en esa ruta: no la toca", out + err)
    # Mismos archivos, otro historial
    other = target("otro-historial")
    shutil.copytree(a.kit, other.kit, ignore=shutil.ignore_patterns(".git", ".estado", "portable", "__pycache__"))
    git(other.kit, "init", "-q", "-b", "main")
    git(other.kit, "add", "-A")
    git(other.kit, "commit", "-q", "-m", "otro comienzo")
    head = other.head()
    code, out, err = other.bash(installer)
    C.ok(code != 0 and "otro historial" in err and other.head() == head and not os.path.exists(other.cfg),
         "otro historial: no mezcla ni instala", out + err)
    # Archivo dañado por el camino
    text = read(installer).decode()
    logic, payload = text.split("\n__CARGA__\n")
    spot = len(payload) // 2
    broken = os.path.join(W, "roto.sh")
    with open(broken, "w") as f:
        f.write(logic + "\n__CARGA__\n" + payload[:spot] + ("A" if payload[spot] != "A" else "B") + payload[spot + 1:])
    bad = target("archivo-roto")
    code, out, err = bad.bash(broken, "--verificar")
    C.ok(code != 0 and ("alterado" in err or "no pude leer" in err), "archivo dañado: --verificar lo detecta", out + err)
    code, out, err = bad.bash(broken)
    C.ok(code != 0 and listing(bad.home) == [], "archivo dañado: no instala nada", out + err + str(listing(bad.home)))
    # Saltos de línea de Windows
    windows = os.path.join(W, "crlf.sh")
    with open(windows, "wb") as f:
        f.write(read(installer).replace(b"\n", b"\r\n"))
    for args in ((), ("--verificar",)):
        code, out, err = bad.bash(windows, *args)
        C.ok(code == 1 and "saltos de línea" in err and listing(bad.home) == [],
             f"saltos de línea de Windows {args}: lo dice y no hace nada", out + err + str(listing(bad.home)))
    # Equipo sin git: todos los programas menos git
    tools = os.path.join(W, "sin-git")
    os.makedirs(tools)
    for folder in ("/usr/bin", "/bin"):
        for name in os.listdir(folder):
            if not name.startswith("git") and not os.path.lexists(os.path.join(tools, name)):
                os.symlink(os.path.join(folder, name), os.path.join(tools, name))
    bare = target("sin-git")
    code, out, err = bare.bash(installer, env={"PATH": tools})
    C.ok(code != 0 and "falta «git»" in err and listing(bare.home) == [], "equipo sin git: lo dice y no instala nada", out + err)
    code, out, err = bare.bash(installer, "--verificar", env={"PATH": tools})
    C.ok(code == 0 and "está entero" in out, "equipo sin git: --verificar sigue funcionando", out + err)


def remote_copy():
    origin = os.path.join(W, "remoto.git")
    subprocess.run(["git", "init", "-q", "--bare", "-b", "main", origin], check=True)
    tip = lambda: subprocess.run(["git", "-C", origin, "rev-parse", "-q", "--verify", "refs/heads/main"],
                                 capture_output=True, text=True).stdout.strip()
    a = World("con-remoto")
    a.run("instalar.sh")
    code, out, err = a.run("verificar.sh")
    C.ok("copia remota" not in out, "sin repositorio remoto: la comprobación no lo menciona", out)
    git(a.kit, "remote", "add", "origin", origin)
    code, out, err = a.run("verificar.sh")
    C.ok(code == 0 and "[AVISO] la copia remota no está al día" in out, "remoto recién añadido: verificar avisa", out + err)
    code, out, err = a.run("respaldar.sh")
    C.ok(code == 0 and "Copia remota: actualizada" in out and tip() == a.head(), "respaldar sube la carpeta al remoto", out + err)
    code, out, err = a.run("respaldar.sh")
    C.ok("Copia remota: al día" in out, "respaldar: remoto al día", out + err)
    code, out, err = a.run("verificar.sh")
    C.ok(code == 0 and "[ OK  ] copia remota al día" in out, "verificar: remoto al día", out + err)
    code, out, err = a.run("respaldar.sh", env={"STATUSLINE_SIN_REMOTO": "1"})
    C.ok("Copia remota" not in out, "STATUSLINE_SIN_REMOTO: como si no hubiera remoto", out + err)
    _, prompt, _ = build(a, "remoto")
    guide = read(prompt).decode()
    C.ok("Vía A" in guide and origin in guide and "Vía B" in guide and "salvo usar mi repositorio privado de la vía A." in guide
         and "{{" not in guide and "<!--" not in guide, "prompt con repositorio remoto: ofrece las dos vías")

    # Una versión nueva instalada sube sola
    new_version(a, "otra versión")
    C.ok(tip() == a.head(), "instalar una versión nueva la sube al remoto")
    # Una versión registrada a mano la sube el vigilante en segundo plano
    append(os.path.join(a.kit, "LEEME.md"), "\nuna línea\n")
    git(a.kit, "commit", "-q", "-am", "a mano")
    code, message, noise = a.guard()
    C.ok(code == 0 and not message and wait_for(lambda: tip() == a.head()), "el vigilante sube al remoto en segundo plano", noise)
    wait_for(lambda: same(os.path.join(a.ext, "LEEME.md"), os.path.join(a.kit, "LEEME.md")))

    # El otro equipo sube algo: este no lo pisa, avisa y actualizar.sh lo trae
    b = target("segundo-equipo")
    subprocess.run(["git", "clone", "-q", origin, b.kit], check=True, env={**b.env})
    code, out, err = b.run("instalar.sh")
    C.ok(code == 0 and same(b.script, a.source) and "copia remota al día" in out, "segundo equipo: clona del remoto e instala", out + err)
    new_version(b, "cambio del segundo equipo")
    C.ok(tip() == b.head(), "segundo equipo: su versión nueva sube al remoto")
    append(os.path.join(a.kit, "notas.txt"), "del primero\n")
    code, out, err = a.run("respaldar.sh")
    C.ok(code == 0 and "la copia remota tiene versiones que este equipo no tiene" in out and tip() == b.head(),
         "remoto con versiones de otro equipo: no las pisa y lo dice", out + err)
    code, out, err = a.run("actualizar.sh")
    C.ok(code == 0 and "Carpeta actualizada" in out and same(a.script, b.source) and tip() == a.head()
         and b.head() in git(a.kit, "log", "--format=%H") and os.path.exists(os.path.join(a.kit, "notas.txt")),
         "actualizar.sh trae la versión del otro equipo, la instala y sube la unión", out + err)
    code, out, err = a.run("actualizar.sh")
    C.ok(code == 0 and "ya tiene esa versión" in out, "actualizar.sh sin novedades", out + err)

    # El remoto deja de responder: el intento en segundo plano lo apunta y se cuenta una vez
    note = os.path.join(a.kit, ".estado", "aviso-copias")
    failed = lambda: os.path.exists(note) and "no pude actualizar la copia remota" in read(note).decode()

    def settle():  # deja terminar los intentos en segundo plano antes del paso siguiente
        time.sleep(1.5)

    git(a.kit, "remote", "set-url", "origin", os.path.join(W, "no-existe.git"))
    git(a.kit, "commit", "-q", "--allow-empty", "-m", "a mano, con el remoto caído")
    code, message, noise = a.guard()
    C.ok(code == 0 and not message and wait_for(failed), "remoto caído: el intento en segundo plano deja el aviso apuntado", noise)
    settle()
    C.ok("no pude actualizar la copia remota" in a.guard()[1], "remoto caído: el vigilante lo cuenta en la sesión siguiente")
    settle()
    C.ok(a.guard()[1] == "", "remoto caído: y no lo repite en cada sesión")
    settle()
    code, out, err = a.run("respaldar.sh")
    C.ok(code == 0 and "no pude actualizar la copia remota" in out, "remoto caído: respaldar a mano lo dice y no falla", out + err)
    # Vuelve: se sube solo, el aviso se retira y un fallo posterior se cuenta de nuevo
    git(a.kit, "remote", "set-url", "origin", origin)
    a.guard()
    C.ok(wait_for(lambda: tip() == a.head()) and wait_for(lambda: read(note).strip() == b""),
         "remoto de vuelta: se sube solo y el aviso se retira")
    settle()
    C.ok(a.guard()[1] == "", "remoto de vuelta: sin avisos")
    git(a.kit, "remote", "set-url", "origin", os.path.join(W, "no-existe.git"))
    git(a.kit, "commit", "-q", "--allow-empty", "-m", "otra vez caído")
    a.guard()
    wait_for(failed)
    settle()
    C.ok("no pude actualizar la copia remota" in a.guard()[1], "remoto caído otra vez: se vuelve a contar")


def public_remote():
    """Repositorios públicos de GitHub: solo se sube al acordado en ajustes/publicacion.conf y solo
    con la firma acordada. GitHub se imita sin usar la red: lo que se lee sin identificarse va a
    una carpeta local (STATUSLINE_GITHUB) y el ssh de la carpeta es un programa que atiende esa
    misma carpeta."""
    hub = os.path.join(W, "github")
    public = os.path.join(hub, "ejemplo", "publico.git")
    os.makedirs(os.path.dirname(public))
    subprocess.run(["git", "init", "-q", "--bare", "-b", "main", public], check=True)
    tip = lambda: subprocess.run(["git", "-C", public, "rev-parse", "-q", "--verify", "refs/heads/main"],
                                 capture_output=True, text=True).stdout.strip()
    a = World("remoto-publico")
    fake = {"STATUSLINE_GITHUB": f"file://{hub}"}
    local = lambda key: subprocess.run(["git", "-C", a.kit, "config", "--local", key], capture_output=True, text=True).stdout.strip()

    def agree(repo):
        with open(os.path.join(a.kit, "ajustes", "publicacion.conf"), "w", encoding="utf-8") as f:
            f.write(f"# acuerdo de prueba\nrepositorio {repo}\nnombre Firma Acordada\ncorreo pruebas@example.com\n")

    # La firma acordada se fija en la carpeta, y solo en ella
    agree("github.com/ejemplo/otro")
    git(a.kit, "commit", "-q", "-am", "otro acuerdo")
    code, out, err = a.run("verificar.sh")
    C.ok("[AVISO] las versiones nuevas no llevarían la firma acordada" in out, "firma sin fijar: verificar avisa", out + err)
    code, out, err = a.run("instalar.sh", env=fake)
    C.ok(code == 0 and "Firma: las versiones de esta carpeta se registran como Firma Acordada <pruebas@example.com>" in out
         and local("user.email") == "pruebas@example.com" and local("user.name") == "Firma Acordada"
         and "firma acordada" not in out, "instalar fija en la carpeta la firma acordada", out + err)
    code, out, err = a.run("instalar.sh", env=fake)
    C.ok(code == 0 and "Firma:" not in out, "la firma ya fijada no se anuncia otra vez", out + err)

    probe = lambda url: subprocess.run(
        ["bash", "-c", 'KIT=$1; . "$KIT/herramientas/comun.sh"; remoto_publico "$2"', "-", a.kit, url],
        env={**a.env, **fake}, capture_output=True, text=True).returncode
    C.ok(probe("git@github.com:ejemplo/publico.git") == 0 and probe("https://github.com/Ejemplo/Publico") == 0
         and probe("ssh://git@github.com/ejemplo/publico.git") == 0, "remoto público: se reconoce en sus tres formas de dirección")
    C.ok(probe("git@github.com:ejemplo/privado.git") != 0 and probe("/una/ruta/local.git") != 0
         and probe("git@otro-servidor.example:ejemplo/publico.git") != 0, "remoto privado, inexistente o de otro sitio: no se da por público")

    # Un repositorio público que no es el acordado: no se sube nada
    ssh = os.path.join(a.root, "ssh-de-mentira")
    with open(ssh, "w") as f:  # git lo llama como a ssh: opciones, servidor y, al final, la orden
        f.write(f'#!/bin/sh\ncase " $* " in *" -G "*) exit 1 ;; esac\n'
                'if [ -n "${SSH_ENTRA_COMO:-}" ]; then echo "ERROR: Permission to ejemplo/publico.git denied to $SSH_ENTRA_COMO." >&2; exit 1; fi\n'
                f'for orden; do :; done\ncd "{hub}" && exec sh -c "$orden"\n')
    os.chmod(ssh, 0o755)
    git(a.kit, "config", "core.sshCommand", ssh)
    git(a.kit, "remote", "add", "origin", "git@github.com:ejemplo/publico.git")
    code, out, err = a.run("respaldar.sh", env=fake)
    C.ok(code == 0 and "es público y no es el acordado" in out and tip() == "", "público sin acordar: respaldar no sube nada y lo dice",
         out + err)
    code, out, err = a.run("verificar.sh", env=fake)
    C.ok(code == 0 and "[AVISO] la copia remota no está al día" in out and "público" not in out, "público sin acordar: verificar avisa",
         out + err)

    # El acordado: se sube, con la firma acordada, y el prompt lo ofrece sin credenciales
    agree("github.com/Ejemplo/Publico")
    code, out, err = a.run("respaldar.sh", env=fake)
    C.ok(code == 0 and "Copia remota: actualizada (git@github.com:ejemplo/publico.git, público)" in out and tip() == a.head()
         and git(a.kit, "log", "-1", "--format=%an <%ae>").strip() == "Firma Acordada <pruebas@example.com>",
         "público acordado: respaldar registra con la firma acordada y sube", out + err)
    code, out, err = a.run("verificar.sh", env=fake)
    C.ok(code == 0 and "[ OK  ] copia remota al día" in out and ", público)" in out and "firma acordada" not in out,
         "público acordado: verificar lo da por bueno y dice que es público", out + err)
    _, prompt, _ = build(a, "publico")
    guide = read(prompt).decode()
    C.ok("**Vía A: mi repositorio de GitHub.** `https://github.com/ejemplo/publico`" in guide
         and "git clone https://github.com/ejemplo/publico.git ~/personalProjects/claude-statusline" in guide
         and "push --dry-run git@github.com:ejemplo/publico.git HEAD:refs/heads/main" in guide
         and f"merge-base --is-ancestor {a.head()} HEAD" in guide and "salvo usar mi repositorio de la vía A." in guide
         and "Esa carpeta se publica" in guide and "repositorio privado" not in guide and "Vía B" in guide
         and "{{" not in guide and "<!--" not in guide,
         "prompt con repositorio público: se clona sin credenciales y se comprueba la versión")

    # El equipo entra en el servidor con la clave de otra cuenta: no sube y dice cuál
    published = tip()
    git(a.kit, "commit", "-q", "--allow-empty", "-m", "otra versión")
    code, out, err = a.run("respaldar.sh", env={**fake, "SSH_ENTRA_COMO": "cuenta-del-trabajo"})
    C.ok(code == 0 and "este equipo entra ahí como «cuenta-del-trabajo»" in out and tip() == published,
         "clave de otra cuenta: no sube y dice con qué cuenta entró", out + err)
    code, out, err = a.run("respaldar.sh", env=fake)
    C.ok(code == 0 and "Copia remota: actualizada" in out and tip() == a.head(), "clave correcta: sube lo pendiente", out + err)

    # Una versión con otro correo no sale al repositorio público
    published = tip()
    git(a.kit, "-c", "user.email=otro@example.com", "commit", "-q", "--allow-empty", "-m", "con otro correo")
    code, out, err = a.run("respaldar.sh", env=fake)
    C.ok(code == 0 and "hay versiones firmadas con otro correo (otro@example.com)" in out and tip() == published,
         "público acordado: una versión con otro correo no se sube", out + err)
    code, message, noise = a.guard(**fake)
    C.ok(code == 0 and tip() == published, "público acordado: el vigilante tampoco la sube", noise)


def same_source(a, first, b):
    refusing(a, first)  # antes de que el origen cambie de versión
    updating(a, first, b)


a, first = preparing()
b = installing(a, first)
with ThreadPoolExecutor(3) as pool:
    jobs = [pool.submit(same_source, a, first, b), pool.submit(remote_copy), pool.submit(public_remote)]
    for job in jobs:
        try:
            job.result()
        except Exception as error:
            import traceback
            C.ok(False, f"un caso se interrumpió: {error!r}", traceback.format_exc().splitlines()[-8:])
C.done()
