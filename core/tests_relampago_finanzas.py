"""Páginas del organizador que tocan equipos: los del relámpago no tienen
dirigente y ninguna debe romperse por eso."""
from django.urls import reverse

from .models import Equipo, Pago, Sancion, Torneo
from .services import campeonato as motor
from .tests_relampago import RelampagoBase


class FinanzasConRelampagoTest(RelampagoBase):
    def setUp(self):
        super().setUp()
        self.crear_relampago(costo="15")
        self.torneo = Torneo.objects.get(es_relampago=True)
        self.client.post(reverse('equipos_relampago', args=[self.torneo.id]),
                         {'accion': 'lote', 'nombres': "Los Pinos\nSan Roque\nLa Floresta\nChillogallo"})
        # Como en la cancha: además hay torneos normales con inscripción abierta.
        for nombre in ("Liga Barrial de Conocoto", "Copa Máster Sangolquí"):
            Torneo.objects.create(complejo=self.complejo, nombre=nombre, organizador=self.org,
                                  categoria=self.cat, inscripcion_abierta=True)

    def abrir(self, nombre, *args):
        try:
            r = self.client.get(reverse(nombre, args=args))
        except Exception as e:  # noqa: BLE001 — queremos ver el error, no un 500 genérico
            self.fail(f"{nombre}: {type(e).__name__}: {e}")
        self.assertIn(r.status_code, (200, 302), nombre)
        return r

    def test_paginas_de_finanzas_cargan(self):
        r = self.abrir('gestionar_finanzas')
        self.assertContains(r, "Los Pinos")
        for nombre in ('cierre_diario_caja', 'trazabilidad_financiera', 'gestionar_solicitudes', 'dashboard'):
            self.abrir(nombre)

    def test_abono_pago_y_recibo_de_equipo_relampago(self):
        equipo = Equipo.objects.get(torneo=self.torneo, nombre="Los Pinos")
        sancion = Sancion.objects.get(equipo=equipo)
        self.client.post(reverse('cobrar_sancion', args=[sancion.id]), {'monto_abono': '5'})
        sancion.refresh_from_db()
        self.assertEqual(sancion.monto_pagado, 5)
        self.abrir('gestionar_finanzas')
        self.abrir('historial_pagos_equipo', equipo.id)
        pago = Pago.objects.create(equipo=equipo, monto=10)
        self.abrir('generar_recibo_pago_pdf', pago.id)
        self.abrir('notificar_equipo_whatsapp', equipo.id)

    def test_equipo_tardio_se_incorpora_y_no_va_a_solicitudes(self):
        motor.iniciar_campeonato(self.torneo, 'LIGA')
        self.client.post(reverse('equipos_relampago', args=[self.torneo.id]),
                         {'accion': 'lote', 'nombres': "Atlético Tumbaco"})
        tardio = Equipo.objects.get(nombre="Atlético Tumbaco")
        self.assertEqual(tardio.estado_inscripcion, 'PENDIENTE')
        r = self.abrir('gestionar_solicitudes')
        self.assertNotContains(r, "Atlético Tumbaco")
        self.abrir('gestionar_finanzas')
        self.client.post(reverse('incorporar_equipo_campeonato', args=[self.torneo.id]), {'equipo_id': tardio.id})
        tardio.refresh_from_db()
        self.assertEqual(tardio.estado_inscripcion, 'APROBADO')
