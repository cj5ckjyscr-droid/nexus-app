"""Planilla por dispositivo: un partido se lleva desde un solo dispositivo."""
from datetime import timedelta

from django.contrib.auth.models import User
from django.test import TestCase
from django.utils import timezone

from .models import BitacoraPlanilla, Categoria, ComplejoDeportivo, Equipo, Partido, PlanillaPartido, Torneo
from .services import campeonato as motor
from .services import planilla

A, B = 'aaaaaaaa-0000-4000-8000-000000000001', 'bbbbbbbb-0000-4000-8000-000000000002'


class PlanillaTest(TestCase):
    def setUp(self):
        self.dueno = User.objects.create_user('dueno_pl', password='x')
        self.vocal = User.objects.create_user('vocal_pl', password='x')
        c = ComplejoDeportivo.objects.create(nombre='San Roque', slug='san-roque', organizador=self.dueno)
        t = Torneo.objects.create(complejo=c, nombre='Copa', organizador=self.dueno,
                                  categoria=Categoria.objects.create(complejo=c, nombre='Libre'))
        for n in ('Barrio Central', 'Juventud Norte'):
            Equipo.objects.create(torneo=t, nombre=n, estado_inscripcion='APROBADO')
        motor.iniciar_campeonato(t, 'LIGA')
        self.p = Partido.objects.filter(torneo=t).first()

    def test_tomar_libre_y_ocupada(self):
        pl, propia = planilla.tomar(self.p, A, 'Celular de María', self.vocal)
        self.assertTrue(propia)
        pl2, propia2 = planilla.tomar(self.p, B, 'PC', self.dueno)
        self.assertFalse(propia2)
        self.assertEqual(pl2.dispositivo_id, A)
        self.assertTrue(BitacoraPlanilla.objects.filter(partido=self.p, tipo='TOMADA').exists())

    def test_traer_solo_si_el_otro_esta_al_dia_y_reciente(self):
        pl, _ = planilla.tomar(self.p, A, 'Celular', self.vocal)
        planilla.latido(self.p, A, pl.turno, pendientes=2)
        self.assertFalse(planilla.traer(self.p, B, 'PC', self.vocal))
        planilla.latido(self.p, A, pl.turno, pendientes=0)
        PlanillaPartido.objects.filter(partido=self.p).update(ultimo_latido=timezone.now() - timedelta(seconds=90))
        self.assertFalse(planilla.traer(self.p, B, 'PC', self.vocal))
        PlanillaPartido.objects.filter(partido=self.p).update(ultimo_latido=timezone.now() - timedelta(seconds=30))
        self.assertTrue(planilla.traer(self.p, B, 'PC', self.vocal))
        nueva = PlanillaPartido.objects.get(partido=self.p)
        self.assertEqual(nueva.dispositivo_id, B)
        self.assertNotEqual(nueva.turno, pl.turno)

    def test_soltar_con_pendientes_falla(self):
        planilla.tomar(self.p, A, 'Celular', self.vocal)
        self.assertFalse(planilla.soltar(self.p, A, pendientes=3))
        self.assertTrue(planilla.soltar(self.p, A, pendientes=0))
        self.assertFalse(PlanillaPartido.objects.filter(partido=self.p).exists())

    def test_forzar_sube_version_y_el_viejo_deja_de_ser_vigente(self):
        vieja, _ = planilla.tomar(self.p, A, 'Celular', self.vocal)
        self.assertTrue(planilla.es_vigente(self.p, A, vieja.turno))
        pl = planilla.forzar(self.p, B, 'PC del dueño', self.dueno, por=self.dueno)
        self.assertNotEqual(pl.turno, vieja.turno)
        self.assertFalse(planilla.es_vigente(self.p, A, vieja.turno))
        self.assertTrue(planilla.es_vigente(self.p, B, pl.turno))
        self.assertTrue(BitacoraPlanilla.objects.filter(partido=self.p, tipo='FORZADA').exists())

    def test_no_vence_por_tiempo(self):
        vieja, _ = planilla.tomar(self.p, A, 'Celular', self.vocal)
        PlanillaPartido.objects.filter(partido=self.p).update(ultimo_latido=timezone.now() - timedelta(days=3))
        pl, propia = planilla.tomar(self.p, B, 'PC', self.dueno)
        self.assertFalse(propia)
        self.assertTrue(planilla.es_vigente(self.p, A, vieja.turno))

    def test_el_mismo_dispositivo_retoma_su_planilla(self):
        primera, _ = planilla.tomar(self.p, A, 'Celular', self.vocal)
        pl, propia = planilla.tomar(self.p, A, 'Celular', self.vocal)
        self.assertTrue(propia)
        self.assertEqual(pl.turno, primera.turno)

    def test_liberar(self):
        planilla.tomar(self.p, A, 'Celular', self.vocal)
        planilla.liberar(self.p)
        self.assertFalse(PlanillaPartido.objects.filter(partido=self.p).exists())
