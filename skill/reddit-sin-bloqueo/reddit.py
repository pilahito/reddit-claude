#!/usr/bin/env python3
"""Reddit sin bloqueo para Claude.

Lee Reddit por una cadena de vías, en orden, sin rendirse al primer fallo:
  1. API oficial OAuth (si hay credenciales en ~/.config/reddit-claude/)
  2. JSON público de www.reddit.com
  3. RSS/Atom público
  4. old.reddit.com (HTML)

Solo vías oficiales o públicas, User-Agent propio y honesto, caché local y
pausas entre peticiones. Nada de proxies, rotación de cuentas ni trucos
contra las normas de Reddit: si Reddit bloquea una vía, se prueba la
siguiente y, si todas fallan, se dice claro qué falló y qué hacer.

Uso:
  python3 reddit.py buscar "hyprland dotfiles" [--subreddit hyprland] [--limite 10]
  python3 reddit.py subreddit hyprland [--orden hot|new|top|rising] [--limite 10]
  python3 reddit.py usuario <nombre> [--tipo publicaciones|comentarios|todo]
  python3 reddit.py hilo <url-o-id> [--comentarios 20] [--orden-comentarios top|new|old]
  python3 reddit.py doctor
  Opciones comunes: --compacto (pocos tokens) | --detallado | --guardar fichero.md
                    --sin-cache | --cache-minutos N
"""
import argparse
import base64
import hashlib
import html
import json
import os
import re
import sys
import time
import urllib.error
import urllib.parse
import urllib.request
import xml.etree.ElementTree as ET
from datetime import datetime, timezone
from pathlib import Path

VERSION = "2.0.0"
UA = f"linux:reddit-claude:{VERSION} (herramienta personal de lectura)"
CONFIG = Path.home() / ".config" / "reddit-claude" / "credenciales.env"
CACHE = Path.home() / ".cache" / "reddit-claude"
CACHE_TTL = int(os.environ.get("REDDIT_CACHE_MINUTOS", "15")) * 60
PAUSA = float(os.environ.get("REDDIT_PAUSA_SEGUNDOS", "2.0"))
REINTENTOS = 3  # ante 429/503, respetando Retry-After
SIN_CACHE = False  # lo activa --sin-cache


def cargar_credenciales():
    cred = {}
    if CONFIG.exists():
        for linea in CONFIG.read_text(encoding="utf-8").splitlines():
            linea = linea.strip()
            if linea and not linea.startswith("#") and "=" in linea:
                k, v = linea.split("=", 1)
                cred[k.strip()] = v.strip().strip('"').strip("'")
    for k in ("REDDIT_CLIENT_ID", "REDDIT_CLIENT_SECRET",
              "REDDIT_USERNAME", "REDDIT_PASSWORD"):
        if os.environ.get(k):
            cred[k] = os.environ[k]
    return cred


class FalloVia(Exception):
    def __init__(self, via, detalle):
        super().__init__(f"{via}: {detalle}")
        self.via = via
        self.detalle = detalle


_ultima_peticion = 0.0


def _clave_cache(url, cabeceras):
    con_sesion = "auth" if (cabeceras or {}).get("Authorization") else "anon"
    return hashlib.sha256(f"{con_sesion}|{url}".encode()).hexdigest()


def _espera_reintento(error, intento):
    cab = getattr(error, "headers", None) or {}
    retry = cab.get("Retry-After") if hasattr(cab, "get") else None
    if retry:
        try:
            return min(float(retry), 60.0)
        except ValueError:
            pass
    return min(2.0 ** intento * 2, 30.0)


