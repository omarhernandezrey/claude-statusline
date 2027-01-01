#!/usr/bin/env python3
"""Pruebas de Clawd: forma oficial, cuadros limpios y línea de tiempo.

    python3 pruebas/test_clawd.py [script]     (sin script prueba el de esta carpeta)"""
import calendar, os, sys

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from comun import Checks, plain, source, target

C = Checks("Clawd")
ns = {}
exec(source(target()), ns)
F, draw, paint = ns["F"], ns["draw"], ns["paint"]
clean = lambda rows: [plain(r) for r in rows]

# 1. La pose de frente es, carácter por carácter, la de la pantalla de bienvenida de Claude Code
#    (captura real de la versión 2.1.358), con los ojos como fondo negro dentro de la cabeza.
BANNER = [" ▐▛███▛█", "▝▜██████▀", " ▝▝   ▝▝"]
front = [r.rstrip() for r in clean(draw(F(0, 0)))]
C.ok(front == BANNER, "pose de frente idéntica a la bienvenida", front)
raw = draw(F(0, 0))[0]
C.ok(";48;2;0;0;0m▛" in raw, "los ojos son fondo negro", repr(raw))
C.ok("38;2;215;119;87" in raw, "el cuerpo usa el naranja oficial rgb(215,119,87)", repr(raw))

# 2. Las 18 filas de las poses de giro que trae el programa salen del mismo modelo
OFFICIAL = ("   ▛██▌  |  ▐████  |   ███▌  |  ▘▘  ▘▘ |  ▐█▛█▜  |   ▘  ▘  |  ▛██▛█▌ |   ▐██   | ▐▛███▜█ |  ▐▜▛██  "
            "| ▝█████▛ |  █████▌ | ▐█▜██▛█ |   ▝ ▝   |   ██▛▌  | ▐██████ |  █▛██▛▌ |  ▝▝ ▝▝  ").split("|")
assert len(OFFICIAL) == 18 and all(len(r) == 9 for r in OFFICIAL)
mine = {r[:9] for t in range(18) for r in clean(draw(F(0, 0, t)))}
C.ok(not [r for r in OFFICIAL if r not in mine], "se reproducen las 18 filas oficiales de giro",
     [r for r in OFFICIAL if r not in mine])
C.ok(not mine - set(OFFICIAL) - {b.ljust(9) for b in BANNER}, "el giro no inventa filas propias")

# 3. Todos los cuadros: 3 líneas de 13 columnas, sin mezclas imposibles ni letras tapadas
scenes = {**ns["SCENES"], "fiesta": ns["fiesta"](2027), "ALERTA": ns["ALERT"], "pausa": ns["PAUSE"]}
allowed = set(ns["QUADS"]) | set(map(chr, range(33, 127))) | set("¡Í")
frames = 0
for name, seq in scenes.items():
    for n, frame in enumerate(seq):
        frames += 1
        rows = clean(draw(frame))
        C.ok(len(rows) == 3 and all(len(r) == 13 for r in rows), f"{name} {n}: 3 líneas de 13 columnas", rows)
        C.ok(set("".join(rows)) <= allowed, f"{name} {n}: solo bloques y letras comunes", rows)
        px, letters = paint(frame)
        mixes = []
        for line in range(3):
            for cell in range(11):
                quad = [px.get((2 * cell + dx, 2 * line + dy)) for dy in (0, 1) for dx in (0, 1)]
                inks = {q for q in quad if q}
                if len(inks) > 2 or (len(inks) == 2 and None in quad) or (inks and (cell, line) in letters):
                    mixes.append((cell, line, quad))
        C.ok(not mixes, f"{name} {n}: cada celda se puede dibujar", mixes)
        C.ok(all(0 <= cell < 11 and 0 <= line < 3 for cell, line in letters), f"{name} {n}: letras dentro del lienzo")
    C.ok(name == "ALERTA" or seq[-1][0] == 2, f"{name}: acaba en el centro")

# 4. Línea de tiempo: cada vuelta pasa por todas las escenas una vez y en orden distinto
for label, day, party in (("día normal", (2027, 3, 1, 17), False), ("fin de año", (2026, 12, 31, 17), True)):
    base = calendar.timegm((*day, 0, 0))
    sc = dict(ns["SCENES"])
    if party:
        sc["fiesta"] = ns["fiesta"](2027)
    n = sum(len(v) + len(ns["PAUSE"]) for v in sc.values())
    start = (base // n + 1) * n
    laps = [[ns["calm_frame"](start + k * n + i) for i in range(n)] for k in range(2)]
    want = sorted((f for v in sc.values() for f in v + ns["PAUSE"]), key=repr)
    C.ok(all(sorted(lap, key=repr) == want for lap in laps), f"{label}: cada vuelta contiene todas las escenas")
    C.ok(laps[0] != laps[1], f"{label}: el orden cambia de una vuelta a otra")
C.ok(ns["clawd_rows"](True, 0) == draw(ns["ALERT"][0]), "con un medidor en rojo sale la escena de alerta")
print(f"  {len(scenes) - 2} escenas más alerta y pausa, {frames} cuadros")
C.done()
