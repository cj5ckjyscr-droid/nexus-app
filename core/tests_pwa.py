"""App instalable: service worker, manifest y página sin internet."""
import json

from django.test import TestCase


class PwaTest(TestCase):
    def test_service_worker_en_la_raiz(self):
        r = self.client.get('/sw.js')
        self.assertEqual(r.status_code, 200)
        self.assertTrue(r['Content-Type'].startswith('application/javascript'))
        self.assertEqual(r['Service-Worker-Allowed'], '/')
        self.assertEqual(r['Cache-Control'], 'no-cache')
        cuerpo = r.content.decode()
        self.assertIn('nexus-v', cuerpo)
        self.assertIn('/sin-internet/', cuerpo)

    def test_manifest(self):
        r = self.client.get('/manifest.webmanifest')
        self.assertEqual(r.status_code, 200)
        datos = json.loads(r.content)
        self.assertEqual(datos['display'], 'standalone')
        tamanos = {i['sizes'] for i in datos['icons']}
        self.assertTrue({'192x192', '512x512'} <= tamanos)
        self.assertTrue(any(i.get('purpose') == 'maskable' for i in datos['icons']))

    def test_pagina_sin_internet(self):
        r = self.client.get('/sin-internet/')
        self.assertEqual(r.status_code, 200)
        self.assertContains(r, 'Necesitas internet para esto')

    def test_base_enlaza_manifest_y_app(self):
        r = self.client.get('/')
        self.assertContains(r, 'rel="manifest"')
        self.assertContains(r, 'apple-touch-icon')
        self.assertContains(r, 'core/app.js')


class VersionServiceWorkerTest(TestCase):
    """Si cambia un archivo de la app (aunque su URL sea la misma), cambia la
    versión: el teléfono descarta lo guardado y baja lo nuevo."""

    def test_version_cambia_con_el_contenido(self):
        import re
        from unittest import mock
        from core import views_app

        def version():
            return re.search(r"nexus-(v[0-9a-f]+)", self.client.get('/sw.js').content.decode()).group(1)

        with mock.patch.object(views_app, '_huella_estaticos', return_value='aaa'):
            a = version()
        with mock.patch.object(views_app, '_huella_estaticos', return_value='bbb'):
            b = version()
        self.assertNotEqual(a, b)

    def test_huella_lee_los_archivos(self):
        from core import views_app
        self.assertRegex(views_app._huella_estaticos(), r'^[0-9a-f]{40}$')
