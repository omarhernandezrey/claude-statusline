#!/usr/bin/env python3
"""Convierte la salida del status line (texto con códigos ANSI) en una imagen PNG, dibujando
los bloques como lo hace la terminal. Sirve para revisar con los ojos un cambio de diseño.

    termpng.py ejemplos <salida.png> [script] [columnas]   los tres ejemplos de la prueba rápida
    termpng.py captura  <salida.png> <archivo>...          archivos de texto con códigos ANSI
    termpng.py cuadros  <prefijo> [script] [escenas]       hojas con todos los cuadros de Clawd

Sin script usa el de esta carpeta. Necesita el paquete Pillow (PIL); si no está, lo dice y
termina: no instala nada. Con SIM256=1 pinta los colores como en una terminal de 256 colores."""
import json, os, re, subprocess, sys, time

try:
    from PIL import Image, ImageDraw, ImageFont
except ImportError:
    sys.exit("termpng: falta el paquete Pillow (PIL) de Python; sin él no se pueden crear imágenes")

KIT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, os.path.join(KIT, "pruebas"))
from comun import payload, source, workdir  # noqa: E402

BG, FG = (12, 12, 12), (204, 204, 204)
BASIC = [(12, 12, 12), (197, 15, 31), (19, 161, 14), (193, 156, 0), (0, 55, 218), (136, 23, 152), (58, 150, 221),
         (204, 204, 204), (118, 118, 118), (231, 72, 86), (22, 198, 12), (249, 241, 165), (59, 120, 255),
         (180, 0, 158), (97, 214, 214), (242, 242, 242)]
QUADS = " ▘▝▀▖▌▞▛▗▚▐▜▄▙▟█"


