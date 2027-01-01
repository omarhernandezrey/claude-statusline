# Status line de Claude Code, con Clawd

Mi status line para [Claude Code](https://claude.com/claude-code): tres líneas con etiquetas en
español y Clawd animado a la izquierda.

```
  ▗▄▄▄▄▄▄    Modelo    Fable 5.2         Esfuerzo máximo  │  Carpeta  personalProjects  Rama main  2 sin confirmar
 ▗▟▙███▟█▄   Contexto  ━━━━╸─────  46 %  184k tokens      │  Costo    US$ 17,06         Sesión 1 h 3 min
  ▐▜▀▀▀▜▜    5 horas   ━━╸───────  23 %  reinicia 22:33   │  Semana   ━━━━━━────  62 %  reinicia mañana 21:19
```

- **Línea 1:** modelo, esfuerzo, carpeta, rama de git y archivos sin confirmar.
- **Línea 2:** contexto usado (barra, porcentaje y tokens), costo y duración de la sesión.
- **Línea 3:** límite de 5 horas y límite semanal, con la hora en que se reinician.
- Datos reales: solo usa el JSON que Claude Code le pasa. Sin llamadas de red ni estimaciones.
- Verde por debajo de 60 %, amarillo de 60 a 84 %, rojo desde 85 %; «—» si un dato aún no llegó.
- Guarda los límites de uso (solo números, sin rutas ni sesiones) en `~/.local/state/claude-limites/limites.json`, para que un widget de escritorio los lea.
- Se adapta al ancho de la terminal. Clawd aparece desde 90 columnas y, con unas pocas más, la
  tabla de dos paneles.

## Instalación

Necesita Linux o WSL, `bash`, `git` y `python3` 3.9 o posterior. No instala nada más.

```bash
git clone https://github.com/omarhernandezrey/claude-statusline.git ~/personalProjects/claude-statusline
cd ~/personalProjects/claude-statusline
./instalar.sh
```

`instalar.sh` copia el script a `~/.claude/statusline.sh` y añade a `~/.claude/settings.json` la
clave `statusLine` y un vigilante (hook `SessionStart`), sin tocar ninguna otra clave y guardando
copia de lo que reemplaza. `./verificar.sh` dice si todo quedó bien.

## Qué más hay aquí

Además del script, la carpeta lo protege: historial de versiones, copias, un vigilante que lo
restaura si se pierde, un instalador de un solo archivo para llevarlo a otro equipo sin red y
las pruebas. Todo está explicado en [LEEME.md](LEEME.md).

## Si lo quieres para ti

Es mi configuración personal, publicada tal cual. La carpeta sube sus versiones a este
repositorio y las firma con mi nombre, así que, antes de ejecutar `./instalar.sh` en una copia
tuya, cambia `ajustes/publicacion.conf` (tu repositorio y tu firma, o déjalo sin esas líneas) y
quita o cambia el remoto (`git remote remove origin`).

Proyecto personal, sin relación con Anthropic. Claude Code y Clawd son de Anthropic.
