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
| Copia externa, en otro disco | En WSL, `claude-statusline-respaldo` en tu carpeta de usuario de Windows. En otros equipos, la ruta que elijas (ver «La copia externa»). |
| Copia remota, fuera del equipo | El repositorio de GitHub de esta carpeta (`git remote get-url origin`). Es público. |

## Límites para el widget de escritorio

Además de pintar la barra, el script guarda los límites de uso (5 horas y semana) en
`${XDG_STATE_HOME:-~/.local/state}/claude-limites/limites.json` (carpeta 0700, archivo 0600), para
que un widget los lea. Contiene solo números: por ventana `used_percentage`, `resets_at` y
`observed_at`, más `version` y `written_at`; ni rutas, ni sesión, ni carpeta de trabajo. Con varias
sesiones abiertas se queda con el dato más reciente de cada ventana. Solo escribe si la sesión trae
`transcript_path` (de ahí sale `observed_at`), y lo hace de forma atómica y sin tocar la salida de la barra.
Si hay varias cuentas de Claude en el mismo equipo, comparten este archivo.

## Los tres comandos

| Comando | Para qué |
|---|---|
| `./verificar.sh` | Dice si todo está sano y respaldado. No cambia nada. |
| `./instalar.sh` | Instala o restaura: copia el script, deja la clave `statusLine` y el vigilante en `settings.json` sin tocar ninguna otra clave, y al final verifica. |
| `./respaldar.sh` | Guarda el estado actual: lo instalado, los valores de `statusLine`, el historial, la copia externa y la copia remota. |
| `./actualizar.sh` | Trae la versión más nueva del repositorio remoto (la de otro equipo) y la instala, sin perder lo hecho aquí. |
| `./portar.sh` | Prepara un archivo único para llevar todo esto a otro equipo, con su prompt para Claude Code. |

Además hay un **vigilante** (`vigilar.sh`) que Claude Code ejecuta solo al abrir o reanudar una
sesión. Tarda unas centésimas de segundo, no dice nada si todo está bien y:

- restaura el script si falta;
- si el script instalado cambió y funciona, lo guarda aquí (la versión anterior queda en el
  historial); si no funciona, lo guarda aparte y conserva la última versión buena;
- avisa una vez si `settings.json` pierde la clave `statusLine`, pasa a usar otro programa o
  cambia sus valores. Nunca modifica `settings.json` por su cuenta;
- mantiene al día la copia externa y la remota, en segundo plano; si no pudo, lo dice una vez
  en la sesión siguiente.

Se quita con `./instalar.sh --quitar-vigilante` y se ve en Claude Code con `/hooks`.

## Si algo se pierde

| Qué pasó | Qué hacer |
|---|---|
| Se borró o se dañó `~/.claude/statusline.sh` | Nada: el vigilante lo restaura en la siguiente sesión. O ya mismo: `./instalar.sh` |
| `settings.json` perdió la clave `statusLine` | `./instalar.sh` |
| Se perdió toda la carpeta `~/.claude` | `./instalar.sh` |
| Se perdió esta carpeta | Desde la copia externa: `bash <copia externa>/instalar.sh` (en WSL, `/mnt/c/Users/<tu usuario>/claude-statusline-respaldo`). La recupera con su historial y lo instala todo. |
| Se perdió el sistema entero | En el sistema nuevo, el mismo comando de la fila anterior |
| Se perdió el equipo | Desde el repositorio remoto: `git clone <dirección> ~/personalProjects/claude-statusline` y, dentro, `./instalar.sh` |
| Un cambio no te gustó | Ver «Volver a una versión anterior» |

La copia externa no necesita nada instalado para restaurar el script: bastan `bash` y
`python3`. Para recuperar también el historial hace falta `git`.

## Cambiar el diseño

1. Edita `statusline.sh` **en esta carpeta** (no el de `~/.claude`).
2. `pruebas/ejecutar.sh` (todas las pruebas, algo más de un minuto).
3. `./instalar.sh` (lo instala, lo registra en el historial, actualiza las copias y lo publica
   en el repositorio).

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
instalar (una que no funcionaba, una que chocaba con cambios de esta carpeta o un status line
ajeno que se reemplazó) quedan en `apartadas/`: no entran en el historial, para que no se
publiquen, y se copian a la copia externa. Tras volver a una versión muy antigua conviene
abrir una sesión nueva.

## Qué muestra y con qué reglas

- **Línea 1:** modelo, esfuerzo, carpeta, rama de git y archivos sin confirmar.
- **Línea 2:** contexto usado (barra, porcentaje, tokens), costo y duración de la sesión.
- **Línea 3:** límite de 5 horas y límite semanal (barra, porcentaje y cuándo se reinicia).
- Solo usa el JSON que Claude Code envía por la entrada estándar. Sin llamadas de red ni
  estimaciones: es el uso real.
- Colores por uso: verde por debajo de 60 %, amarillo de 60 a 84 %, rojo desde 85 %.
- Si un dato aún no llegó muestra «—», nunca un 0 inventado.
- Se ajusta al ancho (`COLUMNS`) dejando 4 columnas libres. Con 90 columnas o más aparece
  Clawd; con unas pocas más, la tabla de dos paneles; por debajo, una disposición compacta.
