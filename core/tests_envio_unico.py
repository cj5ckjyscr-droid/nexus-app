"""Cero duplicados: el mismo envío (mismo código _envio) se procesa una sola vez."""
import uuid

from django.contrib.auth.models import User
from django.test import TestCase
from django.urls import reverse

from .models import Categoria, ComplejoDeportivo, EnvioProcesado, Equipo, Pago, Torneo


class EnvioUnicoTest(TestCase):
    def setUp(self):
        self.u = User.objects.create_user('dueno_pagos', password='x')
        c = ComplejoDeportivo.objects.create(nombre='La Venecia', slug='la-venecia', organizador=self.u)
        t = Torneo.objects.create(complejo=c, nombre='Copa', organizador=self.u, costo_inscripcion=200,
                                  categoria=Categoria.objects.create(complejo=c, nombre='Libre'))
        self.eq = Equipo.objects.create(torneo=t, nombre='Barrio Central', estado_inscripcion='APROBADO')
        self.client.login(username='dueno_pagos', password='x')
        self.url = reverse('registrar_pago')

    def datos(self, **extra):
        d = {'equipo': self.eq.id, 'monto': '25.00', 'fecha': '2026-12-14', 'observacion': 'Abono'}
        d.update(extra)
        return d

    def test_mismo_codigo_crea_un_solo_pago(self):
        codigo = str(uuid.uuid4())
        r1 = self.client.post(self.url, self.datos(_envio=codigo))
        r2 = self.client.post(self.url, self.datos(_envio=codigo))
        self.assertEqual(Pago.objects.count(), 1)
        self.assertEqual(r1.status_code, 302)
        self.assertEqual(r2.status_code, 302)
        self.assertEqual(r1['Location'], r2['Location'])

    def test_sin_codigo_funciona_como_antes(self):
        self.client.post(self.url, self.datos())
        self.client.post(self.url, self.datos())
        self.assertEqual(Pago.objects.count(), 2)

    def test_codigo_invalido_se_ignora(self):
        self.client.post(self.url, self.datos(_envio='no-es-uuid'))
        self.assertEqual(Pago.objects.count(), 1)
        self.assertEqual(EnvioProcesado.objects.count(), 0)

    def test_formulario_con_error_permite_reintentar_con_el_mismo_codigo(self):
        codigo = str(uuid.uuid4())
        r = self.client.post(self.url, self.datos(_envio=codigo, monto=''))
        self.assertEqual(r.status_code, 200)
        self.assertFalse(EnvioProcesado.objects.filter(codigo=codigo).exists())
        self.client.post(self.url, self.datos(_envio=codigo))
        self.assertEqual(Pago.objects.count(), 1)

    def test_codigo_de_otro_usuario_no_se_reutiliza(self):
        codigo = str(uuid.uuid4())
        self.client.post(self.url, self.datos(_envio=codigo))
        otro = User.objects.create_user('intruso', password='x')
        self.client.force_login(otro)
        r = self.client.post(self.url, self.datos(_envio=codigo))
        self.assertEqual(r.status_code, 409)
