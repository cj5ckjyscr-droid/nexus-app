"""Avisos push: con el envío simulado (no sale nada a internet)."""
import json
from datetime import timedelta
from unittest import mock

from django.contrib.auth.models import User
from django.test import TestCase, override_settings
from django.urls import reverse
from django.utils import timezone

from . import notificaciones
from .models import (Categoria, ComplejoDeportivo, Equipo, Partido, Seguimiento, SuscripcionPush, Torneo)
from .services import campeonato as motor

CLAVES = dict(VAPID_PUBLICA='BPublica', VAPID_PRIVADA='privada', TAREAS_TOKEN='token-de-prueba')


class ErrorPush(Exception):
    def __init__(self, estado):
        super().__init__('push')
        self.response = mock.Mock(status_code=estado)


@override_settings(**CLAVES)
class PushTest(TestCase):
    def setUp(self):
        notificaciones.EN_HILO = False
        self.addCleanup(setattr, notificaciones, 'EN_HILO', True)
        self.enviado = mock.Mock()
        p = mock.patch.object(notificaciones, '_webpush', return_value=(self.enviado, ErrorPush))
        p.start()
        self.addCleanup(p.stop)
        self.dueno = User.objects.create_user('dueno_px', password='x')
        self.dirigente = User.objects.create_user('dirigente_px', password='x')
        self.c = ComplejoDeportivo.objects.create(nombre='Conocoto', slug='conocoto-px', organizador=self.dueno)
        self.t = Torneo.objects.create(complejo=self.c, nombre='Copa Conocoto', organizador=self.dueno,
                                       categoria=Categoria.objects.create(complejo=self.c, nombre='Libre'))
        self.loc = Equipo.objects.create(torneo=self.t, nombre='Barrio Central', estado_inscripcion='APROBADO',
                                         dirigente=self.dirigente)
        self.vis = Equipo.objects.create(torneo=self.t, nombre='Juventud Norte', estado_inscripcion='APROBADO')
        motor.iniciar_campeonato(self.t, 'LIGA')
        self.p = Partido.objects.get(torneo=self.t)
        self.fan = SuscripcionPush.objects.create(endpoint='https://fcm.googleapis.com/fcm/send/fan', p256dh='k', auth='a')
        Seguimiento.objects.create(suscripcion=self.fan, equipo=self.vis)

    def destinos(self):
        return [c.kwargs['subscription_info']['endpoint'] for c in self.enviado.call_args_list]

    def test_en_vivo_avisa_a_seguidores_y_dirigentes(self):
        SuscripcionPush.objects.create(endpoint='https://fcm.googleapis.com/fcm/send/dir', p256dh='k', auth='a', usuario=self.dirigente)
        with self.captureOnCommitCallbacks(execute=True):
            self.p.estado = 'VIVO'
            self.p.save()
        self.assertCountEqual(self.destinos(), ['https://fcm.googleapis.com/fcm/send/fan', 'https://fcm.googleapis.com/fcm/send/dir'])
        datos = json.loads(self.enviado.call_args.kwargs['data'])
        self.assertEqual(datos['titulo'], 'Empezó el partido')

    def test_no_avisa_si_se_revierte(self):
        with self.captureOnCommitCallbacks(execute=False) as pendientes:
            self.p.estado = 'VIVO'
            self.p.save()
        self.assertEqual(len(pendientes), 1)
        self.enviado.assert_not_called()

    def test_recordatorio_una_sola_vez(self):
        Partido.objects.filter(id=self.p.id).update(fecha_hora=timezone.now() + timedelta(minutes=60), estado='PROG')
        url = reverse('tareas_recordatorios')
        for _ in range(2):
            with self.captureOnCommitCallbacks(execute=True):
                r = self.client.post(url, HTTP_X_TAREA_TOKEN='token-de-prueba')
        self.assertEqual(r.json()['recordatorios'], 0)
        self.assertEqual(self.enviado.call_count, 1)
        self.assertEqual(json.loads(self.enviado.call_args.kwargs['data'])['titulo'], 'Tu partido empieza en 1 hora')

    def test_cambiar_hora_rearma_el_recordatorio(self):
        Partido.objects.filter(id=self.p.id).update(recordatorio_enviado=True)
        self.p.refresh_from_db()
        self.p.fecha_hora = timezone.now() + timedelta(days=2)
        self.p.save()
        self.p.refresh_from_db()
        self.assertFalse(self.p.recordatorio_enviado)

    def test_tareas_sin_token_403(self):
        self.assertEqual(self.client.post(reverse('tareas_recordatorios')).status_code, 403)
        r = self.client.post(reverse('tareas_recordatorios'), HTTP_X_TAREA_TOKEN='otro')
        self.assertEqual(r.status_code, 403)

    def test_suscripcion_410_se_borra(self):
        self.enviado.side_effect = ErrorPush(410)
        with self.captureOnCommitCallbacks(execute=True):
            self.p.estado = 'VIVO'
            self.p.save()
        self.assertFalse(SuscripcionPush.objects.filter(id=self.fan.id).exists())

    def test_suscribir_y_seguir(self):
        sub = {'endpoint': 'https://fcm.googleapis.com/fcm/send/nuevo', 'keys': {'p256dh': 'k', 'auth': 'a'}}
        self.client.force_login(self.dirigente)
        r = self.client.post(reverse('push_suscribir'), json.dumps(sub), content_type='application/json')
        self.assertEqual(r.status_code, 200)
        self.assertEqual(SuscripcionPush.objects.get(endpoint=sub['endpoint']).usuario, self.dirigente)
        datos = json.dumps({'endpoint': sub['endpoint'], 'torneo': self.t.id})
        self.assertTrue(self.client.post(reverse('push_seguir'), datos, content_type='application/json').json()['siguiendo'])
        self.assertFalse(self.client.post(reverse('push_seguir'), datos, content_type='application/json').json()['siguiendo'])
        # Al cerrar sesión el teléfono queda anónimo: ya no recibe avisos privados.
        self.client.logout()
        self.client.post(reverse('push_suscribir'), json.dumps(sub), content_type='application/json')
        self.assertIsNone(SuscripcionPush.objects.get(endpoint=sub['endpoint']).usuario)

    def test_solicitud_avisa_al_dueno(self):
        SuscripcionPush.objects.create(endpoint='https://fcm.googleapis.com/fcm/send/dueno', p256dh='k', auth='a', usuario=self.dueno)
        with self.captureOnCommitCallbacks(execute=True):
            Equipo.objects.create(torneo=self.t, nombre='Deportivo Sur', estado_inscripcion='PENDIENTE')
        self.assertEqual(self.destinos(), ['https://fcm.googleapis.com/fcm/send/dueno'])

    @override_settings(VAPID_PUBLICA='', VAPID_PRIVADA='')
    def test_sin_claves_no_envia(self):
        with self.captureOnCommitCallbacks(execute=True):
            self.p.estado = 'VIVO'
            self.p.save()
        self.enviado.assert_not_called()


