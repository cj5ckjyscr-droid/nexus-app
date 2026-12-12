"""Guardar sin apilar el historial: el servidor responde con la URL de
destino (y conserva el mensaje) cuando el formulario llega en segundo plano."""
from django.contrib.messages import get_messages
from django.urls import reverse

from .models import Partido, Torneo
from .services import campeonato as motor
from .tests_relampago import RelampagoBase


class EnvioSinHistorialTest(RelampagoBase):
    def setUp(self):
        super().setUp()
        self.crear_relampago()
        self.torneo = Torneo.objects.get(es_relampago=True)
        self.url_equipos = reverse('equipos_relampago', args=[self.torneo.id])

    def test_envio_en_segundo_plano_responde_con_destino_y_guarda_el_mensaje(self):
        r = self.client.post(self.url_equipos, {'accion': 'lote', 'nombres': "Los Pinos\nSan Roque"},
                             HTTP_X_NEXUS_ENVIO='1')
        self.assertEqual(r.status_code, 200)
        self.assertEqual(r.json(), {'redirigir': self.url_equipos})
        siguiente = self.client.get(self.url_equipos)
        self.assertTrue(any('inscritos' in str(m) for m in get_messages(siguiente.wsgi_request)))

    def test_envio_normal_sigue_redirigiendo(self):
        r = self.client.post(self.url_equipos, {'accion': 'lote', 'nombres': "Los Pinos"})
        self.assertEqual(r.status_code, 302)

    def test_marcador_en_segundo_plano(self):
        self.client.post(self.url_equipos, {'accion': 'lote', 'nombres': "Los Pinos\nSan Roque\nTumbaco\nConocoto"})
        motor.iniciar_campeonato(self.torneo, 'LIGA')
        p = Partido.objects.filter(torneo=self.torneo).first()
        url = reverse('vocalia_relampago', args=[p.id])
        r = self.client.post(url, {'accion': 'guardar', 'goles_local': '12', 'goles_visita': '0'}, HTTP_X_NEXUS_ENVIO='1')
        self.assertEqual(r.json()['redirigir'], url)
        p.refresh_from_db()
        self.assertEqual((p.goles_local, p.goles_visita), (12, 0))

    def test_paginas_con_sesion_no_quedan_en_cache(self):
        r = self.client.get(reverse('gestionar_finanzas'))
        self.assertEqual(r['Cache-Control'], 'no-store')
        self.client.logout()
        r = self.client.get(reverse('landing_principal'))
        self.assertNotEqual(r.get('Cache-Control'), 'no-store')