def pedir(url, via, cabeceras=None, datos=None, usar_cache=True):
    """GET/POST con caché (solo GET), pausa, reintentos y errores claros."""
    global _ultima_peticion
    fichero = CACHE / f"{_clave_cache(url, cabeceras)}.cache"
    if usar_cache and not SIN_CACHE and datos is None and fichero.exists():
        if time.time() - fichero.stat().st_mtime < CACHE_TTL:
            return fichero.read_bytes()
    ultimo_error = None
    for intento in range(REINTENTOS + 1):
        espera = PAUSA - (time.time() - _ultima_peticion)
        if espera > 0:
            time.sleep(espera)
        req = urllib.request.Request(url, data=datos,
                                     method="POST" if datos else "GET")
        req.add_header("User-Agent", UA)
        req.add_header("Accept", "application/json, application/atom+xml, text/html")
        for k, v in (cabeceras or {}).items():
            req.add_header(k, v)
        try:
            with urllib.request.urlopen(req, timeout=20) as r:
                cuerpo = r.read()
            _ultima_peticion = time.time()
            if datos is None:
                CACHE.mkdir(parents=True, exist_ok=True)
                fichero.write_bytes(cuerpo)
                (CACHE / f"{fichero.stem}.meta").write_text(
                    json.dumps({"url": url, "via": via,
                                "guardado": datetime.now(timezone.utc).isoformat()}),
                    encoding="utf-8")
            return cuerpo
        except urllib.error.HTTPError as e:
            _ultima_peticion = time.time()
            ultimo_error = FalloVia(via, f"HTTP {e.code} {e.reason} en {url}")
            if e.code in (429, 503) and intento < REINTENTOS:
                time.sleep(_espera_reintento(e, intento))
                continue
            raise ultimo_error
        except (urllib.error.URLError, TimeoutError, OSError) as e:
            _ultima_peticion = time.time()
            ultimo_error = FalloVia(via, f"sin conexión ({e}) en {url}")
            if intento < REINTENTOS:
                time.sleep(min(2.0 ** intento * 2, 30.0))
                continue
            raise ultimo_error
    raise ultimo_error


def token_oauth(cred):
    """Token de la API oficial. App tipo script: usuario+contraseña si están;
    si no, client_credentials (solo lectura pública)."""
    cid, secreto = cred.get("REDDIT_CLIENT_ID"), cred.get("REDDIT_CLIENT_SECRET")
    if not cid or not secreto:
        raise FalloVia("API oficial", "sin credenciales (ver GUIA-DAVID.md)")
    if cred.get("REDDIT_USERNAME") and cred.get("REDDIT_PASSWORD"):
        datos = urllib.parse.urlencode({
            "grant_type": "password",
            "username": cred["REDDIT_USERNAME"],
            "password": cred["REDDIT_PASSWORD"],
        }).encode()
    else:
        datos = urllib.parse.urlencode({"grant_type": "client_credentials"}).encode()
    basico = base64.b64encode(f"{cid}:{secreto}".encode()).decode()
    cuerpo = pedir("https://www.reddit.com/api/v1/access_token", "API oficial",
                   {"Authorization": f"Basic {basico}"}, datos=datos, usar_cache=False)
    try:
        token = json.loads(cuerpo)["access_token"]
    except (ValueError, KeyError):
        raise FalloVia("API oficial", "respuesta sin token (¿app aprobada por Reddit?)")
    return token


# ---------- Formato de salida: texto limpio en español ----------

def limpiar(texto, maximo=600):
    texto = html.unescape(re.sub(r"<[^>]+>", " ", texto or ""))
    texto = re.sub(r"\s+", " ", texto).strip()
    if maximo and len(texto) > maximo:
        return texto[:maximo] + "…"
    return texto


def _fecha(creado):
    if not creado:
        return ""
    try:
        return datetime.fromtimestamp(float(creado), timezone.utc).strftime("%Y-%m-%d")
    except (ValueError, OSError, OverflowError):
        return ""


def formatear_posts(posts, via, modo="normal"):
    """modo: compacto (pocos tokens) | normal | detallado."""
    if modo == "compacto":
        lineas = [f"[{via}] {len(posts)} resultados"]
        for i, p in enumerate(posts, 1):
            votos = f" {p['votos']}v" if p.get("votos") is not None else ""
            lineas.append(
                f"{i}. {limpiar(p['titulo'], 110)} | r/{p['subreddit']} "
                f"u/{p['autor']}{votos} | https://www.reddit.com{p['permalink']}")
        return "\n".join(lineas)
    max_texto = 0 if modo == "detallado" else 600
    lineas = [f"Vía usada: {via}. {len(posts)} publicaciones:\n"]
    for i, p in enumerate(posts, 1):
        etiqueta = "Comentario en: " if p.get("tipo") == "comentario" else ""
        lineas.append(f"{i}. {etiqueta}{p['titulo']}")
        meta = [f"r/{p['subreddit']}", f"por u/{p['autor']}"]
        if p.get("votos") is not None:
            meta.append(f"{p['votos']} votos")
        if p.get("comentarios") is not None:
            meta.append(f"{p['comentarios']} comentarios")
        if modo == "detallado":
            if _fecha(p.get("creado")):
                meta.append(_fecha(p["creado"]))
            if p.get("flair"):
                meta.append(f"[{p['flair']}]")
            if p.get("nsfw"):
                meta.append("NSFW")
        lineas.append("   " + " · ".join(meta))
        if p.get("texto"):
            lineas.append("   " + limpiar(p["texto"], max_texto))
        if p.get("enlace"):
            lineas.append(f"   Enlace: {p['enlace']}")
        lineas.append(f"   Reddit: https://www.reddit.com{p['permalink']}")
    return "\n".join(lineas)


