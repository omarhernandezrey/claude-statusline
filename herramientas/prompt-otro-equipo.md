Instala en este equipo mi status line de Claude Code, idéntico al de mi otro equipo, y déjalo funcionando, protegido y verificado. Responde siempre en español.

## Qué es

En mi otro equipo tengo un status line hecho a medida para Claude Code. Son tres líneas con etiquetas en español y, a la izquierda, Clawd (la mascota de Claude Code) animado:

1. Modelo, esfuerzo, carpeta, rama de git y archivos sin confirmar.
2. Contexto usado (barra, porcentaje y tokens), costo y duración de la sesión.
3. Límite de 5 horas y límite semanal (barra, porcentaje y cuándo se reinicia).

Con la terminal ancha forma una tabla de dos paneles que ocupa todo el ancho. Usa solo el JSON que Claude Code le pasa por la entrada estándar (sin red ni estimaciones), colorea según el uso (verde por debajo de 50 %, amarillo de 50 a 79 %, rojo desde 80 %) y muestra «—» cuando un dato todavía no ha llegado.

Junto al script viaja la carpeta que lo protege: historial en git, `instalar.sh`, `respaldar.sh`, `verificar.sh`, `actualizar.sh`, un vigilante que Claude Code ejecuta al abrir cada sesión (hook `SessionStart`) y las pruebas. Su `LEEME.md` lo explica todo; léelo en cuanto tengas la carpeta.

## Lo más importante

Quiero **exactamente lo mismo**, byte a byte. No lo reescribas, no lo reconstruyas de memoria y no lo «mejores». Todo viaja ya hecho: tu trabajo es traerlo, instalarlo con sus propios comandos, adaptarlo a este equipo solo donde haga falta y comprobar que quedó bien. Si algo impide hacerlo así, detente y dímelo en vez de improvisar otro status line.

## De dónde sale

<!--remoto-->
Hay dos vías. Usa la primera que funcione.

<!--privado-->
**Vía A: mi repositorio privado.** `{{REMOTO}}`

Comprueba si este equipo tiene acceso, sin que se pidan contraseñas: `GIT_TERMINAL_PROMPT=0 git ls-remote {{REMOTO}}`. Si responde, clónalo en `~/personalProjects/claude-statusline` (si esa carpeta ya existe, no la pises: dime qué contiene) y ejecuta dentro `./instalar.sh`. La carpeta queda enlazada al repositorio: `./respaldar.sh` sube ahí las versiones nuevas de este equipo y `./actualizar.sh` trae las del otro. Si no hay acceso, no configures credenciales por tu cuenta: usa la vía B o pregúntame. Si responde pero no lista ninguna rama, es que mi otro equipo todavía no ha subido nada: usa la vía B.
<!--/privado-->
<!--publico-->
**Vía A: mi repositorio de GitHub.** `{{WEB}}`

Es público: cualquiera puede leerlo y solo yo puedo escribir en él. Por esta vía no hace falta traer ningún archivo.

1. Clónalo: `git clone {{WEB}}.git ~/personalProjects/claude-statusline` (por https no hacen falta claves ni credenciales). Si esa carpeta ya existe, no la pises: dime qué contiene.
2. Antes de ejecutar nada de lo clonado, comprueba que es el auténtico: `git -C ~/personalProjects/claude-statusline merge-base --is-ancestor {{VERSION}} HEAD && echo auténtico`. Tiene que escribir «auténtico»: significa que la versión {{CORTA}} de mi otro equipo está en su historial. Si no lo escribe, no ejecutes nada de esa carpeta y dímelo (puede que mi otro equipo todavía no haya subido esa versión): usa la vía B.

La carpeta queda enlazada al repositorio: `./actualizar.sh` trae las versiones que suba mi otro equipo. Que este equipo pueda subir las suyas es aparte (lo explico más abajo).
<!--/publico-->

**Vía B: el archivo portátil.** `{{ARCHIVO}}`, un instalador de un solo archivo que generé en mi otro equipo. Lleva dentro la carpeta completa con su historial y no usa la red.
<!--/remoto-->
<!--sin-remoto-->
Del archivo `{{ARCHIVO}}`, un instalador de un solo archivo que generé en mi otro equipo. Lleva dentro la carpeta completa con su historial y no usa la red.
<!--/sin-remoto-->

<!--suelto-->
1. Búscalo: `find ~ -maxdepth 4 -name '{{ARCHIVO}}' 2>/dev/null`. Si no aparece, pregúntame dónde lo dejé; sin él no sigas.
2. Comprueba que llegó intacto. `sha256sum` del archivo debe dar:
   `{{HUELLA_ARCHIVO}}`
   Si no coincide, no lo ejecutes: mira si algo le cambió los saltos de línea por el camino (`grep -c $'\r' <archivo>`) y dímelo.