@override_settings(**CLAVES)
class PushDestinosTest(TestCase):
    def test_solo_servicios_push_conocidos(self):
        llaves = {'p256dh': 'k', 'auth': 'a'}
        for malo in ('https://169.254.169.254/latest', 'https://intranet.local/x', 'https://fcm.googleapis.com.evil.com/x',
                     'http://fcm.googleapis.com/fcm/send/x'):
            r = self.client.post(reverse('push_suscribir'), json.dumps({'endpoint': malo, 'keys': llaves}),
                                 content_type='application/json')
            self.assertEqual(r.status_code, 400, malo)
        r = self.client.post(reverse('push_suscribir'), json.dumps(
            {'endpoint': 'https://fcm.googleapis.com/fcm/send/abc', 'keys': llaves}), content_type='application/json')
        self.assertEqual(r.status_code, 200)
        self.assertFalse(SuscripcionPush.objects.exclude(endpoint__startswith='https://fcm.googleapis.com/').exists())

    def test_no_envia_a_destino_desconocido_guardado(self):
        enviado = mock.Mock()
        with mock.patch.object(notificaciones, '_webpush', return_value=(enviado, ErrorPush)):
            notificaciones._enviar_a([(1, 'https://169.254.169.254/x', 'k', 'a')], {'titulo': 't'})
        enviado.assert_not_called()
