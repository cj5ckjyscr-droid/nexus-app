from decimal import Decimal

from django.contrib.auth.models import User
from django.test import TestCase
from django.urls import reverse

from .models import Categoria, ComplejoDeportivo, Equipo, Partido, PlanSuscripcion, RolComplejo, Sancion, Torneo
from .services import campeonato as motor


class RelampagoBase(TestCase):
    def setUp(self):
        self.plan = PlanSuscripcion.objects.create(nombre="Básico", precio_mensual=Decimal("10"), max_torneos=1,
                                                   max_categorias_por_torneo=1)
        self.org = User.objects.create_user("org_rl", password="pass12345")
        self.complejo = ComplejoDeportivo.objects.create(
            nombre="Cancha La Floresta", slug="la-floresta", organizador=self.org, plan=self.plan,
            relampago_habilitado=True, max_relampagos=2)
        RolComplejo.objects.create(usuario=self.org, complejo=self.complejo, rol="ORG")
        self.cat = Categoria.objects.create(complejo=self.complejo, nombre="Libre")
        self.client.login(username="org_rl", password="pass12345")

    def crear_relampago(self, nombre="Relámpago de Fiestas", costo="0"):
        return self.client.post(reverse('gestionar_torneos'), {
            'tipo': 'relampago', 'nombre': nombre, 'categoria': self.cat.id,
            'fecha_inicio': '2026-12-12', 'activo': 'on', 'costo_inscripcion': costo,
        })


class CreacionYCupoTest(RelampagoBase):
    def test_crea_relampago_sin_campos_de_jugadores(self):
        r = self.crear_relampago()
        t = Torneo.objects.get(nombre="Relámpago de Fiestas")
        self.assertTrue(t.es_relampago)
        self.assertFalse(t.inscripcion_abierta)
        self.assertRedirects(r, reverse('equipos_relampago', args=[t.id]))

    def test_cupo_de_relampagos_es_aparte_del_plan(self):
        # El plan permite 1 torneo: lo llenamos con un torneo normal.
        Torneo.objects.create(complejo=self.complejo, nombre="Liga Barrial", organizador=self.org, categoria=self.cat)
        self.crear_relampago("R1")
        self.crear_relampago("R2")
        self.crear_relampago("R3")  # pasa el cupo de 2
        self.assertEqual(Torneo.objects.filter(es_relampago=True).count(), 2)

    def test_finalizar_libera_el_cupo(self):
        self.crear_relampago("R1")
        self.crear_relampago("R2")
        r1 = Torneo.objects.get(nombre="R1")
        self.client.post(reverse('cambiar_estado_torneo', args=[r1.id]))
        self.crear_relampago("R3")
        self.assertTrue(Torneo.objects.filter(nombre="R3").exists())

    def test_cancha_sin_modalidad_no_puede_crear(self):
        self.complejo.relampago_habilitado = False
        self.complejo.save()
        self.crear_relampago()
        self.assertFalse(Torneo.objects.filter(es_relampago=True).exists())

    def test_relampago_no_cuenta_en_el_cupo_del_plan(self):
        self.crear_relampago()
        self.client.post(reverse('gestionar_torneos'), {
            'nombre': 'Liga Máster', 'categoria': self.cat.id, 'fecha_inicio': '2026-12-12', 'activo': 'on',
            'costo_inscripcion': '0', 'costo_inscripcion_jugador': '0', 'costo_amarilla': '0.5', 'costo_roja': '5'})
        self.assertTrue(Torneo.objects.filter(nombre='Liga Máster', es_relampago=False).exists())


class EquiposTest(RelampagoBase):
    def setUp(self):
        super().setUp()
        self.crear_relampago(costo="15")
        self.torneo = Torneo.objects.get(es_relampago=True)

    def test_inscribir_lote_sin_dirigente_y_sin_repetidos(self):
        url = reverse('equipos_relampago', args=[self.torneo.id])
        self.client.post(url, {'accion': 'lote', 'nombres': "Barrio La Floresta\nLos Pinos\n  los pinos \n\nSan Roque"})
        equipos = Equipo.objects.filter(torneo=self.torneo)
        self.assertEqual(sorted(e.nombre for e in equipos), ["Barrio La Floresta", "Los Pinos", "San Roque"])
        self.assertTrue(all(e.dirigente is None and e.estado_inscripcion == 'APROBADO' for e in equipos))
        # Cobro de inscripción por equipo
        self.assertEqual(Sancion.objects.filter(torneo=self.torneo, tipo='ADMIN', monto=Decimal('15')).count(), 3)

    def test_no_se_borra_equipo_con_fixture(self):
        url = reverse('equipos_relampago', args=[self.torneo.id])
        self.client.post(url, {'accion': 'lote', 'nombres': "A\nB\nC\nD"})
        motor.iniciar_campeonato(self.torneo, 'LIGA', semilla=1)
        eq = Equipo.objects.filter(torneo=self.torneo).first()
        self.client.post(reverse('eliminar_equipo_relampago', args=[eq.id]))
        self.assertTrue(Equipo.objects.filter(id=eq.id).exists())

    def test_vocalia_normal_redirige_a_la_de_marcador(self):
        self.client.post(reverse('equipos_relampago', args=[self.torneo.id]), {'accion': 'lote', 'nombres': "A\nB"})
        motor.iniciar_campeonato(self.torneo, 'LIGA', semilla=1)
        p = Partido.objects.filter(torneo=self.torneo).first()
        r = self.client.get(reverse('gestionar_vocalia', args=[p.id]))
        self.assertRedirects(r, reverse('vocalia_relampago', args=[p.id]))