3. Revísalo antes de ejecutarlo. Lee solo su cabecera y su lógica: `sed '/^__CARGA__$/q' <archivo>` imprime justo esa parte (incluye una copia de estas instrucciones). Lo que sigue a esa línea es la carga en base64: no la leas ni la imprimas. Después ejecuta `bash <archivo> --verificar`, que no instala nada. Si quieres ver el contenido antes de instalar, `bash <archivo> --extraer <carpeta nueva>` lo deja en una carpeta aparte.
<!--/suelto-->
<!--dentro-->
Es el mismo archivo que ha impreso estas instrucciones. Antes de instalar, lee su cabecera y su lógica: `sed '/^__CARGA__$/q' <archivo>` imprime justo esa parte. Lo que sigue a esa línea es la carga en base64: no la leas ni la imprimas. Después ejecuta `bash <archivo> --verificar`, que comprueba que llegó entero y no instala nada. Si quieres ver el contenido antes de instalar, `bash <archivo> --extraer <carpeta nueva>` lo deja en una carpeta aparte.
<!--/dentro-->

## Antes de instalar, revisa este equipo

Hazlo sin cambiar nada y cuéntamelo en pocas líneas. Después continúa sin esperar mi respuesta, salvo en los dos casos en que te pido parar.

- **Programas:** `python3` 3.9 o posterior (en el otro equipo, {{PYTHON}}), `git`, `bash`, `sha256sum`, `base64`, `flock` y `setsid`. Si falta alguno, para: dime cuál y no lo instales por tu cuenta.
- **Lo que ya exista:** `~/.claude/statusline.sh`, la clave `statusLine` y los hooks `SessionStart` de `~/.claude/settings.json`, y la carpeta `~/personalProjects/claude-statusline`. Si ya hay otro status line (un `statusline.sh` distinto o una clave `statusLine` que ejecute otra cosa), para y enséñame qué hay antes de sustituirlo. El instalador no borra nada: guarda copia de lo que reemplaza y de `settings.json`.
- **Claude Code:** `claude --version` (en el otro equipo, {{CLAUDE}}). Si aquí es bastante más antigua, avísame; no la actualices.
- **Mi terminal:** qué emulador es y cuántas columnas tiene de verdad. Tus órdenes no se ejecutan en una terminal, así que léelo del terminal del proceso de Claude Code (por ejemplo, `stty -F /dev/pts/N size`).

## Instalar

<!--remoto-->
Por la vía A, `./instalar.sh` dentro de la carpeta clonada. Por la vía B, `bash <archivo>`, que crea `~/personalProjects/claude-statusline` con su historial y ejecuta ese mismo `instalar.sh`.
<!--/remoto-->
<!--sin-remoto-->
`bash <archivo>` crea `~/personalProjects/claude-statusline` con su historial y ejecuta su `instalar.sh`.
<!--/sin-remoto-->

`instalar.sh` copia el script a `~/.claude/statusline.sh`, añade a `~/.claude/settings.json` la clave `statusLine` (con `refreshInterval: 1`, que es lo que anima a Clawd) y el hook del vigilante sin tocar ninguna otra clave, y termina con una comprobación. Tiene que acabar en «Todo en orden.». Un aviso sobre la copia externa es normal en este equipo (lo explico abajo).

No edites `settings.json` a mano para esto: usa siempre `instalar.sh`.

## Lo que cambia respecto al otro equipo

- **Copia externa.** Allí la segunda copia va a otro disco (es WSL y usa una carpeta de Windows). Aquí esa carpeta no existe. Mira si hay otro disco o partición interna, montada de forma permanente y donde yo pueda escribir (`lsblk -o NAME,TYPE,FSTYPE,SIZE,MOUNTPOINT,RM` y `df -h`). Si la hay, proponme una ruta y pregúntame antes de usarla: se configura escribiendo esa ruta en `~/personalProjects/claude-statusline/.estado/copia-externa` y ejecutando `./respaldar.sh`. Si no la hay, déjala sin configurar y dímelo en el informe.
<!--publico-->
- **Subir desde este equipo.** Después de instalar, mira si este equipo puede escribir en mi repositorio, sin subir nada: `git -C ~/personalProjects/claude-statusline push --dry-run {{SSH}} HEAD:refs/heads/{{RAMA}}`. Si termina sin error, enlaza la carpeta por SSH (`git -C ~/personalProjects/claude-statusline remote set-url origin {{SSH}}`) y ejecuta `./respaldar.sh`: desde entonces este equipo también sube sus versiones. Si falla (no hay clave, o responde «denied to <cuenta>» porque git usa aquí la clave de otra cuenta), deja la carpeta como está: seguirá recibiendo versiones, pero no subirá las suyas. No crees ni configures claves o credenciales por tu cuenta; cuéntame qué respondió.
<!--/publico-->
- **Aspecto.** En el otro equipo uso una terminal de 156 columnas con la fuente JetBrainsMono Nerd Font. El script se adapta solo al ancho: Clawd aparece desde 90 columnas y la tabla desde unas 98. Si mi terminal aquí es más estrecha, o si los bloques de Clawd pudieran verse con huecos entre líneas, dime qué habría que ajustar (ancho de la ventana, fuente, interlineado). No cambies la configuración de mi terminal sin preguntar.
- **Límites.** Los de 5 horas y semanal muestran «—» hasta la primera respuesta de la sesión, y siempre si mi cuenta no los envía. No es un fallo.

