#!/usr/bin/env bash
# Prepara el status line para llevarlo a otro equipo.
#
#   ./portar.sh     crea en portable/ (y copia a la copia externa, si la hay) dos archivos:
#                     claude-statusline-portable.sh   instalador de un solo archivo, sin red
#                     PROMPT.md                       instrucciones para Claude Code allí
#
# El instalador lleva dentro esta carpeta con todo su historial. En el otro equipo basta con
# copiar ese archivo y darle a Claude Code el texto de PROMPT.md. Hay que volver a ejecutar
# portar.sh después de cada cambio que se quiera llevar: el archivo no se actualiza solo.
set -euo pipefail
KIT=$(cd -- "$(dirname -- "${BASH_SOURCE[0]}")" && pwd -P)
. "$KIT/herramientas/comun.sh"
morir() { printf 'ERROR: %s\n' "$*" >&2; exit 1; }

case ${1:-} in
    "") ;;
    -h | --help) sed -n '2,10s/^# \{0,1\}//p' "$0"; exit 0 ;;
    *) morir "opción desconocida: $1 (prueba --help)" ;;
esac
con_historial || morir "esta carpeta no tiene historial (git); no hay nada que empaquetar"
[ -z "$(git_kit status --porcelain)" ] \
    || morir "hay cambios sin registrar; ejecuta ./instalar.sh o ./respaldar.sh para que viaje la versión actual"
humo "$FUENTE" || morir "el script de esta carpeta no pasa la prueba rápida; no preparo nada"
rama=$(rama_kit) || morir "la carpeta no está en ninguna rama"

salida=$KIT/portable
mkdir -p "$salida" "$ESTADO"
git_kit bundle create "$ESTADO/portable.bundle" HEAD "$rama" > /dev/null 2>&1 || morir "no pude empaquetar el historial"
claude=${STATUSLINE_VERSION_CLAUDE:-$(timeout 15 claude --version 2> /dev/null | grep -oE '[0-9]+\.[0-9]+\.[0-9]+' | head -n 1 || true)}
publico=
if publico_acordado "$(remoto)"; then publico=https://$(repo_github "$(remoto)"); fi
python3 "$KIT/herramientas/portar.py" "$KIT" "$ESTADO/portable.bundle" "$salida" "$rama" "${claude:-desconocida}" "$(remoto)" "$publico"

if [ -e "$INSTALADO" ] && ! cmp -s "$FUENTE" "$INSTALADO"; then
    echo "Aviso: lo instalado en este equipo es distinto de esta carpeta; viaja la versión de la carpeta."
fi
destino=$(copia_externa)
if [ -n "$destino" ] && mkdir -p "$destino/portable" 2> /dev/null \
    && cp -f "$salida/claude-statusline-portable.sh" "$salida/PROMPT.md" "$destino/portable/" 2> /dev/null; then
    echo "Copia:      $destino/portable/"
fi
