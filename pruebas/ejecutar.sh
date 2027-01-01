#!/usr/bin/env bash
# Ejecuta todas las pruebas del status line, a la vez (tarda alrededor de un minuto).
#
#   pruebas/ejecutar.sh [script]     sin script prueba el de esta carpeta
cd -- "$(dirname -- "${BASH_SOURCE[0]}")/.." || exit 1
salidas=${XDG_RUNTIME_DIR:-/tmp}/claude-statusline-pruebas/salidas
mkdir -p "$salidas" || exit 1
# La batería nunca debe tocar el archivo real de límites: se anota cómo está antes y se compara al final.
# Todos los grupos corren con un XDG_STATE_HOME temporal (el de limites usa uno propio por caso).
real=${XDG_STATE_HOME:-}
[[ $real = /* ]] || real=$HOME/.local/state
real=$real/claude-limites/limites.json
huella() { if [ -e "$real" ]; then echo "$(stat -c '%y' -- "$real") $(sha256sum < "$real")"; else echo ausente; fi; }
antes=$(huella)
XDG_STATE_HOME=$(mktemp -d "${salidas%/salidas}/estado.XXXXXX") || exit 1
export XDG_STATE_HOME
nombres=(lineas tabla clawd kit portable limites) procesos=() fallos=0
for nombre in "${nombres[@]}"; do
    if [ "$nombre" = kit ] || [ "$nombre" = portable ]; then
        python3 "pruebas/test_$nombre.py" > "$salidas/$nombre.txt" 2>&1 &
    else
        python3 "pruebas/test_$nombre.py" "$@" > "$salidas/$nombre.txt" 2>&1 &
    fi
    procesos+=($!)
done
for i in "${!procesos[@]}"; do
    wait "${procesos[$i]}" || fallos=$((fallos + 1))
    tail -n 25 "$salidas/${nombres[$i]}.txt"
done
rmdir -- "$XDG_STATE_HOME" 2> /dev/null || true
if [ "$(huella)" != "$antes" ]; then
    # Aviso y no fallo: con Claude Code abierto, la barra real escribe ese archivo mientras corre la batería.
    echo "AVISO: $real cambió durante la batería (lo normal es que lo escribiera una sesión abierta de Claude Code)."
fi
if [ "$fallos" -eq 0 ]; then echo "Todas las pruebas pasan."; else echo "Fallan $fallos comprobaciones o grupos de pruebas (de ${#nombres[@]} grupos)."; fi
[ "$fallos" -eq 0 ]