def markdown_posts(posts, via, titulo):
    lineas = [f"# {titulo}", "",
              f"_Vía usada: {via} · {len(posts)} resultados · "
              f"{datetime.now(timezone.utc).strftime('%Y-%m-%d %H:%M UTC')}_", ""]
    for i, p in enumerate(posts, 1):
        etiqueta = "Comentario en: " if p.get("tipo") == "comentario" else ""
        lineas.append(f"## {i}. {etiqueta}{p['titulo']}")
        meta = [f"r/{p['subreddit']}", f"u/{p['autor']}"]
        if p.get("votos") is not None:
            meta.append(f"{p['votos']} votos")
        if p.get("comentarios") is not None:
            meta.append(f"{p['comentarios']} comentarios")
        if _fecha(p.get("creado")):
            meta.append(_fecha(p["creado"]))
        lineas.append(" · ".join(meta))
        if p.get("texto"):
            lineas += ["", limpiar(p["texto"], 0)]
        if p.get("enlace"):
            lineas += ["", f"Enlace: {p['enlace']}"]
        lineas += ["", f"Reddit: https://www.reddit.com{p['permalink']}", ""]
    return "\n".join(lineas)


def _modo(args):
    return "compacto" if args.compacto else "detallado" if args.detallado else "normal"


def entregar(posts, via, args, titulo):
    """Imprime según modo y guarda en Markdown si se pidió."""
    modo = _modo(args)
    if args.guardar:
        destino = Path(args.guardar).expanduser()
        destino.parent.mkdir(parents=True, exist_ok=True)
        destino.write_text(markdown_posts(posts, via, titulo), encoding="utf-8")
        print(f"[{via}] {len(posts)} resultados guardados en {destino}")
        if modo != "detallado":
            print(formatear_posts(posts, via, "compacto"))
            return 0
    if not posts:
        print(f"Vía usada: {via}. Sin resultados.")
        return 0
    print(formatear_posts(posts, via, modo))
    return 0


def posts_de_json(datos):
    posts = []
    for hijo in datos.get("data", {}).get("children", []):
        d = hijo.get("data", {})
        if hijo.get("kind") != "t3":
            continue
        posts.append({
            "titulo": d.get("title", "(sin título)"),
            "subreddit": d.get("subreddit", "?"),
            "autor": d.get("author", "?"),
            "votos": d.get("score"),
            "comentarios": d.get("num_comments"),
            "texto": d.get("selftext", ""),
            "enlace": d.get("url") if not d.get("is_self") else "",
            "permalink": d.get("permalink", ""),
            "tipo": "publicacion",
            "creado": d.get("created_utc"),
            "flair": d.get("link_flair_text") or "",
            "nsfw": bool(d.get("over_18")),
        })
    return posts


def comentarios_de_json(datos):
    """Comentarios de un listado (perfil de usuario), kind t1."""
    salida = []
    for hijo in datos.get("data", {}).get("children", []):
        if hijo.get("kind") != "t1":
            continue
        d = hijo.get("data", {})
        salida.append({
            "tipo": "comentario",
            "titulo": d.get("link_title", "(hilo)"),
            "subreddit": d.get("subreddit", "?"),
            "autor": d.get("author", "?"),
            "votos": d.get("score"),
            "comentarios": None,
            "texto": d.get("body", ""),
            "enlace": "",
            "permalink": d.get("permalink", ""),
            "creado": d.get("created_utc"),
            "flair": "", "nsfw": False,
        })
    return salida


