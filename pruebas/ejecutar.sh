#!/usr/bin/env bash
# Ejecuta todas las pruebas del status line, a la vez (tarda alrededor de un minuto).
#
#   pruebas/ejecutar.sh [script]     sin script prueba el de esta carpeta
cd -- "$(dirname -- "${BASH_SOURCE[0]}")/.." || exit 1
salidas=${XDG_RUNTIME_DIR:-/tmp}/claude-statusline-pruebas/salidas
mkdir -p "$salidas" || exit 1
nombres=(lineas tabla clawd kit portable) procesos=() fallos=0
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
if [ "$fallos" -eq 0 ]; then echo "Todas las pruebas pasan."; else echo "Fallan $fallos de ${#nombres[@]} grupos de pruebas."; fi
[ "$fallos" -eq 0 ]
