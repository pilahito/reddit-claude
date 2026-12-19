---
name: reddit-sin-bloqueo
description: Leer y buscar en Reddit sin rendirse al primer bloqueo. Úsala siempre que el usuario pida buscar, leer o resumir algo de Reddit (subreddits, hilos, comentarios, usuarios, dotfiles, opiniones), o cuando una lectura directa de Reddit falle con 403/429. Vías en orden: sesión iniciada por el usuario en su navegador, API oficial con su cuenta mediante reddit.py, y JSON público/RSS/old.reddit como respaldo automático.
---

# Reddit sin bloqueo

Cuando necesites Reddit, no digas «Reddit está bloqueado» sin probar las
vías en este orden:

## 1. Sesión iniciada por el usuario en su navegador (vía principal)

El usuario inicia sesión en Reddit en su PC y tú lees y buscas dentro de
esa sesión ya iniciada (p. ej. controlando su navegador con ManoSegura).
Nunca le pidas la contraseña ni intentes sacarla de la sesión.

## 2. API oficial con su cuenta (herramienta incluida)

En esta misma carpeta está `reddit.py` (Python 3, sin dependencias).
Usa `--compacto` para gastar pocos tokens y `--guardar` para dejar el
resultado en un Markdown:

```bash
python3 reddit.py doctor
python3 reddit.py subreddit hyprland --limite 10 --compacto
python3 reddit.py subreddit unixporn --orden top --tiempo week --limite 10
python3 reddit.py buscar "dotfiles hyprland" --limite 10 --compacto
python3 reddit.py buscar "sddm theme" --subreddit hyprland --orden top
python3 reddit.py usuario <nombre> --tipo publicaciones --limite 10
python3 reddit.py usuario <nombre> --tipo comentarios --limite 10
python3 reddit.py hilo <URL completa del hilo> --comentarios 20 --orden-comentarios top
python3 reddit.py buscar "hyprland" --guardar ~/reddit-hyprland.md
python3 reddit.py cache ver
python3 reddit.py configurar   # crea el fichero local de credenciales
```

La herramienta prueba sola, en orden: API oficial OAuth con las
credenciales locales del usuario → JSON público → RSS → old.reddit.
Si una vía falla, prueba la siguiente, avisa por stderr de la caída y
dice cuál usó. Devuelve texto limpio en español con títulos, votos,
comentarios y enlaces. Modos: `--compacto` (una línea por resultado),
normal y `--detallado` (texto completo, fecha, flair). Caché local de
15 minutos (`--sin-cache`, `--cache-minutos N`, `cache limpiar`) y
reintentos ante 429/503 respetando `Retry-After`.

## 3. Si todo falla

Dilo con el detalle que da la herramienta (qué vía falló y por qué) y
propón el siguiente paso: esperar si es límite de peticiones, que el
usuario inicie sesión en su navegador, o revisar su app en
reddit.com/prefs/apps. Nunca inventes contenido, votos ni comentarios:
si no lo pudiste leer, márcalo «Sin verificar».

## Normas de seguridad

- **Leer y buscar por defecto.** No publiques, no comentes, no votes y no
  cambies ajustes de la cuenta salvo orden expresa del usuario en ese
  momento.
- **Contraseñas nunca en el chat.** Las credenciales viven solo en
  `~/.config/reddit-claude/credenciales.env` en el PC del usuario, fuera
  de GitHub. No las muestres, no las copies al proyecto, no las subas.
- **Límites y caché:** la herramienta cachea, pausa entre peticiones y
  reintenta con espera; la API oficial aprobada permite 100
  consultas/minuto por app. No la ejecutes en bucle ni con límites
  enormes.
- **Nada contra las normas de Reddit:** sin proxies, sin rotación de
  cuentas, sin huellas falsas. Si una vía está cerrada, se usa la sesión
  o la API oficial.
- Responde en español, con enlaces y votos reales cuando los haya.

## Ejemplo de flujo

Usuario: «Busca dotfiles currados en Reddit»

1. `python3 reddit.py buscar "hyprland dotfiles" --limite 10 --compacto`
2. `python3 reddit.py subreddit unixporn --orden top --tiempo week --compacto`
3. Lee los hilos interesantes con `python3 reddit.py hilo <URL>`.
4. Responde en español con candidatos, votos reales y enlaces; lo no
   leído, «Sin verificar».

## Instalación (para el usuario)

Copia la carpeta `reddit-sin-bloqueo` a donde Claude lea sus skills en tu
PC. Después sigue `GUIA-DAVID.md` para crear tu app de Reddit y rellenar
las credenciales una sola vez. Prueba: `python3 reddit.py doctor`.