def posts_de_rss(cuerpo):
    ns = {"a": "http://www.w3.org/2005/Atom"}
    raiz = ET.fromstring(cuerpo)
    posts = []
    for e in raiz.findall("a:entry", ns):
        enlace = e.find("a:link", ns)
        href = enlace.get("href", "") if enlace is not None else ""
        m = re.search(r"/r/([^/]+)/comments/[^/]+/[^/]*/?$", href)
        posts.append({
            "titulo": e.findtext("a:title", "(sin título)", ns),
            "subreddit": m.group(1) if m else "?",
            "autor": (e.findtext("a:author/a:name", "?", ns) or "?").replace("/u/", ""),
            "votos": None, "comentarios": None,
            "texto": limpiar(e.findtext("a:content", "", ns), 400),
            "enlace": "",
            "permalink": urllib.parse.urlparse(href).path,
        })
    return posts


def posts_de_old(cuerpo):
    texto = cuerpo.decode("utf-8", "replace")
    if "login" in texto[:2000].lower() and 'class="thing' not in texto:
        raise FalloVia("old.reddit", "redirige a iniciar sesión (sin sesión no deja leer)")
    posts = []
    for bloque in re.split(r'class="thing ', texto)[1:]:
        titulo = re.search(r'class="title[^"]*"[^>]*>([^<]+)</a>', bloque)
        autor = re.search(r'class="author[^"]*"[^>]*>([^<]+)</a>', bloque)
        sub = re.search(r'data-subreddit="([^"]+)"', bloque)
        perma = re.search(r'data-permalink="([^"]+)"', bloque)
        votos = re.search(r'class="score unvoted"[^>]*>([^<]+)</div>', bloque)
        if not titulo:
            continue
        posts.append({
            "titulo": html.unescape(titulo.group(1)),
            "subreddit": sub.group(1) if sub else "?",
            "autor": autor.group(1) if autor else "?",
            "votos": votos.group(1) if votos else None,
            "comentarios": None, "texto": "", "enlace": "",
            "permalink": perma.group(1) if perma else "",
        })
    if not posts:
        raise FalloVia("old.reddit", "página sin publicaciones reconocibles")
    return posts


# ---------- Cadena de vías ----------

def intentar(vias):
    """Prueba cada vía en orden; devuelve (resultado, via) o acumula fallos."""
    fallos = []
    for nombre, funcion in vias:
        try:
            return funcion(), nombre, fallos
        except FalloVia as e:
            fallos.append(str(e))
        except Exception as e:  # respuesta rara: siguiente vía, sin rendirse
            fallos.append(f"{nombre}: respuesta inesperada ({e})")
    return None, None, fallos


def sin_salida(fallos):
    print("No se pudo leer Reddit por ninguna vía. Detalle honesto:")
    for f in fallos:
        print(f"  - {f}")
    print("\nQué hacer: si falta la API oficial, registra la app gratuita "
          "(GUIA-DAVID.md). Si Reddit bloquea tu IP, espera unos minutos y "
          "reintenta; la caché evita repetir peticiones.")
    return 1


def _avisar_fallos(fallos):
    for f in fallos:
        print(f"(vía caída, se probó la siguiente) {f}", file=sys.stderr)


def listado(ruta_json, ruta_rss, ruta_old, limite, parsear=posts_de_json):
    """Devuelve (posts, via, fallos) probando la cadena de vías."""
    cred = cargar_credenciales()
    sep = "&" if "?" in ruta_json else "?"

    def via_oauth():
        token = token_oauth(cred)
        url = f"https://oauth.reddit.com{ruta_json}{sep}limit={limite}&raw_json=1"
        cuerpo = pedir(url, "API oficial", {"Authorization": f"bearer {token}"})
        return parsear(json.loads(cuerpo))

    def via_json():
        url = f"https://www.reddit.com{ruta_json}.json{sep}limit={limite}&raw_json=1"
        return parsear(json.loads(pedir(url, "JSON público")))

    def via_rss():
        base = ruta_rss if ".rss" in ruta_rss else ruta_rss + ".rss"
        sep_rss = "&" if "?" in base else "?"
        return posts_de_rss(pedir(
            f"https://www.reddit.com{base}{sep_rss}limit={limite}", "RSS"))[:limite]

    def via_old():
        sep_old = "&" if "?" in ruta_old else "?"
        return posts_de_old(pedir(
            f"https://old.reddit.com{ruta_old}{sep_old}limit={limite}",
            "old.reddit"))[:limite]

    return intentar([("API oficial", via_oauth), ("JSON público", via_json),
                     ("RSS", via_rss), ("old.reddit", via_old)])


