# Investigación honesta: vías reales para leer Reddit hoy

Fecha: 19 de diciembre de 2026. Probado desde la VM de Sonia y contrastado
con fuentes públicas de 2026.

## Lo que ha cambiado en Reddit

- **JSON público sin sesión: cerrado.** En mayo de 2026 Reddit anunció el
  cierre de los endpoints `.json` sin autenticar. Probado aquí:
  `www.reddit.com/r/hyprland/hot.json` devuelve **403 Blocked**. Ya no vale
  el truco de añadir `.json` a cualquier URL.
- **old.reddit sin sesión: cerrado.** Probado aquí: **403 Blocked**; en
  otros sitios redirige a iniciar sesión. Con sesión iniciada sí funciona.
- **RSS: muy limitado o cerrado.** Probado aquí: `hot.rss` y
  `search.rss` devuelven **404**, y `/r/hyprland.rss` devuelve **429**
  (límite). Reddit lo señaló como siguiente superficie a cerrar. No es
  una vía fiable.
- **API oficial: funciona, pero con aprobación.** Desde finales de 2025
  la Responsible Builder Policy exige pedir acceso y recibir aprobación
  explícita antes de usar la Data API; ya no es autoservicio instantáneo
  para cuentas nuevas. Para apps no comerciales aprobadas el límite
  publicado es **100 consultas/minuto por client ID** (promedio en 10
  minutos), de sobra para uso personal. OAuth obligatorio, User-Agent
  propio y descriptivo, llamadas a `oauth.reddit.com`.
- **Sesión iniciada en el navegador: funciona.** Es la vía que Reddit
  mantiene: con la sesión de David iniciada en su PC, leer y buscar es
  uso normal de su cuenta.

## Conclusión práctica para David

Orden de vías que usa este paquete:

1. Sesión iniciada por David en su navegador (Claude lee dentro de ella).
2. API oficial con su cuenta (app tipo *script* en reddit.com/prefs/apps,
   OAuth, credenciales solo en su PC).
3. JSON público → RSS → old.reddit como respaldo automático, sabiendo que
   hoy suelen fallar sin sesión.

Nada de proxies, rotación de cuentas, huellas falsas ni scraping contra
las normas: si Reddit cierra una vía, se usa la oficial o la sesión.

## Pruebas hechas aquí (VM de Sonia, sin cuenta de David)

- `python3 reddit.py doctor`: API oficial sin credenciales (esperado),
  JSON público 403, RSS 404, old.reddit 403. Ninguna vía anónima
  funcionó desde esta VM, coherente con el cierre de 2026.
- `python3 reddit.py subreddit hyprland` y `buscar "dotfiles hyprland"`:
  la cadena probó las cuatro vías en orden y reportó cada fallo con su
  causa, sin rendirse a la primera ni inventar resultados.
- **«Sin verificar» en el PC de David:** la API oficial con su cuenta y
  la sesión en su navegador. Su IP doméstica y su sesión pueden dar un
  resultado distinto al de esta VM; `doctor` lo confirma en un comando.

Fuentes: Data API Wiki y Responsible Builder Policy de Reddit (resumidas
en prensa técnica de 2026), anuncio de r/modnews de mayo de 2026 sobre el
cierre de `.json` sin autenticar, y las pruebas directas de arriba.
