"""Modo navideño y avisos flotantes."""
from datetime import date, timedelta

from django.contrib.messages import constants
from django.test import TestCase, override_settings
from django.utils import timezone

from .context_processors import es_temporada_navidad
from .tests import DosCanchasTestCase


class TemporadaNavidadTest(TestCase):
    @override_settings(NEXUS_NAVIDAD='auto')
    def test_auto_del_1_de_diciembre_al_6_de_enero(self):
        self.assertTrue(es_temporada_navidad(date(2026, 12, 1)))
        self.assertTrue(es_temporada_navidad(date(2026, 12, 24)))
        self.assertTrue(es_temporada_navidad(date(2027, 1, 6)))
        self.assertFalse(es_temporada_navidad(date(2027, 1, 7)))
        self.assertFalse(es_temporada_navidad(date(2026, 11, 30)))
        self.assertFalse(es_temporada_navidad(date(2026, 7, 15)))

    @override_settings(NEXUS_NAVIDAD='si')
    def test_se_puede_forzar_encendido(self):
        self.assertTrue(es_temporada_navidad(date(2026, 7, 15)))

    @override_settings(NEXUS_NAVIDAD='no')
    def test_se_puede_apagar(self):
        self.assertFalse(es_temporada_navidad(date(2026, 12, 24)))


@override_settings(NEXUS_NAVIDAD='si')
class PantallasNavidenasTest(DosCanchasTestCase):
    def test_las_vistas_cargan_la_decoracion(self):
        r = self.client.get('/')
        self.assertContains(r, 'class="navidad"')
        self.assertContains(r, 'core/navidad.css')
        self.assertContains(r, 'core/navidad.js')

    @override_settings(NEXUS_NAVIDAD='no')
    def test_fuera_de_temporada_no_hay_decoracion(self):
        r = self.client.get('/')
        self.assertNotContains(r, 'class="navidad"')
        self.assertNotContains(r, 'core/navidad.css')

    def test_los_carnets_no_cambian(self):
        self.client.login(username='org_a', password='pass12345')
        r = self.client.get(f'/imprimir-carnets/{self.equipo_a.id}/')
        self.assertEqual(r.status_code, 200)
        self.assertNotContains(r, 'navidad')

    def test_imagen_de_horarios_navidena(self):
        self.partido_a.estado = 'PROG'
        self.partido_a.fecha_hora = timezone.now() + timedelta(days=1)
        self.partido_a.save()
        self.client.login(username='org_a', password='pass12345')
        r = self.client.get('/horarios/imagen/')
        self.assertContains(r, 'class="poster nv"')
        self.assertContains(r, 'Programación navideña')
        self.assertContains(r, 'Feliz Navidad')

    @override_settings(NEXUS_NAVIDAD='no')
    def test_imagen_de_horarios_normal_fuera_de_temporada(self):
        self.client.login(username='org_a', password='pass12345')
        r = self.client.get('/horarios/imagen/')
        self.assertContains(r, 'Programación oficial')
        self.assertNotContains(r, 'Feliz Navidad')

    def test_la_vocalia_no_lleva_nieve(self):
        self.client.login(username='org_a', password='pass12345')
        r = self.client.get('/vocalia/app/')
        self.assertContains(r, 'data-sin-nieve')


class AvisosFlotantesTest(DosCanchasTestCase):
    def test_mensajes_del_servidor_usan_los_avisos_nuevos(self):
        self.client.login(username='org_a', password='pass12345')
        sesion = self.client.session
        sesion.save()
        from django.contrib.messages.storage.cookie import CookieStorage
        from django.http import HttpRequest
        req = HttpRequest()
        almacen = CookieStorage(req)
        almacen.add(constants.SUCCESS, '✅ Partido agendado con éxito.')
        almacen.add(constants.ERROR, '⛔ No se pudo.')
        from django.http import HttpResponse
        resp = HttpResponse()
        almacen.update(resp)
        self.client.cookies['messages'] = resp.cookies['messages'].value
        r = self.client.get('/torneos/')
        html = r.content.decode()
        self.assertIn('id="nxAvisos"', html)
        self.assertIn('nx-noti nx-noti-exito', html)
        self.assertIn('nx-noti nx-noti-error', html)
        self.assertIn('core/avisos.js', html)
        # Ya no quedan los toasts de Bootstrap (ni duplicados)
        self.assertNotIn('class="toast', html)
        self.assertEqual(html.count('Partido agendado con éxito.'), 1)

    def test_programar_partidos_no_repite_los_mensajes(self):
        self.client.login(username='org_a', password='pass12345')
        r = self.client.get('/programar/')
        self.assertEqual(r.status_code, 200)
        self.assertNotContains(r, 'toast-container')

    def test_service_worker_guarda_los_archivos_nuevos(self):
        cuerpo = self.client.get('/sw.js').content.decode()
        self.assertIn('core/avisos.js', cuerpo)
        self.assertIn('core/avisos.css', cuerpo)
