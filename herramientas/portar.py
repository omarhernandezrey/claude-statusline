#!/usr/bin/env python3
"""Arma el instalador portátil y el prompt que lo acompaña. Lo llama portar.sh.

    portar.py <carpeta> <historial empaquetado> <salida> <rama> <versión de Claude Code> [<remoto> [<web>]]

<web> es la dirección https del repositorio cuando es público (https://github.com/cuenta/nombre).

El instalador es la plantilla herramientas/portable.plantilla.sh con sus datos rellenos, las
instrucciones dentro y, al final, el historial en base64. El prompt sale de
herramientas/prompt-otro-equipo.md."""
import base64, hashlib, os, platform, re, subprocess, sys, time

NAME = "claude-statusline-portable.sh"
BLOCKS = ("suelto", "dentro", "remoto", "sin-remoto", "publico", "privado")


def sha(data):
    return hashlib.sha256(data).hexdigest()


def read(path):
    with open(path, encoding="utf-8") as f:
        return f.read()


def write(path, text, mode):
    """De una sola vez: archivo temporal y cambio de nombre."""
    tmp = f"{path}.nuevo"
    with open(tmp, "w", encoding="utf-8", newline="\n") as f:
        f.write(text)
    os.chmod(tmp, mode)
    os.replace(tmp, path)


def fill(text, values, left, right):
    for key, value in values.items():
        text = text.replace(f"{left}{key}{right}", value)
    return text


def prompt(template, values, keep):
    """El prompt con los bloques que tocan: <!--nombre-->...<!--/nombre--> se queda o se va."""
    text = template
    for name in BLOCKS:
        pattern = re.compile(rf"<!--{name}-->\n?(.*?)<!--/{name}-->\n?", re.S)
        text = pattern.sub((lambda m: m.group(1)) if name in keep else "", text)
    text = fill(text, values, "{{", "}}")
    assert "<!--" not in text and "{{" not in text, "quedó algo sin rellenar en el prompt"
    assert not any(line.strip() in ("__CARGA__", "FIN_DE_LAS_INSTRUCCIONES") for line in text.splitlines())
    return text.strip() + "\n"


def main(kit, bundle, out, branch, claude, remote="", web=""):
    with open(bundle, "rb") as f:
        raw = f.read()
    git = lambda *args: subprocess.run(["git", "-C", kit, *args], check=True, capture_output=True).stdout
    version = git("rev-parse", "HEAD").decode().strip()
    values = {
        "ARCHIVO": NAME, "VERSION": version, "CORTA": version[:7], "RAMA": branch, "HUELLA": sha(raw),
        "HUELLA_SCRIPT": sha(git("show", "HEAD:statusline.sh")), "FECHA": time.strftime("%Y-%m-%d %H:%M"),
        "PYTHON": platform.python_version(), "CLAUDE": claude or "desconocida", "REMOTO": remote,
        "WEB": web, "SSH": "git@github.com:" + web.removeprefix("https://github.com/") + ".git" if web else "",
    }
    template = read(os.path.join(kit, "herramientas", "prompt-otro-equipo.md"))
    where = {"remoto", "publico" if web else "privado"} if remote else {"sin-remoto"}

    shell = read(os.path.join(kit, "herramientas", "portable.plantilla.sh"))
    assert shell.endswith("\n__CARGA__\n") and shell.count("@PROMPT@") == 1
    shell = fill(shell, values, "@", "@")
    assert not re.search(r"@[A-Z_]+@", shell.replace("@PROMPT@", "")), "quedó algo sin rellenar en el instalador"
    shell = shell.replace("@PROMPT@", prompt(template, values, where | {"dentro"}).rstrip("\n"))
    installer = shell + base64.encodebytes(raw).decode("ascii")
    assert installer.splitlines().count("__CARGA__") == 1
    target = os.path.join(out, NAME)
    write(target, installer, 0o755)

    values["HUELLA_ARCHIVO"] = sha(installer.encode("utf-8"))
    write(os.path.join(out, "PROMPT.md"), prompt(template, values, where | {"suelto"}), 0o644)
    print(f"Instalador: {target}")
    print(f"            {len(installer.encode('utf-8')) // 1024} KiB · versión {version[:7]} · sha256 {values['HUELLA_ARCHIVO']}")
    print(f"Prompt:     {os.path.join(out, 'PROMPT.md')}")


main(*sys.argv[1:])