def comando_buscar(args):
    q = urllib.parse.quote(args.consulta)
    sub = f"/r/{args.subreddit}" if args.subreddit else ""
    extra = "&restrict_sr=1" if args.subreddit else ""
    ruta = f"{sub}/search?q={q}&sort={args.orden}&t={args.tiempo}{extra}"
    posts, via, fallos = listado(ruta, f"{sub}/search.rss?q={q}",
                                 f"{sub}/search?q={q}&sort={args.orden}",
                                 args.limite)
    if posts is None:
        return sin_salida(fallos)
    _avisar_fallos(fallos)
    donde = f" en r/{args.subreddit}" if args.subreddit else ""
    return entregar(posts, via, args, f"Reddit: «{args.consulta}»{donde}")


def comando_subreddit(args):
    extra = f"?t={args.tiempo}" if args.orden == "top" else ""
    posts, via, fallos = listado(f"/r/{args.nombre}/{args.orden}{extra}",
                                 f"/r/{args.nombre}",
                                 f"/r/{args.nombre}/{args.orden}/", args.limite)
    if posts is None:
        return sin_salida(fallos)
    _avisar_fallos(fallos)
    return entregar(posts, via, args, f"Reddit: r/{args.nombre} ({args.orden})")


def comando_usuario(args):
    nombre = args.nombre
    for prefijo in ("u/", "/u/", "/"):
        if nombre.startswith(prefijo):
            nombre = nombre[len(prefijo):]
            break
    rutas = {
        "publicaciones": (f"/user/{nombre}/submitted", posts_de_json),
        "comentarios": (f"/user/{nombre}/comments", comentarios_de_json),
        "todo": (f"/user/{nombre}/overview", None),
    }
    ruta, parsear = rutas[args.tipo]

    def parsear_todo(datos):
        return posts_de_json(datos) + comentarios_de_json(datos)

    posts, via, fallos = listado(ruta, f"/user/{nombre}", f"/user/{nombre}/",
                                 args.limite, parsear=parsear or parsear_todo)
    if posts is None:
        return sin_salida(fallos)
    _avisar_fallos(fallos)
    return entregar(posts[:args.limite], via, args,
                    f"Reddit: u/{nombre} ({args.tipo})")


def id_de_hilo(entrada):
    m = re.search(r"/comments/([a-z0-9]+)", entrada)
    if m:
        return m.group(1)
    if re.fullmatch(r"[a-z0-9]+", entrada):
        return entrada
    raise SystemExit(f"No reconozco el hilo: {entrada} (pega la URL completa o el id)")


def ordenar_comentarios(comentarios, orden):
    if orden == "top":
        return sorted(comentarios,
                      key=lambda c: (c["votos"] is None, -(c["votos"] or 0)))
    if orden == "new":
        return sorted(comentarios, key=lambda c: -(c["creado"] or 0))
    if orden == "old":
        return sorted(comentarios, key=lambda c: (c["creado"] or 0))
    return comentarios