- La rama de git se guarda en caché por sesión; git nunca frena el dibujo.
- Clawd: forma y colores oficiales, 18 escenas, un cuadro por segundo
  (`refreshInterval: 1`); se pone en alerta cuando algún medidor llega al 85 %.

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
| `pruebas/test_limites.py` | El archivo de límites para el widget: permisos, esquema, reglas de fusión, umbral de 30 s, 20 procesos a la vez, muertes con SIGKILL y salida idéntica a la versión sin guardado. |
| `pruebas/test_kit.py` | `instalar`, `respaldar`, `verificar` y el vigilante, en un entorno aislado que no toca la instalación real. |
| `pruebas/test_portable.py` | `portar`, el instalador portátil, `actualizar` y la copia remota, con equipos y repositorio de mentira. |

`pruebas/ejecutar.sh` las lanza todas a la vez (con un `XDG_STATE_HOME` temporal) y comprueba que el archivo real de límites no cambie. Trabajan en la carpeta temporal del usuario
(`$XDG_RUNTIME_DIR/claude-statusline-pruebas`), que el sistema vacía al reiniciar.

`herramientas/termpng.py ejemplos salida.png` dibuja los tres ejemplos en una imagen, para
revisar un cambio con los ojos (necesita el paquete Pillow de Python).

## La copia externa

`./respaldar.sh` deja en otra carpeta los archivos listos para usar y el historial completo
en un solo archivo (`claude-statusline.bundle`). En WSL el lugar se elige solo: tu carpeta de
usuario de Windows. En otros equipos no hay copia externa hasta que escribas una ruta en
`.estado/copia-externa` (lo ideal es otro disco). Para no hacerla, define la variable
`STATUSLINE_COPIA_EXTERNA` vacía.

## La copia remota

Si esta carpeta tiene un repositorio remoto (`origin`), `./respaldar.sh`, `./instalar.sh` y
el vigilante suben ahí cada versión nueva, sin hacer preguntas y sin pisar nunca lo que haya
en el remoto. Es la única copia que sobrevive a la pérdida del equipo.

**El repositorio es público** (lo dice `ajustes/publicacion.conf`): cualquiera puede leerlo y
cada versión que se registra aquí se publica sola. Por eso:

- Se publica todo lo que está en el historial: el script, estas herramientas, las pruebas y la
  documentación. No pongas en esta carpeta nada que no deba verse.
- No se publican `.estado/` (los apuntes de esta máquina), `apartadas/` (versiones que nadie
  ha revisado) ni `portable/`.
- Las versiones se firman con el nombre y el correo de `ajustes/publicacion.conf` (la dirección
  privada que da GitHub), no con la identidad global de git del equipo. `instalar.sh` lo fija
  solo en este repositorio, y no se sube nada si alguna versión lleva otro correo.
- Solo se sube al repositorio acordado en ese archivo. A cualquier otro repositorio público de
  GitHub no se sube nada y se avisa.
- Si otro equipo subió una versión, este lo dice y `./actualizar.sh` la trae y la instala.
- Nada se descarga ni se instala solo: traer versiones es siempre una orden tuya.
- Si git usa en el equipo la clave SSH de otra cuenta (por ejemplo, una regla global
  `core.sshCommand` para el trabajo), la subida se rechaza y el aviso dice con qué cuenta
  entró. Se corrige solo para esta carpeta, sin tocar la regla global:
  `git config --local core.sshCommand 'ssh -i ~/.ssh/<clave de la cuenta dueña> -o IdentitiesOnly=yes'`.
  Para probar si un equipo puede subir, sin subir nada: `git push --dry-run origin HEAD`.
- Para dejar de publicar, haz privado el repositorio en GitHub: todo sigue funcionando. Para
  dejar de subir: `git remote remove origin`, o define `STATUSLINE_SIN_REMOTO`.

## Llevarlo a otro equipo

Con el repositorio público basta clonarlo y ejecutar `./instalar.sh` (ver `README.md`). Para
hacerlo sin red, o para que Claude Code lo haga y lo compruebe todo en el otro equipo,
`./portar.sh` crea en `portable/` (y en la copia externa) dos archivos:

- `claude-statusline-portable.sh`: un instalador de un solo archivo, sin red, con esta
  carpeta y todo su historial dentro. `bash claude-statusline-portable.sh` la recrea en el
  otro equipo y lo instala todo; si allí ya existía, le suma la versión nueva.
- `PROMPT.md`: las instrucciones para que Claude Code, en el otro equipo, lo instale, lo
  adapte a ese equipo y lo verifique.

El archivo lleva la versión del momento en que se creó: tras un cambio hay que volver a
ejecutar `./portar.sh`. Si los dos equipos usan el mismo repositorio remoto no hace falta
llevar archivos: basta `./actualizar.sh`.

## Límites

- La carpeta y la copia externa están en el mismo equipo. Sin copia remota, si se pierde el
  disco entero se pierden las dos.
- El vigilante se registra en `settings.json`: si ese archivo se borra o se daña entero, el
  vigilante tampoco se ejecuta. `./instalar.sh` lo repone todo.
- De `settings.json` solo se guarda la clave `statusLine`; el resto del archivo no se copia.
- El vigilante busca esta carpeta por su ruta. Si la mueves o le cambias el nombre, ejecuta
  `./instalar.sh` desde su nuevo lugar para que vuelva a encontrarla.
- La carpeta `.estado/` son apuntes de esta máquina y no va al historial.
- El repositorio es público: lo que se registra en esta carpeta se publica sin más revisión
  que la tuya.