def rgb256(n):
    if n < 16:
        return BASIC[n]
    if n >= 232:
        return (8 + 10 * (n - 232),) * 3
    n -= 16
    return tuple(0 if v == 0 else 55 + 40 * v for v in (n // 36, n // 6 % 6, n % 6))


def to256(color):
    """El color de 256 más cercano, como lo convierte una terminal sin color verdadero."""
    r, g, b = color
    if r == g == b:
        return rgb256(16 if r < 8 else 231 if r > 248 else round((r - 8) / 247 * 24) + 232)
    return rgb256(16 + 36 * round(r / 255 * 5) + 6 * round(g / 255 * 5) + round(b / 255 * 5))


def cells(line):
    """Lista de (carácter, color de letra, color de fondo, negrita)."""
    fg, bg, bold, out = FG, None, False, []
    for code, ch in re.findall(r"\x1b\[([0-9;]*)m|([^\x1b])", line):
        if ch:
            out.append((ch, fg, bg, bold))
            continue
        p = [int(v) if v else 0 for v in code.split(";")]
        i = 0
        while i < len(p):
            v = p[i]
            if v == 0:
                fg, bg, bold = FG, None, False
            elif v == 1:
                bold = True
            elif v == 22:
                bold = False
            elif v in (38, 48) and i + 2 < len(p):
                if p[i + 1] == 5:
                    color, i = rgb256(p[i + 2]), i + 2
                else:
                    color, i = tuple(p[i + 2:i + 5]), i + 4
                    if os.environ.get("SIM256"):
                        color = to256(color)
                if v == 38:
                    fg = color
                else:
                    bg = color
            elif v == 39:
                fg = FG
            elif v == 49:
                bg = None
            elif 30 <= v <= 37:
                fg = BASIC[v - 30]
            elif 90 <= v <= 97:
                fg = BASIC[v - 82]
            i += 1
    return out


def paint(d, x, y, W, H, line, font, bold_font):
    for ch, fg, bg, bold in cells(line):
        if bg:
            d.rectangle((x, y, x + W - 1, y + H - 1), fill=bg)
        if ch in QUADS and ch != " ":
            mask = QUADS.index(ch)
            for bit, (qx, qy) in enumerate(((0, 0), (1, 0), (0, 1), (1, 1))):
                if mask >> bit & 1:
                    d.rectangle((x + qx * W // 2, y + qy * H // 2, x + (qx + 1) * W // 2 - 1 + (W % 2) * qx,
                                 y + (qy + 1) * H // 2 - 1), fill=fg)
        elif ch == "━":
            d.rectangle((x, y + H // 2 - 1, x + W - 1, y + H // 2 + 1), fill=fg)
        elif ch == "╸":
            d.rectangle((x, y + H // 2 - 1, x + W // 2 - 1, y + H // 2 + 1), fill=fg)
        elif ch == "─":
            d.rectangle((x, y + H // 2, x + W - 1, y + H // 2), fill=fg)
        elif ch == "│":
            d.rectangle((x + W // 2, y, x + W // 2, y + H - 1), fill=fg)
        elif ch != " ":
            d.text((x, y), ch, font=bold_font if bold else font, fill=fg)
        x += W


def fonts(size):
    base = "/usr/share/fonts/truetype/dejavu/DejaVuSansMono"
    try:
        return ImageFont.truetype(base + ".ttf", size), ImageFont.truetype(base + "-Bold.ttf", size)
    except OSError:  # sin esa fuente: la básica de Pillow (las letras salen más pequeñas)
        return ImageFont.load_default(), ImageFont.load_default()


def render(blocks, out, titles=None):
    """Una imagen con varios bloques de líneas, uno debajo de otro."""
    W, H = 9, 18
    font, bold = fonts(14)
    cols = max((len(cells(line)) for block in blocks for line in block), default=1)
    head = H + 4 if titles else 0
    img = Image.new("RGB", (cols * W + 8, sum(len(b) * H + 10 + head for b in blocks) + 4), BG)
    d = ImageDraw.Draw(img)
    y = 4
    for n, block in enumerate(blocks):
        if titles:
            d.text((4, y), titles[n], font=font, fill=(118, 118, 118))
            y += head
        for line in block:
            paint(d, 4, y, W, H, line, font, bold)
            y += H
        y += 10
    img.save(out)
    print(out, img.size)


def examples(out, script, cols):
    work = workdir("imagen")
    env = {**os.environ, "XDG_RUNTIME_DIR": work, "COLUMNS": str(cols)}
    cases = {
        "uso bajo": payload("bajo", KIT, 12, 48000, five=(23.5, 7200), week=(41.2, 300000)),
        "uso alto (más de 80 %)": payload("alto", KIT, 85, 340000, five=(91, 7200), week=(79.9, 300000)),
        "sin rate_limits": payload("sin", KIT, None, 0),
    }
    blocks = []
    for data in cases.values():
        for _ in range(2):  # la segunda vez ya tiene la rama de git en caché
            r = subprocess.run(["bash", script], input=json.dumps(data), env=env, capture_output=True, text=True)
            time.sleep(0.4)
        blocks.append(r.stdout.splitlines())
    render(blocks, out, [f"{name} · {cols} columnas" for name in cases])


def frames(prefix, script, only):
    ns = {}
    exec(source(script), ns)
    W, H = 10, 20
    font, _ = fonts(15)
    scenes = list(ns["SCENES"].items()) + [("fiesta", ns["fiesta"](2027)), ("ALERTA", ns["ALERT"]), ("pausa", ns["PAUSE"])]
    rows = []
    for name, seq in scenes:
        if only and name not in only:
            continue
        rows += [(name if i == 0 else "", seq[i:i + 8]) for i in range(0, len(seq), 8)]
    rowh, per = 3 * H + 12, 11
    for part in range(0, len(rows), per):
        chunk = rows[part:part + per]
        img = Image.new("RGB", (100 + 8 * 14 * W, rowh * len(chunk)), BG)
        d = ImageDraw.Draw(img)
        for r, (name, seq) in enumerate(chunk):
            d.text((4, r * rowh + 22), name, font=font, fill=(150, 150, 150))
            for j, frame in enumerate(seq):
                x0 = 100 + j * 14 * W
                d.rectangle((x0 - 3, r * rowh + 3, x0 - 3, r * rowh + 3 * H + 8), fill=(40, 40, 40))
                for k, line in enumerate(ns["draw"](frame)):
                    paint(d, x0, r * rowh + 6 + k * H, W, H, line, font, font)
        img.save(f"{prefix}{part // per + 1}.png")
        print(f"{prefix}{part // per + 1}.png", img.size)


def main(argv):
    default = os.path.join(KIT, "statusline.sh")
    if len(argv) >= 2 and argv[0] == "ejemplos":
        return examples(argv[1], argv[2] if len(argv) > 2 else default, int(argv[3]) if len(argv) > 3 else 156)
    if len(argv) >= 3 and argv[0] == "captura":
        return render([open(name, encoding="utf-8").read().split("\n") for name in argv[2:]], argv[1])
    if len(argv) >= 2 and argv[0] == "cuadros":
        return frames(argv[1], argv[2] if len(argv) > 2 else default, argv[3].split(",") if len(argv) > 3 else None)
    sys.exit(__doc__)


main(sys.argv[1:])
