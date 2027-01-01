# Funciones comunes de instalar.sh, respaldar.sh, verificar.sh y vigilar.sh.
# Quien lo carga ya dejó en KIT la ruta de esta carpeta.

DEST=${CLAUDE_CONFIG_DIR:-$HOME/.claude}   # carpeta de configuración de Claude Code
INSTALADO=$DEST/statusline.sh              # el script que ejecuta Claude Code
FUENTE=$KIT/statusline.sh                  # la versión de esta carpeta
AJUSTES=$DEST/settings.json
BLOQUE=$KIT/ajustes/statusLine.json
ESTADO=$KIT/.estado                        # apuntes de esta máquina; no van al historial
MARCA='# vigilante del status line'

# Cómo llama settings.json al script (con ~ cuando está en la carpeta habitual).
orden_script() {
    if [ "$DEST" = "$HOME/.claude" ]; then printf '%s' '~/.claude/statusline.sh'; else printf '%s' "$INSTALADO"; fi
}

# Orden del hook SessionStart. Si esta carpeta desaparece, no hace nada ni da error.
orden_vigilante() {
    local ruta=$KIT/vigilar.sh
    case $ruta in "$HOME"/*) ruta="\$HOME/${ruta#"$HOME"/}" ;; esac
    printf 'k="%s"; [ -x "$k" ] && "$k"; exit 0  %s' "$ruta" "$MARCA"
}

huella() { sha256sum < "$1" | cut -d' ' -f1; }
ahora() { date '+%Y-%m-%d %H:%M:%S'; }
anotar() { mkdir -p "$ESTADO" && printf '%s  %s\n' "$(ahora)" "$*" >> "$ESTADO/registro.log"; }
humo() { python3 "$KIT/pruebas/humo.py" "$1" > /dev/null 2>&1; }
git_kit() { git -C "$KIT" "$@"; }
con_historial() { command -v git > /dev/null 2>&1 && [ -e "$KIT/.git" ] && git_kit rev-parse --git-dir > /dev/null 2>&1; }

# ¿Ese contenido exacto ya está guardado en el historial de esta carpeta?
conocida() { con_historial && git_kit cat-file -e "$(git_kit hash-object "$1")^{blob}" 2> /dev/null; }

# Guarda aparte, dentro de esta carpeta, una versión que no queda como la actual. El nombre
# lleva la huella del contenido: guardar dos veces lo mismo no crea dos archivos.
apartar() {
    local motivo=$1 origen=$2 destino
    destino=$KIT/apartadas/$motivo-$(huella "$origen" | cut -c1-12).sh
    mkdir -p "$KIT/apartadas" || return 1
    [ -e "$destino" ] || cp -p "$origen" "$destino" || return 1
    printf '%s' "$destino"
}

# Registra en el historial los cambios de esta carpeta. $1 = mensaje; el resto, qué rutas
# (sin rutas: todo). Devuelve 0 si creó una versión nueva.
confirmar() {
    local mensaje=$1 quien=()
    shift
    con_historial || return 1
    if [ $# -gt 0 ]; then git_kit add -A -- "$@" 2> /dev/null; else git_kit add -A; fi
    git_kit diff --cached --quiet && return 1
    git_kit config user.email > /dev/null 2>&1 || quien=(-c user.name='Status line' -c user.email='statusline@localhost')
    git_kit ${quien[@]+"${quien[@]}"} -c commit.gpgsign=false commit -q -m "$mensaje"
}

# Carpeta de la copia externa, o nada si no hay dónde. Por defecto es la carpeta de usuario
# de Windows (sobrevive aunque se pierda Ubuntu). Se cambia con STATUSLINE_COPIA_EXTERNA
# (vacía = sin copia) o escribiendo otra ruta en .estado/copia-externa.
copia_externa() {
    local guardada=$ESTADO/copia-externa perfil
    if [ -n "${STATUSLINE_COPIA_EXTERNA+x}" ]; then printf '%s' "$STATUSLINE_COPIA_EXTERNA"; return 0; fi
    if [ -s "$guardada" ]; then
        perfil=$(cat "$guardada")
        if [ -d "$(dirname "$perfil")" ]; then printf '%s' "$perfil"; return 0; fi
    fi
    command -v cmd.exe > /dev/null 2>&1 && command -v wslpath > /dev/null 2>&1 && [ -d /mnt/c ] || return 0
    perfil=$(cd /mnt/c && timeout 15 cmd.exe /d /c 'echo %USERPROFILE%' 2> /dev/null | tr -d '\r') || return 0
    [ -n "$perfil" ] && perfil=$(wslpath -u "$perfil" 2> /dev/null) && [ -d "$perfil" ] || return 0
    mkdir -p "$ESTADO" && printf '%s\n' "$perfil/claude-statusline-respaldo" > "$guardada"
    printf '%s' "$perfil/claude-statusline-respaldo"
}

# Actualiza la copia externa con la última versión registrada: los archivos sueltos, listos
# para usar sin git, y el historial completo en un solo archivo (claude-statusline.bundle).
espejo() {
    local destino=$1 version
    con_historial || return 1
    version=$(git_kit rev-parse HEAD 2> /dev/null) || return 1
    mkdir -p "$destino" || return 1
    git_kit archive HEAD | tar -xmf - -C "$destino" --no-same-owner --no-same-permissions 2> /dev/null || return 1
    git_kit bundle create "$destino/.claude-statusline.bundle.nuevo" --all > /dev/null 2>&1 || return 1
    mv -f "$destino/.claude-statusline.bundle.nuevo" "$destino/claude-statusline.bundle" || return 1
    mkdir -p "$ESTADO" && printf '%s\n' "$version" > "$ESTADO/copia-externa-version"
}

# ¿La copia externa ya tiene la última versión registrada?
espejo_al_dia() {
    local destino=$1
    [ -s "$destino/statusline.sh" ] && [ -s "$destino/claude-statusline.bundle" ] \
        && [ "$(cat "$ESTADO/copia-externa-version" 2> /dev/null)" = "$(git_kit rev-parse HEAD 2> /dev/null)" ] \
        && cmp -s "$destino/statusline.sh" <(git_kit show HEAD:statusline.sh 2> /dev/null)
}
