#!/usr/bin/env bash
# Trae a esta carpeta una versión más nueva del status line y la instala.
#
#   ./actualizar.sh                  desde el repositorio remoto de la carpeta (origin)
#   ./actualizar.sh ARCHIVO [RAMA]   desde un historial empaquetado (lo usa el instalador portátil)
#
# Suma la versión nueva a lo que se haya hecho en este equipo, sin perder nada. Si las dos
# tocan las mismas líneas se detiene y lo deja todo como estaba.
set -euo pipefail
KIT=$(cd -- "$(dirname -- "${BASH_SOURCE[0]}")" && pwd -P)
. "$KIT/herramientas/comun.sh"
morir() { printf 'ERROR: %s\n' "$*" >&2; exit 1; }

case ${1:-} in -h | --help) sed -n '2,8s/^# \{0,1\}//p' "$0"; exit 0 ;; esac
con_historial || morir "esta carpeta no tiene historial (git); no hay con qué comparar"
rama=$(rama_kit) || morir "la carpeta no está en ninguna rama"
[ -z "$(git_kit status --porcelain)" ] \
    || morir "hay cambios sin registrar en esta carpeta; ejecuta ./respaldar.sh (los registra) y vuelve a intentarlo"

if [ $# -ge 1 ]; then
    origen=$1 ref=${2:-$rama}
    [ -f "$origen" ] || morir "no existe el archivo $origen"
    git_kit fetch -q "$origen" "$ref" 2> /dev/null || morir "no pude leer el historial de $origen"
else
    [ -n "$(remoto)" ] || morir "esta carpeta no tiene repositorio remoto; indica un archivo: ./actualizar.sh ARCHIVO"
    git_kit fetch -q origin "$rama" || morir "no pude conectar con $(sin_clave "$(remoto)")"
fi
nueva=$(git_kit rev-parse FETCH_HEAD)

if git_kit merge-base --is-ancestor "$nueva" HEAD; then
    echo "Esta carpeta ya tiene esa versión (o una posterior)."
else
    git_kit merge-base HEAD "$nueva" > /dev/null 2>&1 \
        || morir "lo que llega tiene otro historial: no viene del mismo status line que esta carpeta; no mezclo nada"
    firmar || true
    quien=()
    git_kit config user.email > /dev/null 2>&1 || quien=(-c user.name='Status line' -c user.email='statusline@localhost')
    if git_kit ${quien[@]+"${quien[@]}"} -c commit.gpgsign=false -c merge.ff=true merge -q --no-edit \
        -m "Llegada de la versión $(git_kit rev-parse --short "$nueva") desde otro equipo" "$nueva" > /dev/null 2>&1; then
        echo "Carpeta actualizada a la versión $(git_kit rev-parse --short "$nueva") (se conserva lo hecho en este equipo)."
    else
        git_kit merge --abort > /dev/null 2>&1 || true
        morir "la versión nueva y los cambios de este equipo tocan las mismas líneas. No he cambiado nada: hay que unirlas a mano (git merge $(git_kit rev-parse --short "$nueva")) y después ejecutar ./instalar.sh"
    fi
fi
exec bash "$KIT/instalar.sh"
