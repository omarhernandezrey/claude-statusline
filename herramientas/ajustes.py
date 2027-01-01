#!/usr/bin/env python3
"""Cambia solo lo nuestro en settings.json de Claude Code: la clave statusLine y el hook del
vigilante. Conserva todas las demás claves, guarda una copia antes de escribir y no toca un
archivo que no pueda leer.

    ajustes.py estado   <settings.json> <bloque.json> <orden del script> [<orden del vigilante>]
    ajustes.py aplicar  <settings.json> <bloque.json> <orden del script> [<orden del vigilante>]
    ajustes.py capturar <settings.json> <bloque.json> <orden del script>
    ajustes.py quitar-vigilante <settings.json>

«Orden del script» es cómo llama settings.json al status line (por ejemplo
~/.claude/statusline.sh) y «bloque.json» guarda el resto de la clave statusLine."""
import json, os, shutil, stat, sys, tempfile, time

MARK = "# vigilante del status line"  # identifica nuestro hook aunque cambie de carpeta
MATCHER = "startup|resume"  # al abrir o reanudar una sesión, no en cada /clear ni al compactar
TIMEOUT = 30


def stop(message):
    print(message, file=sys.stderr)
    sys.exit(2)


def load(path):
    """(contenido, existía). Si el archivo no es un objeto JSON se detiene sin tocarlo."""
    try:
        with open(path, encoding="utf-8") as f:
            text = f.read()
    except FileNotFoundError:
        return {}, False
    except OSError as error:
        stop(f"no puedo leer {path}: {error}")
    try:
        data = json.loads(text)
    except ValueError as error:
        stop(f"{path} no es JSON válido ({error}); no lo toco")
    if not isinstance(data, dict):
        stop(f"{path} no contiene un objeto JSON; no lo toco")
    return data, True


def save(path, data, existed):
    """Escribe de una sola vez (archivo temporal y cambio de nombre) tras guardar una copia."""
    folder = os.path.dirname(os.path.abspath(path))
    os.makedirs(folder, exist_ok=True)
    mode = 0o644
    if existed:
        mode = stat.S_IMODE(os.stat(path).st_mode)
        shutil.copy2(path, f"{path}.respaldo-{time.strftime('%Y%m%d-%H%M%S')}")
    fd, tmp = tempfile.mkstemp(dir=folder, prefix=".settings.", suffix=".tmp")
    with os.fdopen(fd, "w", encoding="utf-8") as f:
        json.dump(data, f, indent=2, ensure_ascii=False)
        f.write("\n")
        f.flush()
        os.fsync(f.fileno())
    os.chmod(tmp, mode)
    os.replace(tmp, path)


def runs(command, order):
    """¿Esa orden de statusLine ejecuta el mismo archivo que la nuestra?"""
    expand = lambda text: os.path.normpath(os.path.expanduser(os.path.expandvars(text.strip())))
    return isinstance(command, str) and expand(command) == expand(order)


def wanted(block_path, order):
    """La clave statusLine deseada: lo guardado en bloque.json con la orden de esta máquina."""
    block, _ = load(block_path)
    rest = {key: value for key, value in block.items() if key not in ("type", "command")}
    return {"type": block.get("type", "command"), "command": order, **rest}


def guard_hooks(data):
    """Los hooks de SessionStart que llevan nuestra marca, como (grupo, hook)."""
    hooks = data.get("hooks")
    groups = hooks.get("SessionStart") if isinstance(hooks, dict) else None
    found = []
    for group in groups if isinstance(groups, list) else []:
        entries = group.get("hooks") if isinstance(group, dict) else None
        for hook in entries if isinstance(entries, list) else []:
            if isinstance(hook, dict) and MARK in str(hook.get("command", "")):
                found.append((group, hook))
    return found


