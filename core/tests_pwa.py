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