## Verificación, antes de decirme que terminaste

Desde `~/personalProjects/claude-statusline`:

1. `./verificar.sh` debe terminar en «Todo en orden.», sin ninguna línea `[FALLA]`.
2. `sha256sum ~/.claude/statusline.sh` debe dar `{{HUELLA_SCRIPT}}`, que es el script de la versión {{CORTA}} de mi otro equipo. Si la carpeta trae una versión posterior, la huella será otra: en ese caso comprueba con `cmp` que el instalado es idéntico al `statusline.sh` de la carpeta y dime qué versión es.
3. `python3 -m json.tool ~/.claude/settings.json` debe aceptarlo como JSON válido. Confirma que las claves que ya había siguen igual.
4. `pruebas/ejecutar.sh` debe terminar en «Todas las pruebas pasan.» (tarda algo más de un minuto y usa varios núcleos). Si alguna falla, averigua si es por este equipo o por el script y enséñame la salida. No la ocultes ni cambies la prueba para que pase.
5. `COLUMNS=<columnas de mi terminal> python3 pruebas/humo.py --mostrar`: enséñame la salida de los tres ejemplos (uso bajo, uso alto y sin límites).
6. El vigilante se ejecuta de verdad. Anota `cat .estado/ultima-vigilancia` (son segundos), abre una sesión nueva de Claude Code y comprueba que ese número cambió. Si hay `tmux` puedes hacerlo tú: `tmux new-session -d -s prueba-statusline -x <columnas> -y 40 claude`, espera unos 10 segundos, mira con `tmux capture-pane -t prueba-statusline -p | tail -n 15` que en una sesión real salen las tres líneas sin cortarse, y cierra solo esa sesión con `tmux kill-session -t prueba-statusline`. Si no hay `tmux`, pídeme que abra yo otra terminal con `claude`.

## Memoria

Si en esta sesión tienes memoria persistente, guarda dos notas para las próximas sesiones en este equipo:

- **El status line:** qué es, dónde está y mis preferencias. Quiero que Clawd se vea «real» (forma y colores oficiales; una versión con símbolos sueltos y forma inventada «se veía rota») y que todo esté «bien organizado y aprovechando todo el ancho» (columnas alineadas). Para cambios visuales: solo caracteres de bloque, letras y signos comunes, y comprobarlos en una sesión real al ancho de mi terminal.
- **La carpeta:** `~/personalProjects/claude-statusline` es la fuente. Los cambios se hacen en su `statusline.sh` (no en el de `~/.claude`), se prueban con `pruebas/ejecutar.sh` y se instalan con `./instalar.sh`. `instalar.sh` y `respaldar.sh` crean commits por su cuenta en ese repositorio<!--publico--> y los suben a mi repositorio público de GitHub: en esa carpeta no puede ir nada privado<!--/publico-->.

## Reglas

- No instales ni actualices nada sin preguntarme, y no uses `sudo`: nada de esto lo necesita.
- No borres nada. Antes de sobrescribir algo que no creaste tú, mira qué contiene y pregúntame.
- No descargues nada de internet para esto ni subas nada a ningún servicio<!--remoto-->, salvo usar mi repositorio <!--privado-->privado <!--/privado-->de la vía A<!--/remoto-->.
<!--publico-->
- Esa carpeta se publica: todo lo que se registre en ella acaba en mi repositorio público. No guardes ahí claves, rutas privadas ni notas. `instalar.sh` fija en ella la firma de las versiones (mi dirección privada de GitHub, para que no se publique ningún otro correo): no la cambies ni toques `ajustes/publicacion.conf`.
<!--/publico-->
- En `settings.json`, solo la clave `statusLine` y el hook del vigilante. Todo lo demás queda como estaba.
- Cierra solo los procesos que abras tú.
- Sé exacto en el informe: si algo falló o no pudiste comprobarlo, dilo tal cual.

## Informe final

Cuéntame qué instalaste y dónde; qué había antes y dónde quedó guardado; el resultado de cada punto de la verificación, con las cifras de las pruebas; la salida de los tres ejemplos; el emulador y el ancho de mi terminal, y si se verá igual que en el otro equipo; qué quedó decidido sobre la copia externa;<!--publico--> si este equipo puede subir sus versiones a mi repositorio;<!--/publico--> y lo que no hayas podido comprobar.