def state(data, block_path, order, guard):
    """Cómo está cada cosa: ok, falta, distinto (es la nuestra con otros valores) u otro."""
    line = data.get("statusLine")
    if line is None:
        status = "falta"
    elif not (isinstance(line, dict) and runs(line.get("command"), order)):
        status = "otro"
    else:
        status = "ok" if line == wanted(block_path, order) else "distinto"
    found = guard_hooks(data)
    if guard is None:
        watch = "presente" if found else "sin-vigilante"
    elif not found:
        watch = "falta"
    else:
        watch = "ok" if len(found) == 1 and found[0][1].get("command") == guard else "distinto"
    return status, watch


def apply(path, block_path, order, guard):
    data, existed = load(path)
    done = []
    target = wanted(block_path, order)
    if data.get("statusLine") != target:
        done.append("statusLine " + ("actualizada" if "statusLine" in data else "añadida"))
        data["statusLine"] = target
    if guard is not None:
        found = guard_hooks(data)
        entry = {"type": "command", "command": guard, "timeout": TIMEOUT}
        if not found:
            hooks = data.setdefault("hooks", {})
            if not isinstance(hooks, dict) or not isinstance(hooks.setdefault("SessionStart", []), list):
                stop(f"la clave hooks de {path} tiene una forma que no reconozco; no la toco")
            hooks["SessionStart"].append({"matcher": MATCHER, "hooks": [entry]})
            done.append("vigilante añadido")
        else:
            (group, hook), extra = found[0], found[1:]
            if hook != entry or group.get("matcher") != MATCHER or extra:
                hook.clear()
                hook.update(entry)
                group["matcher"] = MATCHER
                for other_group, other in extra:  # repetidos de una instalación anterior
                    other_group["hooks"].remove(other)
                prune(data)
                done.append("vigilante actualizado")
    if done:
        save(path, data, existed)
    print("settings.json: " + (", ".join(done) if done else "ya estaba al día"))


def prune(data):
    """Retira los grupos de SessionStart que se hayan quedado sin hooks, y lo que quede vacío."""
    hooks = data.get("hooks")
    if not isinstance(hooks, dict) or not isinstance(hooks.get("SessionStart"), list):
        return
    hooks["SessionStart"] = [g for g in hooks["SessionStart"] if not (isinstance(g, dict) and g.get("hooks") == [])]
    if not hooks["SessionStart"]:
        del hooks["SessionStart"]
    if not hooks:
        del data["hooks"]


def drop_guard(path):
    data, existed = load(path)
    found = guard_hooks(data)
    for group, hook in found:
        group["hooks"].remove(hook)
    if found:
        prune(data)
        save(path, data, existed)
    print("settings.json: " + ("vigilante retirado" if found else "no había vigilante"))


def capture(path, block_path, order):
    """Guarda en bloque.json la clave statusLine actual si es la nuestra y cambió."""
    data, _ = load(path)
    line = data.get("statusLine")
    if not (isinstance(line, dict) and runs(line.get("command"), order)):
        return
    block = {key: value for key, value in line.items() if key != "command"}
    current, existed = load(block_path)
    if block != current:
        os.makedirs(os.path.dirname(os.path.abspath(block_path)), exist_ok=True)
        fd, tmp = tempfile.mkstemp(dir=os.path.dirname(os.path.abspath(block_path)), prefix=".bloque.", suffix=".tmp")
        with os.fdopen(fd, "w", encoding="utf-8") as f:
            json.dump(block, f, indent=2, ensure_ascii=False)
            f.write("\n")
        os.chmod(tmp, 0o644)
        os.replace(tmp, block_path)
        print("capturado")


def main(argv):
    if len(argv) >= 2 and argv[0] == "quitar-vigilante":
        return drop_guard(argv[1])
    if len(argv) in (4, 5) and argv[0] in ("estado", "aplicar"):
        path, block_path, order = argv[1:4]
        guard = argv[4] if len(argv) == 5 else None
        if argv[0] == "aplicar":
            return apply(path, block_path, order, guard)
        status, watch = state(load(path)[0], block_path, order, guard)
        print(f"statusLine={status}\nvigilante={watch}")
        return None
    if len(argv) == 4 and argv[0] == "capturar":
        return capture(*argv[1:])
    stop(__doc__)


main(sys.argv[1:])
