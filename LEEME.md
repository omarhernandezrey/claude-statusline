# Status line de Claude Code

Esta carpeta guarda, versiona y protege el status line personalizado de Claude Code: tres
líneas con etiquetas en español y Clawd animado a la izquierda.

```
  ▗▄▄▄▄▄▄    Modelo    Fable 5.2         Esfuerzo máximo  │  Carpeta  personalProjects  Rama main  2 sin confirmar
 ▗▟▙███▟█▄   Contexto  ━━━━╸─────  46 %  184k tokens      │  Costo    US$ 17,06         Sesión 1 h 3 min
  ▐▜▀▀▀▜▜    5 horas   ━━╸───────  23 %  reinicia 22:33   │  Semana   ━━━━━━────  62 %  reinicia mañana 21:19
```

## Dónde está cada cosa

| Qué | Dónde |
|---|---|
| El script que ejecuta Claude Code | `~/.claude/statusline.sh` |
| La clave que lo activa | `statusLine` en `~/.claude/settings.json` |
| La versión guardada, su historial y las pruebas | esta carpeta (`~/personalProjects/claude-statusline`) |
| Segunda copia, fuera de Ubuntu | `claude-statusline-respaldo` en tu carpeta de usuario de Windows |

## Los tres comandos

| Comando | Para qué |
|---|---|
| `./verificar.sh` | Dice si todo está sano y respaldado. No cambia nada. |
| `./instalar.sh` | Instala o restaura: copia el script, deja la clave `statusLine` y el vigilante en `settings.json` sin tocar ninguna otra clave, y al final verifica. |
| `./respaldar.sh` | Guarda el estado actual: lo instalado, los valores de `statusLine`, el historial y la copia de Windows. |

Además hay un **vigilante** (`vigilar.sh`) que Claude Code ejecuta solo al abrir o reanudar una
sesión. Tarda unas centésimas de segundo, no dice nada si todo está bien y:

- restaura el script si falta;
- si el script instalado cambió y funciona, lo guarda aquí (la versión anterior queda en el
  historial); si no funciona, lo guarda aparte y conserva la última versión buena;
- avisa una vez si `settings.json` pierde la clave `statusLine`, pasa a usar otro programa o
  cambia sus valores. Nunca modifica `settings.json` por su cuenta;
- mantiene al día la copia de Windows.

Se quita con `./instalar.sh --quitar-vigilante` y se ve en Claude Code con `/hooks`.

## Si algo se pierde

| Qué pasó | Qué hacer |
|---|---|
| Se borró o se dañó `~/.claude/statusline.sh` | Nada: el vigilante lo restaura en la siguiente sesión. O ya mismo: `./instalar.sh` |
| `settings.json` perdió la clave `statusLine` | `./instalar.sh` |
| Se perdió toda la carpeta `~/.claude` | `./instalar.sh` |
| Se perdió esta carpeta | Desde la copia de Windows: `bash /mnt/c/Users/<tu usuario>/claude-statusline-respaldo/instalar.sh` (la recupera con su historial y lo instala todo) |
| Se perdió Ubuntu entero | En el Ubuntu nuevo, el mismo comando de la fila anterior |
| Un cambio no te gustó | Ver «Volver a una versión anterior» |

La copia de Windows no necesita nada instalado para restaurar el script: basta `bash`. Para
recuperar también el historial hace falta `git`.

## Cambiar el diseño

1. Edita `statusline.sh` **en esta carpeta** (no el de `~/.claude`).
2. `pruebas/ejecutar.sh` (todas las pruebas, algo más de un minuto).
3. `./instalar.sh` (lo instala, lo registra en el historial y actualiza la copia de Windows).

Si alguien edita directamente `~/.claude/statusline.sh`, no se pierde: el vigilante o
`./respaldar.sh` traen ese cambio aquí, siempre que pase la prueba rápida.

Regla del script: el programa en Python va dentro de comillas simples de bash, así que **no
puede haber ninguna comilla simple dentro**, ni en comentarios.

## Volver a una versión anterior

```bash
git log --oneline -- statusline.sh            # lista de versiones
git show <versión>:statusline.sh > statusline.sh
./instalar.sh
```

