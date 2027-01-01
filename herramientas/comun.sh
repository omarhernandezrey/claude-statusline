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
# lleva la huella del contenido: guardar dos veces lo mismo no crea dos archivos. Lo apartado
# no entra en el historial (nadie lo ha revisado, y el historial se publica): su segunda copia
# es la externa, a la que se le apunta que le falta algo.
apartar() {
    local motivo=$1 origen=$2 destino
    destino=$KIT/apartadas/$motivo-$(huella "$origen" | cut -c1-12).sh
    mkdir -p "$KIT/apartadas" || return 1
    if [ ! -e "$destino" ]; then
        cp -p "$origen" "$destino" || return 1
        mkdir -p "$ESTADO" && printf 'falta una versión apartada\n' > "$ESTADO/copia-externa-version"
    fi
    printf '%s' "$destino"
}

# Lo acordado sobre publicar esta carpeta (ajustes/publicacion.conf).
# $1 = repositorio | nombre | correo. Sin ese dato, no escribe nada.
publicacion() {
    sed -n "s/^$1[[:space:]][[:space:]]*\(.*[^[:space:]]\)[[:space:]]*\$/\1/p" "$KIT/ajustes/publicacion.conf" 2> /dev/null | head -n 1
}

# Las versiones de esta carpeta llevan la firma acordada y no la identidad global de git del
# equipo: así ningún otro correo acaba en un repositorio público. Solo toca este repositorio.
firmar() {
    local nombre correo
    con_historial || return 0
    nombre=$(publicacion nombre) correo=$(publicacion correo)
    [ -n "$correo" ] || return 0
    [ "$(git_kit config --local user.email 2> /dev/null)" = "$correo" ] || git_kit config --local user.email "$correo" || return 1
    [ -z "$nombre" ] || [ "$(git_kit config --local user.name 2> /dev/null)" = "$nombre" ] || git_kit config --local user.name "$nombre"
}

