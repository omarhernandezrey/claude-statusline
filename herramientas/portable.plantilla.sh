#!/usr/bin/env bash
# Status line de Claude Code: instalador portátil. Un solo archivo, sin red.
#
# Lleva dentro la carpeta claude-statusline completa, con su historial, tal como estaba en el
# equipo donde se creó. No descarga nada, no instala programas y no borra nada.
#
#   bash @ARCHIVO@                 instala o actualiza, y comprueba el resultado
#   bash @ARCHIVO@ --verificar     solo comprueba que el archivo llegó entero
#   bash @ARCHIVO@ --extraer DIR   deja el contenido en la carpeta nueva DIR, sin instalar
#   bash @ARCHIVO@ --prompt        imprime las instrucciones para Claude Code
#
# Al instalar:
#   1. Recupera la carpeta en ~/personalProjects/claude-statusline (otra ruta: variable
#      STATUSLINE_CARPETA). Si ya existe de una vez anterior, le suma la versión nueva sin
#      perder lo hecho en este equipo; si las dos chocan, se detiene sin cambiar nada.
#   2. Ejecuta su instalar.sh: copia el script a ~/.claude/statusline.sh, deja la clave
#      statusLine y el vigilante en ~/.claude/settings.json sin tocar ninguna otra clave
#      (antes guarda una copia del archivo) y comprueba el resultado.
#
# Creado el @FECHA@ con la versión @CORTA@.
if grep -q "$(printf '\r')" "$0" 2> /dev/null; then echo "ERROR: a este archivo le cambiaron los saltos de línea por el camino (formato de Windows). Vuelve a copiarlo tal cual desde el equipo de origen." >&2; exit 1; fi #
set -euo pipefail
VERSION=@VERSION@   # versión (commit de git) que viaja dentro
RAMA=@RAMA@
HUELLA=@HUELLA@     # sha256 de la carga
YO=${BASH_SOURCE[0]:-}
morir() { printf 'ERROR: %s\n' "$*" >&2; exit 1; }
necesita() { command -v "$1" > /dev/null 2>&1 || morir "falta «$1»${2:+: $2}. No instalo nada por mi cuenta."; }
[ -f "$YO" ] || morir "ejecútalo así: bash @ARCHIVO@"

instrucciones() {
    cat << 'FIN_DE_LAS_INSTRUCCIONES'
@PROMPT@
FIN_DE_LAS_INSTRUCCIONES
}

# Saca la carga (el historial empaquetado) a un archivo temporal, comprueba su huella e
# imprime la ruta. El archivo queda en la carpeta temporal del usuario; no se borra nada.
paquete() {
    local base destino
    necesita base64
    necesita sha256sum
    for base in "${XDG_RUNTIME_DIR:-}" "${TMPDIR:-}" /tmp; do
        if [ -n "$base" ] && [ -d "$base" ] && [ -w "$base" ]; then break; fi
    done
    destino=$base/claude-statusline-portable-${HUELLA:0:12}.bundle
    sed '1,/^__CARGA__$/d' "$YO" | base64 -d -i > "$destino" 2> /dev/null || morir "no pude leer la carga del archivo"
    [ "$(sha256sum < "$destino" | cut -d' ' -f1)" = "$HUELLA" ] \
        || morir "el archivo llegó alterado: la huella de su carga no coincide. Vuelve a copiarlo desde el equipo de origen."
    printf '%s' "$destino"
}

case ${1:-} in
    "") ;;
    --verificar)
        bulto=$(paquete)
        echo "El archivo está entero: la huella de su carga coincide."
        echo "Versión @CORTA@ (@VERSION@), creada el @FECHA@."
        if command -v git > /dev/null 2>&1; then
            git bundle list-heads "$bulto" 2> /dev/null | grep -q "^$VERSION " || morir "la carga no contiene la versión anunciada"
            echo "El historial de dentro es legible. No se ha instalado nada."
        fi
        exit 0 ;;
    --extraer)
        [ -n "${2:-}" ] || morir "indica una carpeta nueva: bash @ARCHIVO@ --extraer DIR"
        [ ! -e "$2" ] || morir "$2 ya existe; indica una carpeta nueva"
        necesita git "hace falta para abrir el historial"
        bulto=$(paquete)
        git clone -q "$bulto" "$2" || morir "no pude crear $2"
        git -C "$2" remote remove origin
        echo "Contenido extraído en $2. No se ha instalado nada."
        exit 0 ;;
    --prompt) instrucciones; exit 0 ;;
    -h | --help) sed -n '2,21s/^# \{0,1\}//p' "$YO"; exit 0 ;;
    *) morir "opción desconocida: $1 (prueba --help)" ;;
esac

necesita git "hace falta para recuperar la carpeta con su historial"
necesita python3 "el status line lo necesita (3.9 o posterior)"
python3 -c 'import sys; sys.exit(sys.version_info < (3, 9))' \
    || morir "python3 es $(python3 -c 'import platform; print(platform.python_version())') y el status line necesita 3.9 o posterior. No instalo nada."
casa=${STATUSLINE_CARPETA:-$HOME/personalProjects/claude-statusline}
bulto=$(paquete)

if [ ! -e "$casa" ]; then
    mkdir -p "$(dirname "$casa")"
    git clone -q "$bulto" "$casa" || morir "no pude crear $casa"
    git -C "$casa" remote remove origin
    echo "Carpeta creada, con su historial, en $casa"
    exec bash "$casa/instalar.sh"
fi
# Ya hay algo en ese lugar: solo se sigue si es la carpeta de este mismo status line
if [ -f "$casa/actualizar.sh" ] && [ -f "$casa/statusline.sh" ] \
    && [ "$(git -C "$casa" rev-parse --show-toplevel 2> /dev/null)" = "$(cd "$casa" && pwd -P)" ]; then
    exec bash "$casa/actualizar.sh" "$bulto" "$RAMA"
fi
morir "$casa ya existe y no es la carpeta de este status line. Muévela o elige otra ruta: STATUSLINE_CARPETA=/otra/ruta bash @ARCHIVO@"
exit 1
__CARGA__
