"""Motor de eventos de la vocalía: reglas reales en el servidor y cero duplicados."""
import json
import uuid

from django.contrib.auth.models import User
from django.test import TestCase
from django.urls import reverse

from .models import (BitacoraPlanilla, Categoria, ComplejoDeportivo, DetallePartido, Equipo, Jugador, Partido,
                     PlanillaPartido, RolComplejo, Torneo)
from .services import campeonato as motor
from .services import planilla
from .services import vocalia

DISP = 'aaaaaaaa-0000-4000-8000-000000000001'
FIRMA = 'data:image/png;base64,iVBORw0KGgoAAAANSUhEUgAAAAEAAAABCAYAAAAfFcSJAAAADUlEQVR42mNk+M9QDwADhgGAWjR9awAAAABJRU5ErkJggg=='


def ev(clase, jugador=None, **datos):
    e = {'codigo': str(uuid.uuid4()), 'tipo': clase}
    if jugador is not None:
        e['jugador'] = jugador.id
    if datos:
        e['datos'] = datos
    return e


class VocaliaMotorTest(TestCase):
    def setUp(self):
        self.dueno = User.objects.create_user('dueno_vm', password='x')
        self.vocal = User.objects.create_user('vocal_vm', password='x')
        c = ComplejoDeportivo.objects.create(nombre='Conocoto', slug='conocoto', organizador=self.dueno)
        RolComplejo.objects.create(usuario=self.vocal, complejo=c, rol='VOC')
        t = Torneo.objects.create(complejo=c, nombre='Copa', organizador=self.dueno,
                                  categoria=Categoria.objects.create(complejo=c, nombre='Libre'))
        self.loc = Equipo.objects.create(torneo=t, nombre='Barrio Central', estado_inscripcion='APROBADO')
        self.vis = Equipo.objects.create(torneo=t, nombre='Juventud Norte', estado_inscripcion='APROBADO')
        motor.iniciar_campeonato(t, 'LIGA')
        self.p = Partido.objects.get(torneo=t)
        self.j = Jugador.objects.create(equipo=self.p.equipo_local, nombres='Carlos Andrade', dorsal=9, cedula='1712345678')
        self.k = Jugador.objects.create(equipo=self.p.equipo_visita, nombres='Luis Pazmiño', dorsal=7, cedula='1798765432')
        self.pl, _ = planilla.tomar(self.p, DISP, 'Celular', self.vocal)

    def aplicar(self, e):
        return vocalia.aplicar_evento(self.p, e, self.vocal)

    def test_evento_repetido_no_duplica(self):
        self.aplicar(ev('ASIS_ENTRA', self.j))
        gol = ev('GOL', self.j)
        self.assertEqual(self.aplicar(gol)['resultado'], 'aplicado')
        r = self.aplicar(gol)
        self.assertEqual(r['resultado'], 'ya_estaba')
        self.assertEqual(DetallePartido.objects.filter(partido=self.p, tipo='GOL').count(), 1)
        self.p.refresh_from_db()
        self.assertEqual((self.p.goles_local, self.p.estado), (1, 'VIVO'))

    def test_gol_sin_estar_en_cancha_se_rechaza(self):
        r = self.aplicar(ev('GOL', self.j))
        self.assertEqual(r['resultado'], 'rechazado')
        self.assertIn('no está en cancha', r['motivo'])

    def test_segunda_amarilla_es_roja_por_acumulacion_y_quitar_la_restaura(self):
        self.aplicar(ev('ASIS_ENTRA', self.j))
        self.aplicar(ev('TA', self.j))
        self.aplicar(ev('TA', self.j))
        tipos = list(DetallePartido.objects.filter(partido=self.p, jugador=self.j).values_list('tipo', flat=True))
        self.assertIn('DA', tipos)
        self.assertNotIn('TA', tipos)
        self.aplicar(ev('QUITAR', self.j, tipo='TA'))
        tipos = list(DetallePartido.objects.filter(partido=self.p, jugador=self.j).values_list('tipo', flat=True))
        self.assertIn('TA', tipos)
        self.assertNotIn('DA', tipos)

    def test_tercera_figura_se_rechaza(self):
        otro = Jugador.objects.create(equipo=self.p.equipo_local, nombres='Mario Tapia', dorsal=10, cedula='1711111111')
        for x in (self.j, self.k, otro):
            self.aplicar(ev('ASIS_ENTRA', x))
        self.aplicar(ev('STAR', self.j))
        self.aplicar(ev('STAR', self.k))
        r = self.aplicar(ev('STAR', otro))
        self.assertEqual(r['resultado'], 'rechazado')

    def test_sacar_de_cancha_descuenta_goles(self):
        self.aplicar(ev('ASIS_ENTRA', self.j))
        self.aplicar(ev('GOL', self.j))
        self.aplicar(ev('ASIS_SALE', self.j))
        self.p.refresh_from_db()
        self.assertEqual(self.p.goles_local, 0)
        self.assertFalse(DetallePartido.objects.filter(partido=self.p, jugador=self.j).exists())

    def test_acta_sin_firmas_queda_en_acta_y_con_firmas_finaliza(self):
        self.aplicar(ev('ASIS_ENTRA', self.j))
        self.aplicar(ev('GOL', self.j))
        self.aplicar(ev('ACTA', finalizar=True, informe_vocal='Sin novedad'))
        self.p.refresh_from_db()
        self.assertEqual(self.p.estado, 'ACTA')
        r = self.aplicar(ev('ACTA', finalizar=True, firma_local=FIRMA, firma_visita=FIRMA,
                            validado_local=True, validado_visita=True))
        self.assertEqual(r['resultado'], 'aplicado')
        self.p.refresh_from_db()
        self.assertEqual(self.p.estado, 'JUG')
        self.assertTrue(self.p.sanciones_aplicadas)
        self.assertFalse(PlanillaPartido.objects.filter(partido=self.p).exists())

    def test_partido_cerrado_rechaza_eventos(self):
        Partido.objects.filter(id=self.p.id).update(estado='JUG')
        self.p.refresh_from_db()
        r = self.aplicar(ev('ASIS_ENTRA', self.j))
        self.assertEqual(r['resultado'], 'rechazado')

    def test_estado_no_incluye_datos_sensibles(self):
        estado = vocalia.estado_partido(self.p)
        texto = json.dumps(estado)
        self.assertNotIn('1712345678', texto)
        self.assertEqual(estado['max_figuras'], 2)
        self.assertEqual({j['nombres'] for j in estado['jugadores']}, {'Carlos Andrade', 'Luis Pazmiño'})


