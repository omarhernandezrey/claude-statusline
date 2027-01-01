#!/usr/bin/env bash
# Guarda el estado actual del status line para que no se pierda.
#
#   1. Si la versión instalada cambió y funciona, pasa a ser la de esta carpeta. Si no
#      funciona, o si aquí también hubo cambios, se guarda aparte sin pisar nada.
#   2. Guarda los valores actuales de la clave statusLine de settings.json.
#   3. Registra los cambios en el historial (git).
#   4. Actualiza la copia externa (otro disco; en WSL, tu carpeta de usuario de Windows) y la
#      copia remota (el repositorio de la carpeta, si tiene uno).
#
#   ./respaldar.sh                 uso normal
#   ./respaldar.sh --breve         solo dice lo que hizo, en una línea (lo usa el vigilante)
#   ./respaldar.sh --copia-aparte  hace las copias externa y remota en segundo plano
set -uo pipefail
KIT=$(cd -- "$(dirname -- "${BASH_SOURCE[0]}")" && pwd -P) || exit 1
. "$KIT/herramientas/comun.sh"

breve=no aparte=no solo_copia=no
for opcion in "$@"; do
    case $opcion in
        --breve) breve=si ;;
        --copia-aparte) aparte=si ;;
        --solo-copia) solo_copia=si breve=si ;;
        -h | --help) sed -n '2,13s/^# \{0,1\}//p' "$0"; exit 0 ;;
        *) echo "opción desconocida: $opcion (prueba --help)" >&2; exit 2 ;;
    esac
done
decir() { [ "$breve" = si ] || printf '%s\n' "$*"; }

# Un respaldo cada vez: el vigilante, si hay otro en marcha, no espera.
mkdir -p "$ESTADO" || exit 1
exec 9> "$ESTADO/candado"
if [ "$breve" = si ] && [ "$solo_copia" = no ]; then
    flock -n 9 || exit 75
else
    flock -w 60 9 || { echo "Hay otro respaldo en marcha; vuelve a intentarlo en un momento." >&2; exit 1; }
fi

notas=() tocados=()
nota() { notas+=("$1"); }

if [ "$solo_copia" = no ]; then
    # 1. Tres huellas: lo instalado, lo de esta carpeta y la última vez que coincidieron
    if [ -s "$INSTALADO" ]; then
        hi=$(huella "$INSTALADO") hk=$(huella "$FUENTE") hs=$(cat "$ESTADO/sincronizado" 2> /dev/null || true)
        # Sin ese apunte (carpeta recién recuperada) no se sabe cuál es más nueva: una versión
        # instalada que ya está en el historial no es una novedad; una desconocida se guarda aparte.
        if [ -z "$hs" ] && conocida "$INSTALADO"; then hs=$hi; fi
        if [ "$hi" = "$hk" ]; then
            :
        elif [ "$hk" = "$hs" ]; then  # solo cambió lo instalado
            if humo "$INSTALADO"; then
                cp -p "$INSTALADO" "$KIT/.statusline.sh.nuevo" && chmod 755 "$KIT/.statusline.sh.nuevo" \
                    && mv -f "$KIT/.statusline.sh.nuevo" "$FUENTE" && tocados+=(statusline.sh) \
                    && nota "guardé en el respaldo la nueva versión instalada"
            else
                apartar no-funciona "$INSTALADO" > /dev/null \
                    && nota "la versión instalada no funciona: la guardé aparte y el respaldo conserva la última buena (para volver a ella: $KIT/instalar.sh)"
            fi
        elif [ "$hi" = "$hs" ]; then  # solo cambió esta carpeta
            nota "la carpeta del respaldo tiene cambios sin instalar ($KIT/instalar.sh)"
        else  # cambiaron las dos
            apartar divergente "$INSTALADO" > /dev/null \
                && nota "lo instalado y la carpeta del respaldo cambiaron por separado: guardé aparte lo instalado, sin pisar nada"
        fi
        if [ "$(huella "$INSTALADO")" = "$(huella "$FUENTE")" ]; then huella "$FUENTE" > "$ESTADO/sincronizado"; fi
    else
        nota "no hay script instalado ($KIT/instalar.sh lo restaura)"
    fi

    # 2. Los valores de la clave statusLine (solo a mano: el vigilante avisa y no decide),
    #    si sigue siendo la nuestra y aquí no hay un cambio pendiente de ella
    if [ "$breve" = no ] && con_historial && git_kit diff --quiet HEAD -- ajustes/statusLine.json 2> /dev/null; then
        if [ "$(python3 "$KIT/herramientas/ajustes.py" capturar "$AJUSTES" "$BLOQUE" "$(orden_script)" 2> /dev/null)" = capturado ]; then
            tocados+=(ajustes/statusLine.json)
            nota "guardé los valores actuales de la clave statusLine"
        fi
    fi

    # 3. Historial: el vigilante solo registra lo que él mismo tocó; a mano se registra todo
    detalle=$(printf '%s\n' ${notas[@]+"${notas[@]}"})
    mensaje="Respaldo del status line ($(ahora))${detalle:+