def comando_hilo(args):
    hid = id_de_hilo(args.hilo)
    cred = cargar_credenciales()

    def leer_json(base, cabeceras, via):
        cuerpo = pedir(f"{base}/comments/{hid}.json?limit=100"
                       f"&sort={args.orden_comentarios}&raw_json=1", via, cabeceras)
        datos = json.loads(cuerpo)
        post = posts_de_json(datos[0])[0]
        comentarios = []

        def recoger(nodos, nivel=0):
            for n in nodos:
                if n.get("kind") != "t1":
                    continue
                d = n["data"]
                comentarios.append({"nivel": nivel, "autor": d.get("author", "?"),
                                    "votos": d.get("score"),
                                    "cuerpo": d.get("body", ""),
                                    "creado": d.get("created_utc")})
                hijos = (d.get("replies") or {}).get("data", {}).get("children", [])
                recoger(hijos, nivel + 1)
        recoger(datos[1]["data"]["children"])
        comentarios = ordenar_comentarios(comentarios, args.orden_comentarios)
        return post, comentarios[:args.comentarios]

    def via_oauth():
        token = token_oauth(cred)
        return leer_json("https://oauth.reddit.com",
                         {"Authorization": f"bearer {token}"}, "API oficial")

    def via_json():
        return leer_json("https://www.reddit.com", {}, "JSON público")

    def via_rss():
        cuerpo = pedir(f"https://www.reddit.com/comments/{hid}.rss", "RSS")
        entradas = posts_de_rss(cuerpo)
        if not entradas:
            raise FalloVia("RSS", "hilo vacío por RSS")
        comentarios = [{"nivel": 0, "autor": e["autor"], "votos": None,
                        "cuerpo": e["texto"], "creado": None}
                       for e in entradas[1:]]
        return entradas[0], comentarios[:args.comentarios]

    resultado, via, fallos = intentar([
        ("API oficial", via_oauth), ("JSON público", via_json), ("RSS", via_rss),
    ])
    if resultado is None:
        return sin_salida(fallos)
    _avisar_fallos(fallos)
    post, comentarios = resultado
    modo = _modo(args)
    max_cuerpo = 220 if modo == "compacto" else 0 if modo == "detallado" else 500
    lineas = [formatear_posts([post], via, modo), "",
              f"Comentarios ({len(comentarios)}, orden {args.orden_comentarios}):"]
    for c in comentarios:
        sangria = "  " * min(c["nivel"], 4)
        votos_txt = f" · {c['votos']} votos" if c["votos"] is not None else ""
        lineas.append(f"{sangria}- u/{c['autor']}{votos_txt}: "
                      f"{limpiar(c['cuerpo'], max_cuerpo)}")
    texto = "\n".join(lineas)
    if args.guardar:
        destino = Path(args.guardar).expanduser()
        destino.parent.mkdir(parents=True, exist_ok=True)
        md = markdown_posts([post], via, f"Reddit: {post['titulo']}")
        md += "\n## Comentarios\n\n" + "\n".join(
            f"- **u/{c['autor']}**"
            + (f" · {c['votos']} votos" if c["votos"] is not None else "")
            + f": {limpiar(c['cuerpo'], 0)}" for c in comentarios) + "\n"
        destino.write_text(md, encoding="utf-8")
        print(f"[{via}] hilo y {len(comentarios)} comentarios guardados en {destino}")
        if modo != "detallado":
            print(texto)
            return 0
    print(texto)
    return 0


def comando_doctor(args):
    cred = cargar_credenciales()
    print(f"Diagnóstico de vías de Reddit (reddit.py {VERSION}):")
    print(f"  Credenciales API oficial: "
          f"{'sí, en ' + str(CONFIG) if cred.get('REDDIT_CLIENT_ID') else 'no (ver GUIA-DAVID.md)'}")
    n_cache = len(list(CACHE.glob('*.cache'))) if CACHE.exists() else 0
    print(f"  Caché: {n_cache} respuestas en {CACHE} "
          f"(caducidad {CACHE_TTL // 60} min)")
    pruebas = [
        ("API oficial", lambda: token_oauth(cred) and "token OK"),
        ("JSON público", lambda: posts_de_json(json.loads(pedir(
            "https://www.reddit.com/r/hyprland/hot.json?limit=1", "JSON público",
            usar_cache=False))) and "responde"),
        ("RSS", lambda: posts_de_rss(pedir(
            "https://www.reddit.com/r/hyprland/hot.rss?limit=1", "RSS",
            usar_cache=False)) and "responde"),
        ("old.reddit", lambda: posts_de_old(pedir(
            "https://old.reddit.com/r/hyprland/hot/", "old.reddit",
            usar_cache=False)) and "responde"),
    ]
    for nombre, prueba in pruebas:
        try:
            print(f"  {nombre}: OK ({prueba()})")
        except Exception as e:
            print(f"  {nombre}: FALLA ({e})")
    print("  Sesión en tu navegador: no se puede probar desde aquí; "
          "si estás conectado en Reddit, Claude puede leer desde esa sesión.")
    return 0


def comando_configurar(args):
    CONFIG.parent.mkdir(parents=True, exist_ok=True)
    if CONFIG.exists() and not args.forzar:
        print(f"Ya existe {CONFIG}. Edítalo o usa --forzar para recrearlo.")
        return 0
    CONFIG.write_text(
        "# Credenciales de TU app de Reddit. SOLO en tu PC.\n"
        "# Nunca subas este fichero a GitHub ni lo pegues en un chat.\n"
        "REDDIT_CLIENT_ID=\n"
        "REDDIT_CLIENT_SECRET=\n"
        "REDDIT_USERNAME=\n"
        "REDDIT_PASSWORD=\n", encoding="utf-8")
    CONFIG.chmod(0o600)
    print(f"Creado {CONFIG} (solo lectura para ti).")
    print("Rellénalo siguiendo GUIA-DAVID.md y prueba: python3 reddit.py doctor")
    return 0


