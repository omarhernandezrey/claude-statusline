#!/usr/bin/env bash
# Instala o restaura el status line de Claude Code desde esta carpeta.
#
#   ./instalar.sh                     script + clave statusLine + vigilante, y comprueba el resultado
#   ./instalar.sh --sin-vigilante     lo mismo, sin registrar el vigilante (hook SessionStart)
#   ./instalar.sh --quitar-vigilante  solo retira el vigilante de settings.json
#
# No toca ninguna otra clave de settings.json, guarda lo que reemplaza y no instala nada si el
# script de esta carpeta no pasa la prueba rápida. Se puede ejecutar las veces que haga falta.
set -euo pipefail
KIT=$(cd -- "$(dirname -- "${BASH_SOURCE[0]}")" && pwd -P)
. "$KIT/herramientas/comun.sh"
morir() { printf 'ERROR: %s\n' "$*" >&2; exit 1; }

vigilante=si
case ${1:-} in
    "") ;;
    --sin-vigilante) vigilante=no ;;
    --quitar-vigilante) exec python3 "$KIT/herramientas/ajustes.py" quitar-vigilante "$AJUSTES" ;;
    -h | --help) sed -n '2,9s/^# \{0,1\}//p' "$0"; exit 0 ;;
    *) morir "opción desconocida: $1 (prueba --help)" ;;
esac
command -v python3 > /dev/null 2>&1 || morir "falta python3: el status line lo necesita (3.9 o posterior)"
python3 -c 'import sys; sys.exit(sys.version_info < (3, 9))' \
    || morir "python3 es $(python3 -c 'import platform; print(platform.python_version())') y el status line necesita 3.9 o posterior; no instalo nada"

# Desde una copia suelta (por ejemplo, la de Windows) primero se recupera la carpeta completa,
# con su historial, y se sigue desde ella.
if ! con_historial; then
    casa=${STATUSLINE_CARPETA:-$HOME/personalProjects/claude-statusline}
    if [ -s "$KIT/claude-statusline.bundle" ] && [ ! -e "$casa" ] && command -v git > /dev/null 2>&1; then
        mkdir -p "$(dirname "$casa")"
        git clone -q "$KIT/claude-statusline.bundle" "$casa" || morir "no pude recuperar la carpeta en $casa"
        echo "Carpeta recuperada, con su historial, en $casa"
        exec bash "$casa/instalar.sh" "$@"
    fi
    echo "Aviso: instalo desde una copia sin historial ($KIT) y no registro el vigilante."
    vigilante=no
fi

# Las versiones que registre esta carpeta llevan la firma acordada (ajustes/publicacion.conf),
# no la identidad global de git de este equipo
firma=$(git_kit config --local user.email 2> /dev/null || true)
if ! firmar; then
    echo "Aviso: no pude fijar la firma de las versiones de esta carpeta (ajustes/publicacion.conf)."
elif [ "$firma" != "$(git_kit config --local user.email 2> /dev/null || true)" ]; then
    echo "Firma: las versiones de esta carpeta se registran como $(git_kit config user.name) <$(git_kit config user.email)>"
fi

[ -s "$FUENTE" ] || morir "no encuentro statusline.sh en $KIT"
if ! humo "$FUENTE"; then
    python3 "$KIT/pruebas/humo.py" "$FUENTE" || true
    morir "el script de esta carpeta no pasa la prueba rápida; no instalo nada"
fi
python3 "$KIT/herramientas/ajustes.py" estado "$AJUSTES" "$BLOQUE" "$(orden_script)" > /dev/null \
    || morir "no puedo leer $AJUSTES; hay que arreglarlo antes de instalar"

mkdir -p "$DEST"
if [ -e "$INSTALADO" ] && cmp -s "$FUENTE" "$INSTALADO"; then
    [ -x "$INSTALADO" ] || chmod 755 "$INSTALADO"
    echo "Script: ya estaba instalado y al día"
else
    # Lo que se va a reemplazar se guarda antes, salvo que ya esté en el historial
    if [ -s "$INSTALADO" ] && ! conocida "$INSTALADO"; then
        if con_historial; then
            guardada=$(apartar reemplazada "$INSTALADO")
        else
            guardada=$INSTALADO.reemplazado-$(huella "$INSTALADO" | cut -c1-12)
            [ -e "$guardada" ] || cp -p "$INSTALADO" "$guardada"
        fi
        echo "Script: la versión que había no estaba guardada; queda en $guardada"
    fi
    install -m 755 "$FUENTE" "$DEST/.statusline.sh.nuevo"
    mv -f "$DEST/.statusline.sh.nuevo" "$INSTALADO"
    echo "Script: instalado en $INSTALADO"
fi
if con_historial; then
    mkdir -p "$ESTADO"
    huella "$FUENTE" > "$ESTADO/sincronizado"
fi

if [ "$vigilante" = si ]; then
    python3 "$KIT/herramientas/ajustes.py" aplicar "$AJUSTES" "$BLOQUE" "$(orden_script)" "$(orden_vigilante)"
else
    python3 "$KIT/herramientas/ajustes.py" aplicar "$AJUSTES" "$BLOQUE" "$(orden_script)"
fi

if con_historial; then bash "$KIT/respaldar.sh" || true; fi
echo
exec bash "$KIT/verificar.sh"