El historial incluye las versiones anteriores del diseño. Las versiones que se apartan sin
instalar (una que no funcionaba, o una que chocaba con cambios de esta carpeta) quedan en
`apartadas/`. Tras volver a una versión muy antigua conviene abrir una sesión nueva.

## Qué muestra y con qué reglas

- **Línea 1:** modelo, esfuerzo, carpeta, rama de git y archivos sin confirmar.
- **Línea 2:** contexto usado (barra, porcentaje, tokens), costo y duración de la sesión.
- **Línea 3:** límite de 5 horas y límite semanal (barra, porcentaje y cuándo se reinicia).
- Solo usa el JSON que Claude Code envía por la entrada estándar. Sin llamadas de red ni
  estimaciones: es el uso real.
- Colores por uso: verde por debajo de 50 %, amarillo de 50 a 79 %, rojo desde 80 %.
- Si un dato aún no llegó muestra «—», nunca un 0 inventado.
- Se ajusta al ancho (`COLUMNS`) dejando 4 columnas libres. Con 90 columnas o más aparece
  Clawd; con unas pocas más, la tabla de dos paneles; por debajo, una disposición compacta.
- La rama de git se guarda en caché por sesión; git nunca frena el dibujo.
- Clawd: forma y colores oficiales, 18 escenas, un cuadro por segundo
  (`refreshInterval: 1`); se pone en alerta cuando algún medidor llega al 80 %.

## Refuerzos del propio script

- Si falta `python3` lo dice en una línea en vez de quedar en blanco.
- Si algo falla por dentro, muestra una línea de «modo seguro» con el modelo y deja el detalle
  en `error.log` dentro de su carpeta de caché; nunca termina con error.
- Todas las consultas a git van en un proceso aparte: el script espera como mucho un cuarto
  de segundo, aunque el repositorio sea enorme o git se quede colgado.
- Ignora los archivos de caché dañados y la entrada vacía o mal formada.
- Escribe la salida de una sola vez y tolera que Claude Code cancele la ejecución.

## Pruebas

| Archivo | Qué comprueba |
|---|---|
| `pruebas/humo.py` | Prueba rápida con tres ejemplos: uso bajo, uso alto y sin límites. Con `--mostrar` enseña la salida. La usan los comandos para no dar por buena una versión que no funciona. |
| `pruebas/test_lineas.py` | Contenido, colores, anchos de 20 a 261 columnas, caché de git, entradas raras y refuerzos. |
| `pruebas/test_tabla.py` | La tabla: columnas alineadas, barras iguales y uso del ancho, de 90 a 260 columnas. |
| `pruebas/test_clawd.py` | La forma, los colores y todos los cuadros de Clawd. |
| `pruebas/test_kit.py` | `instalar`, `respaldar`, `verificar` y el vigilante, en un entorno aislado que no toca la instalación real. |

`pruebas/ejecutar.sh` las lanza todas a la vez. Trabajan en la carpeta temporal del usuario
(`$XDG_RUNTIME_DIR/claude-statusline-pruebas`), que el sistema vacía al reiniciar.

`herramientas/termpng.py ejemplos salida.png` dibuja los tres ejemplos en una imagen, para
revisar un cambio con los ojos (necesita el paquete Pillow de Python).

## La copia externa

`./respaldar.sh` deja en la carpeta de Windows los archivos listos para usar y el historial
completo en un solo archivo (`claude-statusline.bundle`). Para cambiar el lugar, escribe la
ruta en `.estado/copia-externa`; para no hacerla, define la variable
`STATUSLINE_COPIA_EXTERNA` vacía. No se usa OneDrive ni ningún servicio de red.

## Límites

- Las dos copias están en el mismo equipo. Si se pierde el disco entero, se pierden las dos.
- El vigilante se registra en `settings.json`: si ese archivo se borra o se daña entero, el
  vigilante tampoco se ejecuta. `./instalar.sh` lo repone todo.
- De `settings.json` solo se guarda la clave `statusLine`; el resto del archivo no se copia.
- El vigilante busca esta carpeta por su ruta. Si la mueves o le cambias el nombre, ejecuta
  `./instalar.sh` desde su nuevo lugar para que vuelva a encontrarla.
- La carpeta `.estado/` son apuntes de esta máquina y no va al historial.