def comando_cache(args):
    if args.accion == "limpiar":
        n = 0
        if CACHE.exists():
            for f in list(CACHE.glob("*.cache")) + list(CACHE.glob("*.meta")):
                f.unlink()
                n += 1
        print(f"Caché limpiada: {n} ficheros borrados de {CACHE}")
        return 0
    entradas = sorted(CACHE.glob("*.cache")) if CACHE.exists() else []
    total = sum(f.stat().st_size for f in entradas)
    print(f"Caché en {CACHE}: {len(entradas)} respuestas, {total // 1024} KB, "
          f"caducidad {CACHE_TTL // 60} min")
    for f in entradas[:20]:
        meta = CACHE / f"{f.stem}.meta"
        url = ""
        if meta.exists():
            try:
                url = json.loads(meta.read_text(encoding="utf-8")).get("url", "")
            except ValueError:
                pass
        edad = int((time.time() - f.stat().st_mtime) // 60)
        print(f"  hace {edad} min  {url}")
    return 0


def _opciones_comunes(p):
    p.add_argument("--limite", type=int, default=10, help="máximo de resultados")
    p.add_argument("--compacto", action="store_true",
                   help="salida corta, pocos tokens")
    p.add_argument("--detallado", action="store_true",
                   help="texto completo y más metadatos")
    p.add_argument("--guardar", metavar="FICHERO",
                   help="guardar el resultado en Markdown")
    p.add_argument("--sin-cache", action="store_true", help="ignorar la caché")
    p.add_argument("--cache-minutos", type=int, default=None,
                   help="caducidad de la caché en minutos")


def main(argv=None):
    global SIN_CACHE, CACHE_TTL
    p = argparse.ArgumentParser(
        description="Leer Reddit sin rendirse al primer bloqueo")
    p.add_argument("--version", action="version", version=f"reddit.py {VERSION}")
    sub = p.add_subparsers(dest="comando", required=True)

    b = sub.add_parser("buscar", help="buscar en Reddit o en un subreddit")
    b.add_argument("consulta")
    b.add_argument("--subreddit", help="limitar a un subreddit concreto")
    b.add_argument("--orden", choices=["relevance", "new", "top", "comments"],
                   default="relevance")
    b.add_argument("--tiempo", choices=["all", "hour", "day", "week", "month", "year"],
                   default="all")
    _opciones_comunes(b)
    b.set_defaults(func=comando_buscar)

    s = sub.add_parser("subreddit", help="leer un subreddit")
    s.add_argument("nombre")
    s.add_argument("--orden", choices=["hot", "new", "top", "rising"], default="hot")
    s.add_argument("--tiempo", choices=["day", "week", "month", "year", "all"],
                   default="week", help="periodo para --orden top")
    _opciones_comunes(s)
    s.set_defaults(func=comando_subreddit)

    u = sub.add_parser("usuario", help="leer publicaciones/comentarios de un usuario")
    u.add_argument("nombre", help="usuario, con o sin u/")
    u.add_argument("--tipo", choices=["publicaciones", "comentarios", "todo"],
                   default="publicaciones")
    _opciones_comunes(u)
    u.set_defaults(func=comando_usuario)

    h = sub.add_parser("hilo", help="leer un hilo y sus comentarios")
    h.add_argument("hilo", help="URL completa o id del hilo")
    h.add_argument("--comentarios", type=int, default=20)
    h.add_argument("--orden-comentarios", choices=["top", "new", "old"],
                   default="top")
    _opciones_comunes(h)
    h.set_defaults(func=comando_hilo)

    d = sub.add_parser("doctor", help="probar qué vías funcionan aquí")
    d.set_defaults(func=comando_doctor)

    c = sub.add_parser("configurar", help="crear el fichero local de credenciales")
    c.add_argument("--forzar", action="store_true")
    c.set_defaults(func=comando_configurar)

    ca = sub.add_parser("cache", help="ver o limpiar la caché local")
    ca.add_argument("accion", nargs="?", choices=["ver", "limpiar"], default="ver")
    ca.set_defaults(func=comando_cache)

    args = p.parse_args(argv)
    SIN_CACHE = getattr(args, "sin_cache", False)
    if getattr(args, "cache_minutos", None):
        CACHE_TTL = args.cache_minutos * 60
    return args.func(args)


if __name__ == "__main__":
    sys.exit(main())
