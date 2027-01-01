#!/usr/bin/env bash
# Vigilante del status line. Claude Code lo ejecuta al abrir cada sesión (hook SessionStart).
#
#   - Si falta el script instalado, lo restaura desde esta carpeta.
#   - Si el script instalado cambió, guarda esa versión (respaldar.sh) sin pisar nada.
#   - Si settings.json pierde la clave statusLine, pasa a usar otro programa o cambia sus
#     valores, avisa una vez y dice qué hacer. Nunca cambia settings.json por su cuenta.
#   - Si la copia externa o la remota se quedaron atrás respecto al historial, las actualiza
#     en segundo plano; si no pudo, lo dice una vez en la sesión siguiente.
#
# Es rápido y silencioso: solo habla cuando hay una novedad, y nunca interrumpe la sesión.
KIT=$(cd -- "$(dirname -- "${BASH_SOURCE[0]}")" 2> /dev/null && pwd -P) || exit 0
. "$KIT/herramientas/comun.sh" 2> /dev/null || exit 0
mkdir -p "$ESTADO" 2> /dev/null || exit 0
date +%s > "$ESTADO/ultima-vigilancia" 2> /dev/null
avisos=()

# 1. El script instalado
if [ ! -s "$INSTALADO" ]; then
    if [ -d "$DEST" ] && humo "$FUENTE" && install -m 755 "$FUENTE" "$DEST/.statusline.sh.nuevo" 2> /dev/null \
        && mv -f "$DEST/.statusline.sh.nuevo" "$INSTALADO" 2> /dev/null; then
        huella "$FUENTE" > "$ESTADO/sincronizado"
        avisos+=("faltaba el script y lo restauré desde el respaldo")
    else
        avisos+=("falta el script y no pude restaurarlo; ejecuta $KIT/instalar.sh")
    fi
elif ! cmp -s "$FUENTE" "$INSTALADO"; then
    # Cada pareja distinta (instalado, respaldo) se revisa una sola vez. Si justo hay otro
    # respaldo en marcha, se deja para la próxima sesión.
    pareja="$(huella "$INSTALADO") $(huella "$FUENTE")"
    if [ "$pareja" != "$(cat "$ESTADO/revisado" 2> /dev/null)" ]; then
        if nota=$(bash "$KIT/respaldar.sh" --breve --copia-aparte 2> /dev/null); then
            printf '%s\n' "$pareja" > "$ESTADO/revisado"
            [ -n "$nota" ] && avisos+=("$nota")
        fi
    fi
elif [ ! -x "$INSTALADO" ]; then
    chmod 755 "$INSTALADO" 2> /dev/null && avisos+=("el script había perdido el permiso de ejecución y se lo devolví")
fi

# 2. La clave statusLine: se revisa solo cuando settings.json cambia, y cada novedad se avisa una vez
if [ -f "$AJUSTES" ]; then
    visto= antes=
    [ -r "$ESTADO/clave" ] && read -r visto antes < "$ESTADO/clave"
    ahora_es=$(huella "$AJUSTES")
    if [ "$ahora_es" != "$visto" ]; then
        clave=$(python3 "$KIT/herramientas/ajustes.py" estado "$AJUSTES" "$BLOQUE" "$(orden_script)" 2> /dev/null \
            | sed -n 's/^statusLine=//p')
        clave=${clave:-ilegible}
        printf '%s %s\n' "$ahora_es" "$clave" > "$ESTADO/clave"
        if [ "$clave" != "$antes" ]; then
            case $clave in
                falta) avisos+=("settings.json ya no tiene la clave statusLine; para recuperarla ejecuta $KIT/instalar.sh") ;;
                otro) avisos+=("settings.json usa ahora otro programa como status line; para volver a este ejecuta $KIT/instalar.sh") ;;
                distinto) avisos+=("la clave statusLine tiene valores distintos de los guardados: $KIT/respaldar.sh los guarda y $KIT/instalar.sh vuelve a los guardados") ;;
            esac
        fi
    fi
fi

# 3. Las copias siguen al historial: si la externa o la remota se quedaron atrás, se actualizan
#    en segundo plano. Lo que ese trabajo no pudo hacer la vez anterior se cuenta ahora, una vez.
pendiente=$(cat "$ESTADO/aviso-copias" 2> /dev/null)
contado=$(cat "$ESTADO/aviso-copias-visto" 2> /dev/null)
if [ -n "$pendiente" ] && [ "$pendiente" != "$contado" ]; then
    printf '%s\n' "$pendiente" > "$ESTADO/aviso-copias-visto"
    avisos+=("$pendiente")
elif [ -z "$pendiente" ] && [ -n "$contado" ]; then
    printf '\n' > "$ESTADO/aviso-copias-visto"  # ya se arregló: un fallo futuro volverá a avisarse
fi
if con_historial; then
    atras=no
    if { [ -n "${STATUSLINE_COPIA_EXTERNA:-}" ] || [ -s "$ESTADO/copia-externa" ]; } \
        && [ "$(git_kit rev-parse HEAD 2> /dev/null)" != "$(cat "$ESTADO/copia-externa-version" 2> /dev/null)" ]; then
        atras=si
    fi
    if [ -n "$(remoto)" ] && ! remoto_al_dia; then atras=si; fi
    if [ "$atras" = si ]; then setsid bash "$KIT/respaldar.sh" --solo-copia < /dev/null > /dev/null 2>&1 & fi
fi

if [ ${#avisos[@]} -gt 0 ]; then
    texto=$(printf '%s; ' "${avisos[@]}")
    anotar "vigilante: ${texto%; }"
    python3 -c 'import json, sys; print(json.dumps({"systemMessage": "Status line: " + sys.argv[1]}, ensure_ascii=False))' \
        "${texto%; }" 2> /dev/null
fi
exit 0
