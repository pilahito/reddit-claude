# Reddit sin bloqueo para Claude — guía para David

La idea: Claude deja de decir «Reddit está bloqueado». Tiene vías en orden
y prueba la siguiente sola:

1. **Tu sesión iniciada en tu navegador** (la vía más simple): tú inicias
   sesión en Reddit en tu PC y Claude lee y busca dentro de esa sesión ya
   iniciada, por ejemplo controlando tu navegador con ManoSegura. Claude no
   te pide la contraseña ni la saca de ahí, no cambia ajustes de tu cuenta,
   y no publica ni vota salvo que tú lo pidas expresamente. Solo leer y
   buscar por defecto.
2. **API oficial con tu cuenta** (esta herramienta, `reddit.py`): tu app
   registrada tipo *script* + OAuth con tu usuario. Es la vía principal
   para trabajar por comandos.
3. **JSON público, RSS y old.reddit** como respaldo automático. Hoy Reddit
   los tiene muy cerrados sin sesión (ver `INVESTIGACION.md`), así que no
   cuentes con ellos como vía principal.

## Crear tu app de Reddit (una vez, gratis)

1. Entra en https://www.reddit.com/prefs/apps con tu cuenta.
2. Pulsa **«create another app…»** (abajo del todo).
3. Rellena:
   - **name:** `reddit-claude-david`
   - **tipo:** marca **script** (es para tu PC, con tu usuario).
   - **description:** `Lectura personal de Reddit desde mi PC para resumir hilos`
   - **redirect uri:** `http://localhost:8080` (Reddit lo pide aunque sea script).
4. Pulsa **«create app»**. Verás:
   - El **client ID**: la cadena corta bajo el nombre de la app.
   - El **secret**: pulsa «edit» y cópialo.
5. Aviso honesto: desde finales de 2025 Reddit exige aprobación explícita
   para acceso nuevo a la Data API (Responsible Builder Policy). Si al
   crear la app o al pedir el token Reddit te lo bloquea, hay que pedir
   acceso con su formulario de desarrolladores describiendo este uso
   personal y no comercial. Mientras tanto, la vía 1 (tu sesión en el
   navegador) funciona sin esperar aprobación.

## Poner las credenciales (solo en tu PC)

```bash
cd reddit-claude
python3 reddit.py configurar
nano ~/.config/reddit-claude/credenciales.env
```

Rellena con tus datos (la contraseña la pones tú ahí, nunca en un chat):

```
REDDIT_CLIENT_ID=el-id-corto
REDDIT_CLIENT_SECRET=el-secreto-largo
REDDIT_USERNAME=tu-usuario-sin-u/
REDDIT_PASSWORD=tu-contraseña-de-reddit
```

- El fichero queda en `~/.config/reddit-claude/`, fuera del proyecto y
  fuera de GitHub, con permisos solo para ti.
- **Nunca** subas ese fichero a GitHub ni lo pegues en un chat. El
  `.gitignore` del proyecto ya bloquea `*.env` por si acaso.
- Si tu cuenta tiene verificación en dos pasos, el login por contraseña de
  la API puede fallar: en ese caso usa la vía 1 (sesión en el navegador).

## Probarlo con un comando

```bash
python3 reddit.py doctor
python3 reddit.py subreddit hyprland --limite 5 --compacto
python3 reddit.py buscar "dotfiles hyprland" --limite 5
python3 reddit.py buscar "sddm theme" --subreddit hyprland --orden top
python3 reddit.py usuario <nombre> --tipo publicaciones --limite 5
python3 reddit.py hilo https://www.reddit.com/r/hyprland/comments/XXXX/titulo/ --orden-comentarios top
python3 reddit.py buscar "hyprland" --guardar ~/reddit-hyprland.md
python3 reddit.py cache ver
```

`doctor` te dice qué vía funciona en tu PC. La herramienta guarda caché
local 15 minutos en `~/.cache/reddit-claude/` para no repetir peticiones
ni gastar límite (la API oficial aprobada permite 100 consultas/minuto
por app, de sobra para esto).

## Darle las instrucciones a Claude

Pega el contenido de `prompt-para-claude.txt` en tu proyecto de Claude en
TitanOS (o guárdalo como instrucciones del proyecto). Con eso Claude usará
esta herramienta y tu sesión del navegador en vez de rendirse.
