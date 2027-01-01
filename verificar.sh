#!/usr/bin/env bash
# Comprueba, sin cambiar nada, que el status line está sano y bien respaldado.
#
#   ./verificar.sh     sale con 0 si no hay ningún fallo (los avisos no cuentan)
set -uo pipefail
KIT=$(cd -- "$(dirname -- "${BASH_SOURCE[0]}")" && pwd -P) || exit 1
. "$KIT/herramientas/comun.sh"
fallos=0
bien() { printf '  [ OK  ] %s\n' "$*"; }
ojo() { printf '  [AVISO] %s\n' "$*"; }
mal() { printf '  [FALLA] %s\n' "$*"; fallos=$((fallos + 1)); }

echo "Status line de Claude Code: comprobación"
if ! command -v python3 > /dev/null 2>&1; then
    mal "falta python3: el status line no puede funcionar"
elif python3 -c 'import sys; sys.exit(sys.version_info < (3, 9))'; then
    bien "python3 $(python3 -c 'import platform; print(platform.python_version())')"
else
    mal "python3 es anterior a la versión 3.9"
fi

if [ ! -s "$INSTALADO" ]; then
    mal "no hay script instalado en $INSTALADO  ->  ./instalar.sh"
else
    [ -x "$INSTALADO" ] || mal "el script instalado no tiene permiso de ejecución  ->  ./instalar.sh"
    if cmp -s "$FUENTE" "$INSTALADO"; then
        bien "script instalado, idéntico al de esta carpeta ($INSTALADO)"
    else
        ojo "el script instalado es distinto del de esta carpeta  ->  ./respaldar.sh lo guarda; ./instalar.sh vuelve al de aquí"
    fi
    if salida=$(python3 "$KIT/pruebas/humo.py" "$INSTALADO" 2>&1); then
        bien "$salida"
    else
        mal "el script instalado no pasa la prueba rápida  ->  ./instalar.sh"
        printf '%s\n' "$salida" | sed 's/^/            /'
    fi
fi

if estado=$(python3 "$KIT/herramientas/ajustes.py" estado "$AJUSTES" "$BLOQUE" "$(orden_script)" "$(orden_vigilante)" 2>&1); then
    case $estado in
        *statusLine=ok*) bien "settings.json: statusLine ejecuta el script" ;;
        *statusLine=distinto*) ojo "settings.json: statusLine ejecuta el script con valores distintos de los guardados  ->  ./respaldar.sh los guarda; ./instalar.sh vuelve a los guardados" ;;
        *statusLine=otro*) mal "settings.json: statusLine ejecuta otro programa  ->  ./instalar.sh" ;;
        *) mal "settings.json: falta la clave statusLine  ->  ./instalar.sh" ;;
    esac
    ultima=
    if [ -s "$ESTADO/ultima-vigilancia" ]; then
        ultima=", última vez hace $(( ($(date +%s) - $(cat "$ESTADO/ultima-vigilancia")) / 60 )) min"
    fi
    case $(con_historial && echo completa)$estado in
        completa*vigilante=ok*) bien "vigilante registrado: revisa todo al abrir cada sesión$ultima" ;;
        completa*vigilante=distinto*) ojo "el vigilante está registrado con otra ruta  ->  ./instalar.sh" ;;
        completa*) ojo "el vigilante no está registrado (es opcional)  ->  ./instalar.sh" ;;
    esac
else
    mal "settings.json no se puede leer: $estado"
fi

if con_historial; then
    if [ -z "$(git_kit status --porcelain 2> /dev/null)" ]; then
        bien "historial: $(git_kit rev-list --count HEAD 2> /dev/null || echo 0) versiones registradas, sin cambios pendientes"
    else
        ojo "historial: hay cambios sin registrar en esta carpeta  ->  ./respaldar.sh"
    fi
    destino=$(copia_externa)
    if [ -z "$destino" ]; then
        ojo "copia externa: no hay dónde hacerla (ver LEEME.md)"
    elif espejo_al_dia "$destino"; then
        bien "copia externa al día ($destino)"
    else
        ojo "la copia externa no está al día ($destino)  ->  ./respaldar.sh"
    fi
    url=$(remoto)
    if [ -n "$url" ]; then
        donde=$(sin_clave "$url")
        if publico_acordado "$url"; then donde="$donde, público"; fi
        if remoto_al_dia; then
            bien "copia remota al día, según la última conexión ($donde)"
        else
            ojo "la copia remota no está al día ($donde)  ->  ./respaldar.sh"
        fi
    fi
    firma=$(publicacion correo)
    if [ -n "$firma" ] && [ "$(git_kit config user.email 2> /dev/null)" != "$firma" ]; then
        ojo "las versiones nuevas no llevarían la firma acordada en ajustes/publicacion.conf  ->  ./instalar.sh"
    fi
else
    ojo "esta es una copia suelta, sin historial: sirve para instalar; el vigilante y los respaldos funcionan desde la carpeta completa"
fi

if [ "$fallos" -eq 0 ]; then echo "Todo en orden."; else echo "Hay $fallos fallo(s): sigue las flechas para arreglarlos."; fi
[ "$fallos" -eq 0 ]
