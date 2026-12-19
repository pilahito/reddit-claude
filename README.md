# Reddit sin bloqueo — skill para Claude

Que Claude deje de decir «Reddit está bloqueado». Esta skill le da vías
en orden y una herramienta que prueba la siguiente sola si una falla:

1. **Tu sesión iniciada en tu navegador** — tú inicias sesión en Reddit
   en tu PC y Claude lee y busca dentro de esa sesión ya iniciada (p. ej.
   controlando tu navegador con
   [ManoSegura](https://github.com/pilahito/ManoSegura)). Sin pedirte la
   contraseña, sin publicar ni votar salvo que tú lo pidas.
2. **API oficial de Reddit con tu cuenta** — `reddit.py`, Python 3 sin
   dependencias, con tu app registrada tipo *script* y OAuth.
3. **JSON público → RSS → old.reddit** como respaldo automático.

## Qué hace la herramienta

```bash
python3 reddit.py doctor                                   # qué vías funcionan aquí
python3 reddit.py subreddit hyprland --limite 10 --compacto
python3 reddit.py subreddit unixporn --orden top --tiempo week
python3 reddit.py buscar "dotfiles hyprland" --limite 10
python3 reddit.py buscar "sddm theme" --subreddit hyprland --orden top
python3 reddit.py usuario <nombre> --tipo publicaciones
python3 reddit.py usuario <nombre> --tipo comentarios
python3 reddit.py hilo <URL del hilo> --orden-comentarios top
python3 reddit.py buscar "hyprland" --guardar ~/reddit-hyprland.md
python3 reddit.py cache ver | limpiar
python3 reddit.py configurar                               # credenciales locales
```

- Salida en español, limpia, con votos, comentarios y enlaces.
- `--compacto` para gastar pocos tokens, `--detallado` con texto
  completo, fecha y flair, `--guardar fichero.md` en Markdown.
- Caché local (15 min por defecto, `--sin-cache`, `--cache-minutos N`),
  pausas entre peticiones y reintentos ante 429/503 respetando
  `Retry-After`.
- Errores honestos: dice qué vía falló, por qué, y cuál probó después.
  Nunca inventa contenido: lo no leído se marca «Sin verificar».

## Instalación de la skill para Claude

Copia la carpeta [`skill/reddit-sin-bloqueo`](skill/reddit-sin-bloqueo)
a donde Claude lea sus skills en tu PC. Si tu Claude no usa skills, pega
[`prompt-para-claude.txt`](prompt-para-claude.txt) en las instrucciones
de tu proyecto.

## Crear tu app de Reddit (una vez, gratis)

1. Entra en https://www.reddit.com/prefs/apps con tu cuenta.
2. Pulsa **«create another app…»** (abajo del todo).
3. Rellena:
   - **name:** `reddit-claude`
   - **tipo:** marca **script** (es para tu PC, con tu usuario).
   - **description:** `Lectura personal de Reddit desde mi PC`
   - **redirect uri:** `http://localhost:8080`
4. Pulsa **«create app»** y copia el **client ID** (cadena corta bajo el
   nombre) y el **secret** (en «edit»).
5. Aviso honesto: desde finales de 2025 Reddit exige aprobación explícita
   para acceso nuevo a la Data API (Responsible Builder Policy). Si te
   bloquea al crear la app o al pedir el token, pide acceso con su
   formulario de desarrolladores describiendo este uso personal y no
   comercial. Mientras tanto, la vía 1 (tu sesión en el navegador)
   funciona sin esperar aprobación.

Guía completa en
[`skill/reddit-sin-bloqueo/GUIA-DAVID.md`](skill/reddit-sin-bloqueo/GUIA-DAVID.md).

## Credenciales: solo en tu PC

```bash
python3 skill/reddit-sin-bloqueo/reddit.py configurar
nano ~/.config/reddit-claude/credenciales.env
```

```
REDDIT_CLIENT_ID=el-id-corto
REDDIT_CLIENT_SECRET=el-secreto-largo
REDDIT_USERNAME=tu-usuario-sin-u/
REDDIT_PASSWORD=tu-contraseña-de-reddit
```

- El fichero vive en `~/.config/reddit-claude/`, fuera del proyecto y de
  GitHub, con permisos solo para ti (600).
- **Nunca** lo subas a GitHub ni lo pegues en un chat. El `.gitignore`
  bloquea `*.env` y la caché por si acaso.
- Con verificación en dos pasos, el login por contraseña de la API puede
  fallar: usa entonces la vía 1, tu sesión en el navegador.

## Vías y límites honestos de Reddit en 2026

Detalle y fuentes en
[`skill/reddit-sin-bloqueo/INVESTIGACION.md`](skill/reddit-sin-bloqueo/INVESTIGACION.md).
Resumen:

- **JSON público sin sesión: cerrado** (403). Ya no vale añadir `.json`.
- **old.reddit sin sesión: cerrado** (403 o redirige a login). Con
  sesión funciona.
- **RSS: muy limitado o cerrado** (404/429). No es vía fiable.
- **API oficial: funciona con aprobación**; apps no comerciales
  aprobadas, 100 consultas/minuto por client ID. OAuth y User-Agent
  propio obligatorios.
- **Sesión iniciada en el navegador: funciona**; es uso normal de tu
  cuenta y la vía principal recomendada.

Nada de proxies, rotación de cuentas ni trucos contra las normas de
Reddit: si una vía está cerrada, se usa la oficial o tu sesión. Leer y
buscar por defecto; publicar, comentar o votar solo si tú lo pides.

## Tests

```bash
python3 -m unittest discover -s tests -v
```

Parseo JSON/RSS/old.reddit, cadena de vías, formatos
compacto/detallado/Markdown, orden de comentarios y reintentos 429, sin
red real.

## Créditos y licencia

Hecho para David ([@pilahito](https://github.com/pilahito)) y su Claude
en TitanOS, con ayuda de Sonia. Reddit es marca de Reddit, Inc.; este
proyecto no está afiliado a Reddit ni a Anthropic.

Licencia [MIT](LICENSE).
