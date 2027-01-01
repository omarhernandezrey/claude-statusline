#!/usr/bin/env python3
"""Pruebas de la tabla a todo el ancho: columnas alineadas, barras iguales y uso del espacio.

    python3 pruebas/test_tabla.py [script]     (sin script prueba el de esta carpeta)"""
import os, re, sys, time
from concurrent.futures import ThreadPoolExecutor

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from comun import Checks, Runner, new_repo, payload, target, wide, workdir

W = workdir("tabla")
C = Checks("tabla")
run = Runner(target(), W)
PLAIN = f"{W}/personalProjects"  # sin repositorio
os.makedirs(PLAIN)
REPO, DIRTY = new_repo(f"{W}/repo"), new_repo(f"{W}/cambios", "develop")
LONG = new_repo(f"{W}/mi-proyecto-con-un-nombre-bastante-largo", "feature/autenticacion-con-google-y-microsoft")
for name in "abc":
    open(f"{DIRTY}/{name}.txt", "w").write("x")

# nombre: (json, palabra del esfuerzo, tokens, hay 5 h, hay semana, rama, es un caso normal)
SETS = {
    "contexto alto y semana": (payload("a", PLAIN, 84, 337000, week=(62, 78960)), "máximo", "337k", False, True, None, True),
    "repo y dos límites": (payload("b", REPO, five=(41, 8000), week=(62, 400000)), "máximo", "92k", True, True, "main", True),
    "sin datos": (payload("c", PLAIN, None, 0), "máximo", None, False, False, None, True),
    "repo sin límites": (payload("e", DIRTY), "máximo", "92k", False, False, "develop", True),
    "solo 5 horas, en rojo": (payload("f", DIRTY, 97, 990000, five=(91, 1500)), "máximo", "990k", True, False, "develop", True),
    "nombres largos": (payload("d", LONG, tok=1250000, five=(41, 8000), week=(62, 400000), model="Opus 5.6 (1M context)",
                               effort="xhigh", usd=1234.5, ms=86000000), "muy alto", "1,2M", True, True, "feature/", False),
}
for spec in SETS.values():  # llena la caché de git antes de medir
    run(spec[0], 156)
time.sleep(0.8)


def check(name, cols):
    blob, effort, tok, five, week, branch, normal = SETS[name]
    lines = run(blob, cols)
    tag = f"{name} a {cols} columnas"
    must = lambda ok, what: C.ok(ok, f"{tag}: {what}", lines)

    must(len(lines) == 3, "no son 3 líneas")
    widths = [wide(line) for line in lines]
    must(max(widths) <= cols - 4, f"se pasa del ancho: {max(widths)} > {cols - 4}")
    if lines[0].count("│") != 1:
        return None  # disposición angosta
    seps = {line.find("│") for line in lines}
    if not must(len(seps) == 1 and -1 not in seps, "el divisor no está en la misma columna"):
        return None
    sep = seps.pop()
    for line, a, b in zip(lines, ("Modelo", "Contexto", "5 horas"), ("Carpeta", "Costo", "Semana")):
        must(line.find(a) == 13, f"la etiqueta {a} no empieza en la columna 13")
        must(line[sep + 3:].startswith(b), f"la etiqueta {b} no empieza tras el divisor")
    bars = [[(m.start(), m.end()) for m in re.finditer(r"[━╸─]{3,}", line)] for line in lines]
    if not must([len(b) for b in bars] == [0, 1, 2], f"barras inesperadas {bars}"):
        return None
    (c0, c1), (f0, f1), (w0, w1) = bars[1][0], bars[2][0], bars[2][1]
    bar = c1 - c0
    must(c0 == f0 == 23 and c1 == f1, "las barras de contexto y de 5 horas no coinciden")
    must(w0 == sep + 12 and w1 - w0 == bar, "la barra semanal no mide lo mismo o no está en su columna")
    padded = [line.ljust(cols) for line in lines]
    for line, end in ((padded[1], c1), (padded[2], f1), (padded[2], w1)):
        must(re.fullmatch(r" (?:[ \d]{2}\d %|  —  )", line[end:end + 6]), f"porcentaje mal colocado: {line[end:end + 6]!r}")
    d1, d2 = c1 + 8, w1 + 8
    row3 = lines[2]
    level = 2 if "(en " in row3 else 1 if "reinicia" in row3 else 0 if "↻" in row3 else 1 if "Esfuerzo" in lines[0] else 0
    word = "reinicia " if level else "↻ "
    if normal:
        must("…" not in "".join(lines), "hay texto recortado")
        expect = [
            (0, d1, f"Esfuerzo {effort}" if level else effort),
            (1, d1, (f"{tok} tokens" if level else tok) if tok else " "),
            (2, d1, word if five else " "),
            (1, d2, ("Sesión ", "1 h 3 min")),
            (2, d2, word if week else " "),
        ]
        if branch:
            expect.append((0, d2, (f"Rama {branch}", branch)))
        for row, col, text in expect:
            must(padded[row][col - 2:col] == "  " and padded[row][col:].startswith(text),
                 f"fila {row + 1}: se esperaba {text!r} en la columna {col}")
        must(sep >= d1 + len(expect[0][2]) + 2, "el divisor pisa la columna de detalles")
        must(all(padded[r][sep - 2:sep + 3] == "  │  " for r in range(3)), "el divisor no tiene aire a los lados")
    must(max(widths) >= cols - 4 - 9, f"no aprovecha el ancho: {max(widths)} de {cols - 4}")
    if normal and branch and level and cols >= 156:
        must(re.search(r"todo confirmado|\d sin confirmar", lines[0]), "falta el estado de la rama")
    if name == "contexto alto y semana" and level == 2:
        must(max(widths) >= cols - 5, f"no llega al borde: {max(widths)} de {cols - 4}")
    return bar, level, sep


WIDTHS = range(90, 261)
jobs = [(name, cols) for name in SETS for cols in WIDTHS]
with ThreadPoolExecutor(8) as pool:
    results = dict(zip(jobs, pool.map(lambda job: check(*job), jobs)))
for name in SETS:
    got = {cols: results[name, cols] for cols in WIDTHS}
    tables = [cols for cols in WIDTHS if got[cols]]
    C.ok(tables and tables == list(range(tables[0], WIDTHS[-1] + 1)), f"{name}: la tabla no aparece y desaparece al ensanchar")
    levels = [got[c][1] for c in tables]
    C.ok(levels == sorted(levels), f"{name}: el detalle no disminuye al ensanchar")
    bars = {c: got[c][0] for c in (156, 200, 260)}
    C.ok(bars[156] < bars[200] < bars[260], f"{name}: las barras crecen con el ancho", bars)
    print(f"  {name:<24} tabla desde {tables[0]} columnas; barras a 156/200/260: {bars[156]}/{bars[200]}/{bars[260]}")

# La forma no cambia mientras el plazo siga en la misma clase (entre 1 y 5 horas)
same = set()
for secs in (3700, 10000, 17900):
    SETS["estable"] = (payload("b", REPO, five=(41, secs), week=(62, 400000)), "máximo", "92k", True, True, "main", True)
    same.add(check("estable", 156))
C.ok(len(same) == 1, "la tabla conserva su forma entre 1 h y 5 h de plazo", same)
C.done()