class VocaliaApiTest(VocaliaMotorTest):
    def post(self, ruta, datos, usuario=None):
        self.client.force_login(usuario or self.vocal)
        return self.client.post(ruta, json.dumps(datos), content_type='application/json')

    def test_lote_repetido_por_api(self):
        url = reverse('api_vocalia_eventos', args=[self.p.id])
        lote = {'dispositivo': DISP, 'turno': str(self.pl.turno), 'eventos': [ev('ASIS_ENTRA', self.j), ev('GOL', self.j)]}
        r1 = self.post(url, lote).json()
        r2 = self.post(url, lote).json()
        self.assertEqual([x['resultado'] for x in r1['resultados']], ['aplicado', 'aplicado'])
        self.assertEqual([x['resultado'] for x in r2['resultados']], ['ya_estaba', 'ya_estaba'])
        self.assertEqual(r2['estado']['marcador'], [1, 0])

    def test_turno_viejo_va_a_revision(self):
        planilla.forzar(self.p, 'bbbbbbbb-0000-4000-8000-000000000002', 'PC', self.dueno, por=self.dueno)
        url = reverse('api_vocalia_eventos', args=[self.p.id])
        lote = {'dispositivo': DISP, 'turno': str(self.pl.turno), 'eventos': [ev('ASIS_ENTRA', self.j)]}
        r = self.post(url, lote).json()
        self.assertEqual(r['resultados'][0]['resultado'], 'en_revision')
        self.post(url, lote)   # reintento: no se duplica la revisión
        self.assertEqual(BitacoraPlanilla.objects.filter(partido=self.p, tipo='EN_REVISION', resuelto=False).count(), 1)
        self.assertFalse(DetallePartido.objects.filter(partido=self.p).exists())
        # Resuelta la revisión, un reintento tardío del mismo lote no la vuelve a abrir.
        BitacoraPlanilla.objects.filter(partido=self.p, tipo='EN_REVISION').update(resuelto=True)
        self.post(url, lote)
        self.assertFalse(BitacoraPlanilla.objects.filter(partido=self.p, tipo='EN_REVISION', resuelto=False).exists())

    def test_sin_rol_no_entra(self):
        extrano = User.objects.create_user('extrano', password='x')
        r = self.post(reverse('api_vocalia_eventos', args=[self.p.id]), {'eventos': []}, usuario=extrano)
        self.assertEqual(r.status_code, 403)

    def test_forzar_solo_dueno_o_staff(self):
        url = reverse('api_vocalia_planilla', args=[self.p.id])
        r = self.post(url, {'accion': 'forzar', 'dispositivo': 'cccccccc-0000-4000-8000-000000000003', 'etiqueta': 'Otro'})
        self.assertEqual(r.status_code, 403)
        r = self.post(url, {'accion': 'forzar', 'dispositivo': 'cccccccc-0000-4000-8000-000000000003', 'etiqueta': 'PC'}, usuario=self.dueno)
        self.assertEqual(r.status_code, 200)
        self.assertTrue(r.json()['planilla']['es_mia'])


class VocaliaPantallaTest(VocaliaMotorTest):
    """La pantalla nueva: el armazón para usar sin internet no lleva datos ni dinero."""

    def test_armazon_sin_datos_ni_dinero(self):
        self.client.force_login(self.vocal)
        r = self.client.get(reverse('vocalia_app'))
        self.assertEqual(r.status_code, 200)
        html = r.content.decode()
        self.assertIn('id="vocalia"', html)
        self.assertNotIn('Carlos Andrade', html)
        self.assertNotIn('Barrio Central', html)
        self.assertNotIn('cobrar_deuda', html)
        self.assertNotIn('nueva_multa', html)

    def test_partido_abierto_usa_pantalla_nueva_y_cerrado_la_de_siempre(self):
        self.client.force_login(self.vocal)
        r = self.client.get(reverse('gestionar_vocalia', args=[self.p.id]))
        self.assertTemplateUsed(r, 'core/vocalia_app.html')
        self.assertContains(r, 'nueva_multa')
        Partido.objects.filter(id=self.p.id).update(estado='JUG')
        r = self.client.get(reverse('gestionar_vocalia', args=[self.p.id]))
        self.assertTemplateUsed(r, 'core/gestionar_vocalia.html')

    def test_armazon_requiere_vocal(self):
        extrano = User.objects.create_user('extrano_vm', password='x')
        self.client.force_login(extrano)
        r = self.client.get(reverse('vocalia_app'))
        self.assertNotEqual(r.status_code, 200)