# Registra en el historial los cambios de esta carpeta. $1 = mensaje; el resto, qué rutas
# (sin rutas: todo). Devuelve 0 si creó una versión nueva.
confirmar() {
    local mensaje=$1 quien=()
    shift
    con_historial || return 1
    if [ $# -gt 0 ]; then git_kit add -A -- "$@" 2> /dev/null; else git_kit add -A; fi
    git_kit diff --cached --quiet && return 1
    firmar || true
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
# para usar sin git, el historial completo en un solo archivo (claude-statusline.bundle) y las
# versiones apartadas, que no están en el historial.
espejo() {
    local destino=$1 version
    con_historial || return 1
    version=$(git_kit rev-parse HEAD 2> /dev/null) || return 1
    mkdir -p "$destino" || return 1
    git_kit archive HEAD | tar -xmf - -C "$destino" --no-same-owner --no-same-permissions 2> /dev/null || return 1
    if [ -d "$KIT/apartadas" ]; then
        mkdir -p "$destino/apartadas" && cp -R "$KIT/apartadas/." "$destino/apartadas/" 2> /dev/null || return 1
    fi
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

# Rama en la que está la carpeta y dirección de su repositorio remoto (origin), si lo tiene.
# Con la variable STATUSLINE_SIN_REMOTO definida, la carpeta se comporta como si no lo tuviera.
rama_kit() { git_kit symbolic-ref --short HEAD 2> /dev/null; }
remoto() {
    [ -z "${STATUSLINE_SIN_REMOTO:-}" ] || return 0
    con_historial && git_kit remote get-url origin 2> /dev/null || true
}
sin_clave() { printf '%s' "$1" | sed -E 's#^([a-z]+://)[^/@]*@#\1#'; }

# ¿El remoto tenía esta misma versión la última vez que se habló con él? (No usa la red.)
remoto_al_dia() {
    local rama
    rama=$(rama_kit) || return 1
    [ "$(git_kit rev-parse -q --verify "refs/remotes/origin/$rama" 2> /dev/null)" = "$(git_kit rev-parse HEAD 2> /dev/null)" ]
}

# Git contra el remoto sin hacer preguntas (contraseñas, frases de paso) y con tiempo límite:
# así lo pueden usar el vigilante y los respaldos en segundo plano.
git_callado() {
    local ssh
    ssh=$(git_kit config --get core.sshCommand 2> /dev/null) || ssh=${GIT_SSH_COMMAND:-ssh}
    LC_ALL=C GIT_TERMINAL_PROMPT=0 GIT_ASKPASS=true SSH_ASKPASS=true GCM_INTERACTIVE=never \
        GIT_SSH_COMMAND="$ssh -o BatchMode=yes -o ConnectTimeout=10" \
        timeout 60 git -C "$KIT" "$@"
}

# Forma única de una dirección de GitHub: github.com/cuenta/repositorio, en minúsculas.
# Falla si la dirección no es de GitHub.
repo_github() {
    local patron='^(git@github\.com:|ssh://git@github\.com/|https://([^/@]*@)?github\.com/)(.+)$' ruta
    [[ $1 =~ $patron ]] || return 1
    ruta=${BASH_REMATCH[3]%/}
    printf 'github.com/%s' "${ruta%.git}" | tr '[:upper:]' '[:lower:]'
}

# ¿Es ese el repositorio que se acordó publicar (ajustes/publicacion.conf)?
publico_acordado() {
    local repo acordado
    repo=$(repo_github "$1") || return 1
    acordado=$(publicacion repositorio | tr '[:upper:]' '[:lower:]')
    [ -n "$acordado" ] && [ "$repo" = "${acordado%.git}" ]
}

# ¿Cualquiera puede leer ese repositorio sin identificarse? Solo se sabe comprobar en GitHub;
# las demás direcciones se dan por privadas. Pregunta sin credenciales y sin la configuración
# de git del usuario, para que nada convierta la consulta en una identificada.
remoto_publico() {
    local repo
    repo=$(repo_github "$1") || return 1
    (cd / && LC_ALL=C GIT_CONFIG_GLOBAL=/dev/null GIT_CONFIG_SYSTEM=/dev/null GIT_CONFIG_NOSYSTEM=1 \
        GIT_TERMINAL_PROMPT=0 GIT_ASKPASS=true SSH_ASKPASS=true GCM_INTERACTIVE=never \
        timeout 20 git -c credential.helper= ls-remote "${STATUSLINE_GITHUB:-https://github.com}/${repo#github.com/}.git" > /dev/null 2>&1)
}

# Sube la rama actual al remoto. Devuelve 0 si quedó al día; 2 si el remoto tiene versiones que
# aquí faltan (nunca se pisan); 3 si es un repositorio público de GitHub que no es el acordado
# (no se sube nada); 4 si es el acordado pero entre las versiones por subir hay alguna con un
# correo que no es el de la firma (no se sube nada; esos correos quedan en CORREOS_AJENOS); 5 si
# el servidor reconoce a este equipo como una cuenta que no puede escribir ahí (git usa la clave
# de otra cuenta; su nombre queda en CUENTA_AJENA); y 1 si no se pudo por otra causa: sin red,
# sin permiso o no existe.
subir() {
    local rama salida url correo
    rama=$(rama_kit) || return 1
    url=$(remoto)
    CORREOS_AJENOS= CUENTA_AJENA=
    if publico_acordado "$url"; then
        correo=$(publicacion correo)
        [ -z "$correo" ] || CORREOS_AJENOS=$(git_kit log --format='%ae%n%ce' HEAD --not --remotes=origin 2> /dev/null \
            | sort -u | grep -vxF -- "$correo" | paste -sd ' ' - || true)
        [ -z "$CORREOS_AJENOS" ] || return 4
    elif remoto_publico "$url"; then
        return 3
    fi
    if salida=$(git_callado push -q origin "HEAD:refs/heads/$rama" 2>&1); then return 0; fi
    case $salida in
        *rejected* | *"fetch first"* | *non-fast-forward*) return 2 ;;
        *"denied to "*)
            CUENTA_AJENA=$(printf '%s\n' "$salida" | sed -n 's/.*denied to \([^[:space:]]*\)\.$/\1/p' | head -n 1)
            return 5 ;;
    esac
    return 1
}
