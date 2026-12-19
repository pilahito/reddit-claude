#!/usr/bin/env python3
"""Tests de parseo, cadena de vías, formatos y reintentos. Sin red real."""
import importlib.util
import json
import sys
import unittest
import urllib.error
from pathlib import Path
from unittest import mock

RUTA = Path(__file__).resolve().parent.parent / "skill" / "reddit-sin-bloqueo" / "reddit.py"
spec = importlib.util.spec_from_file_location("reddit", RUTA)
reddit = importlib.util.module_from_spec(spec)
spec.loader.exec_module(reddit)

LISTADO = {"data": {"children": [
    {"kind": "t3", "data": {"title": "Dotfiles <b>guapos</b>", "subreddit": "hyprland",
                            "author": "ana", "score": 42, "num_comments": 7,
                            "selftext": "hola &amp; adiós", "is_self": True,
                            "url": "https://www.reddit.com/r/hyprland/comments/abc/x/",
                            "permalink": "/r/hyprland/comments/abc/x/",
                            "created_utc": 1766000000, "link_flair_text": "Screenshot",
                            "over_18": False}},
    {"kind": "t1", "data": {"link_title": "Dotfiles guapos", "subreddit": "hyprland",
                            "author": "luis", "score": 5, "body": "muy bueno",
                            "permalink": "/r/hyprland/comments/abc/x/def/",
                            "created_utc": 1766001000}},
]}}

RSS = b"""<?xml version="1.0"?><feed xmlns="http://www.w3.org/2005/Atom">
<entry><title>Tema RSS</title><link href="https://www.reddit.com/r/hyprland/comments/xyz/tema_rss/"/>
<author><name>/u/pepe</name></author><content>contenido</content></entry></feed>"""

OLD = b'''<html><div class="thing id-t3_abc" data-subreddit="hyprland"
data-permalink="/r/hyprland/comments/abc/x/"><div class="score unvoted">12</div>
<a class="title may-blank" href="/r/hyprland/comments/abc/x/">Titulo old</a>
<a class="author may-blank" href="/user/ana">ana</a></div></html>'''


class Parseo(unittest.TestCase):
    def test_posts_json(self):
        posts = reddit.posts_de_json(LISTADO)
        self.assertEqual(len(posts), 1)
        self.assertEqual(posts[0]["votos"], 42)
        self.assertEqual(posts[0]["flair"], "Screenshot")

    def test_comentarios_json(self):
        coms = reddit.comentarios_de_json(LISTADO)
        self.assertEqual(len(coms), 1)
        self.assertEqual(coms[0]["tipo"], "comentario")
        self.assertEqual(coms[0]["texto"], "muy bueno")

    def test_rss(self):
        posts = reddit.posts_de_rss(RSS)
        self.assertEqual(posts[0]["subreddit"], "hyprland")
        self.assertEqual(posts[0]["autor"], "pepe")

    def test_old(self):
        posts = reddit.posts_de_old(OLD)
        self.assertEqual(posts[0]["titulo"], "Titulo old")
        self.assertEqual(posts[0]["votos"], "12")

    def test_id_hilo(self):
        self.assertEqual(reddit.id_de_hilo(
            "https://www.reddit.com/r/hyprland/comments/abc123/titulo/"), "abc123")
        self.assertEqual(reddit.id_de_hilo("abc123"), "abc123")


class Cadena(unittest.TestCase):
    def test_segunda_via_si_primera_falla(self):
        def falla():
            raise reddit.FalloVia("API oficial", "sin credenciales")
        resultado, via, fallos = reddit.intentar(
            [("API oficial", falla), ("JSON público", lambda: ["ok"])])
        self.assertEqual(resultado, ["ok"])
        self.assertEqual(via, "JSON público")
        self.assertEqual(len(fallos), 1)

    def test_todas_fallan(self):
        def falla(nombre):
            def _f():
                raise reddit.FalloVia(nombre, "HTTP 403")
            return _f
        resultado, via, fallos = reddit.intentar(
            [("a", falla("a")), ("b", falla("b"))])
        self.assertIsNone(resultado)
        self.assertEqual(len(fallos), 2)


class Formatos(unittest.TestCase):
    def setUp(self):
        self.posts = reddit.posts_de_json(LISTADO)

    def test_compacto_corto(self):
        salida = reddit.formatear_posts(self.posts, "API oficial", "compacto")
        self.assertIn("[API oficial] 1 resultados", salida)
        self.assertIn("42v", salida)
        self.assertLess(len(salida), 220)

    def test_detallado_con_fecha_y_flair(self):
        salida = reddit.formatear_posts(self.posts, "API oficial", "detallado")
        self.assertIn("Screenshot", salida)
        self.assertIn("2025-", salida)

    def test_markdown(self):
        md = reddit.markdown_posts(self.posts, "API oficial", "Prueba")
        self.assertTrue(md.startswith("# Prueba"))
        self.assertIn("https://www.reddit.com/r/hyprland/comments/abc/x/", md)

    def test_orden_comentarios(self):
        coms = [{"autor": "a", "votos": 1, "creado": 30, "nivel": 0, "cuerpo": ""},
                {"autor": "b", "votos": 9, "creado": 10, "nivel": 0, "cuerpo": ""},
                {"autor": "c", "votos": 5, "creado": 20, "nivel": 0, "cuerpo": ""}]
        self.assertEqual([c["autor"] for c in reddit.ordenar_comentarios(coms, "top")],
                         ["b", "c", "a"])
        self.assertEqual([c["autor"] for c in reddit.ordenar_comentarios(coms, "new")],
                         ["a", "c", "b"])
        self.assertEqual([c["autor"] for c in reddit.ordenar_comentarios(coms, "old")],
                         ["b", "c", "a"])


class Reintentos(unittest.TestCase):
    def test_reintenta_429_y_luego_ok(self):
        error = urllib.error.HTTPError("https://x", 429, "Too Many", {}, None)
        ok = mock.Mock()
        ok.read.return_value = b"{}"
        ok.__enter__ = mock.Mock(return_value=ok)
        ok.__exit__ = mock.Mock(return_value=False)
        with mock.patch.object(reddit.urllib.request, "urlopen",
                               side_effect=[error, ok]), \
             mock.patch.object(reddit.time, "sleep", lambda s: None), \
             mock.patch.object(reddit, "PAUSA", 0):
            cuerpo = reddit.pedir("https://ejemplo.invalid/x", "JSON público",
                                  usar_cache=False)
        self.assertEqual(cuerpo, b"{}")

    def test_403_no_reintenta(self):
        error = urllib.error.HTTPError("https://x", 403, "Blocked", {}, None)
        with mock.patch.object(reddit.urllib.request, "urlopen",
                               side_effect=error) as abrir, \
             mock.patch.object(reddit, "PAUSA", 0):
            with self.assertRaises(reddit.FalloVia):
                reddit.pedir("https://ejemplo.invalid/y", "JSON público",
                             usar_cache=False)
        self.assertEqual(abrir.call_count, 1)

    def test_espera_retry_after(self):
        error = urllib.error.HTTPError("https://x", 429, "Too Many",
                                       {"Retry-After": "7"}, None)
        self.assertEqual(reddit._espera_reintento(error, 0), 7.0)


if __name__ == "__main__":
    unittest.main(verbosity=2)