$detalle}"
    if [ "$breve" = si ] && [ ${#tocados[@]} -eq 0 ]; then
        :
    elif [ "$breve" = si ] && confirmar "$mensaje" "${tocados[@]}"; then
        :
    elif [ "$breve" = no ] && confirmar "$mensaje"; then
        decir "Historial: nueva versión registrada"
    elif con_historial; then
        decir "Historial: sin cambios que registrar"
    else
        decir "Historial: esta copia no tiene git; no se registra nada"
    fi
fi

# 4. Copias fuera de esta carpeta: la externa (otro disco) y la remota (su repositorio)
destino=$(copia_externa)
url=$(remoto)
falta_externa=no falta_remota=no copias=()
if con_historial; then
    if [ -n "$destino" ] && ! espejo_al_dia "$destino"; then falta_externa=si; fi
    if [ -n "$url" ] && ! remoto_al_dia; then falta_remota=si; fi
fi
if [ "$aparte" = si ]; then
    if [ "$falta_externa" = si ] || [ "$falta_remota" = si ]; then
        setsid bash "$KIT/respaldar.sh" --solo-copia < /dev/null > /dev/null 2>&1 9>&- &
    fi
elif con_historial; then
    if [ -z "$destino" ]; then
        decir "Copia externa: no hay dónde hacerla (ver LEEME.md)"
    elif [ "$falta_externa" = no ]; then
        decir "Copia externa: al día ($destino)"
    elif espejo "$destino"; then
        decir "Copia externa: actualizada ($destino)"
    else
        copias+=("no pude actualizar la copia externa en $destino")
    fi
    if [ -n "$url" ]; then
        donde=$(sin_clave "$url")
        if publico_acordado "$url"; then donde="$donde, público"; fi
        codigo=0
        if [ "$falta_remota" = si ]; then subir || codigo=$?; fi
        case $falta_remota$codigo in
            no0) decir "Copia remota: al día ($donde)" ;;
            si0) decir "Copia remota: actualizada ($donde)" ;;
            si2) copias+=("la copia remota tiene versiones que este equipo no tiene: $KIT/actualizar.sh las trae") ;;
            si3) copias+=("el repositorio remoto ($donde) es público y no es el acordado en ajustes/publicacion.conf: no subo nada ahí") ;;
            si4) copias+=("no subo nada al repositorio ($donde): hay versiones firmadas con otro correo ($CORREOS_AJENOS) y ahí solo sale el de ajustes/publicacion.conf") ;;
            si5) copias+=("no pude subir a la copia remota ($donde): este equipo entra ahí como «$CUENTA_AJENA», que no puede escribir en ese repositorio; git está usando la clave de otra cuenta (ver «La copia remota» en LEEME.md)") ;;
            *) copias+=("no pude actualizar la copia remota ($donde): sin conexión, sin permiso o el repositorio no existe") ;;
        esac
    fi
    # Lo que falle en segundo plano no tiene a quién contárselo: queda apuntado para que el
    # vigilante lo diga una vez. A mano ya se ve en pantalla, así que se da por visto.
    pendiente=$(printf '%s; ' ${copias[@]+"${copias[@]}"})
    printf '%s\n' "${pendiente%; }" > "$ESTADO/aviso-copias"
    [ "$solo_copia" = si ] || printf '%s\n' "${pendiente%; }" > "$ESTADO/aviso-copias-visto"
    notas+=(${copias[@]+"${copias[@]}"})
fi

if [ ${#notas[@]} -gt 0 ]; then
    texto=$(printf '%s; ' "${notas[@]}")
    # Lo que se le cuenta al vigilante lo apunta él en el registro
    if [ "$breve" = si ] && [ "$solo_copia" = no ]; then
        printf '%s\n' "${texto%; }"
    else
        anotar "${texto%; }"
        [ "$breve" = si ] || printf 'Nota: %s\n' "${notas[@]}"
    fi
fi
exit 0