class MarcadorTest(RelampagoBase):
    def setUp(self):
        super().setUp()
        self.crear_relampago()
        self.torneo = Torneo.objects.get(es_relampago=True)
        self.client.post(reverse('equipos_relampago', args=[self.torneo.id]),
                         {'accion': 'lote', 'nombres': "Atlético Sur\nReal Carcelén\nUnión Comité\nLos Halcones"})

    def test_liga_marcador_y_tabla(self):
        motor.iniciar_campeonato(self.torneo, 'LIGA', semilla=5)
        p = Partido.objects.filter(torneo=self.torneo).first()
        url = reverse('vocalia_relampago', args=[p.id])
        self.client.post(url, {'accion': 'guardar', 'goles_local': '1', 'goles_visita': '0'})
        p.refresh_from_db()
        self.assertEqual((p.estado, p.goles_local), ('VIVO', 1))
        self.client.post(url, {'accion': 'finalizar', 'goles_local': '2', 'goles_visita': '2'})
        p.refresh_from_db()
        self.assertEqual((p.estado, p.goles_local, p.goles_visita), ('JUG', 2, 2))
        r = self.client.get(reverse('ver_campeonato', args=[self.torneo.id]))
        self.assertEqual(r.status_code, 200)
        self.assertContains(r, p.equipo_local.nombre)
        fila = next(f for f in motor.tabla_liga(self.torneo, p.etapa) if f['equipo'].id == p.equipo_local_id)
        self.assertEqual(fila['pts'], 1)

    def test_eliminacion_exige_penales_si_empatan(self):
        motor.iniciar_campeonato(self.torneo, 'ELIMINACION', semilla=5, tercer_lugar=False)
        p = Partido.objects.filter(torneo=self.torneo, llave__isnull=False).exclude(equipo_local=None).first()
        url = reverse('vocalia_relampago', args=[p.id])
        self.client.post(url, {'accion': 'finalizar', 'goles_local': '1', 'goles_visita': '1'})
        p.refresh_from_db()
        self.assertNotEqual(p.estado, 'JUG')
        self.client.post(url, {'accion': 'finalizar', 'goles_local': '1', 'goles_visita': '1',
                               'penales_local': '4', 'penales_visita': '3'})
        p.refresh_from_db()
        self.assertEqual(p.estado, 'JUG')
        self.assertEqual(p.llave.ganador_id, p.equipo_local_id)

    def test_wo(self):
        motor.iniciar_campeonato(self.torneo, 'LIGA', semilla=5)
        p = Partido.objects.filter(torneo=self.torneo).first()
        self.client.post(reverse('vocalia_relampago', args=[p.id]), {'accion': 'wo', 'tipo_wo': 'VISITA'})
        p.refresh_from_db()
        self.assertEqual((p.estado, p.goles_local, p.goles_visita, p.ganador_wo_id), ('WO', 0, 3, p.equipo_visita_id))

    def test_admin_corrige_partido_cerrado(self):
        motor.iniciar_campeonato(self.torneo, 'LIGA', semilla=5)
        p = Partido.objects.filter(torneo=self.torneo).first()
        url = reverse('vocalia_relampago', args=[p.id])
        self.client.post(url, {'accion': 'finalizar', 'goles_local': '0', 'goles_visita': '1'})
        self.client.post(url, {'accion': 'corregir', 'goles_local': '2', 'goles_visita': '1'})
        p.refresh_from_db()
        self.assertEqual((p.goles_local, p.goles_visita), (2, 1))
        self.assertEqual(p.ediciones.count(), 1)


class SuperAdminTest(TestCase):
    def test_superadmin_habilita_relampago_en_la_cancha(self):
        su = User.objects.create_superuser("soporte", password="pass12345")
        org = User.objects.create_user("dueno", password="pass12345")
        cancha = ComplejoDeportivo.objects.create(nombre="Cancha Sur", slug="cancha-sur", organizador=org)
        self.client.login(username="soporte", password="pass12345")
        r = self.client.post(reverse('editar_cancha_saas', args=[cancha.id]), {
            'nombre': cancha.nombre, 'slug': cancha.slug, 'organizador': org.id, 'activo': 'on',
            'relampago_habilitado': 'on', 'max_relampagos': '3'})
        self.assertEqual(r.status_code, 302, getattr(r, 'context', None) and r.context['form'].errors)
        cancha.refresh_from_db()
        self.assertTrue(cancha.relampago_habilitado)
        self.assertEqual(cancha.max_relampagos, 3)
