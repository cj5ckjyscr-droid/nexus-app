"""Pantalla de soporte de planillas: el dueño, el staff o soporte ven los
problemas de su cancha y resuelven lo que quedó en revisión."""
import uuid
from datetime import timedelta

from django.contrib.auth.models import User
from django.test import TestCase
from django.urls import reverse
from django.utils import timezone

from .models import (BitacoraPlanilla, Categoria, ComplejoDeportivo, DetallePartido, Equipo, Jugador, Partido,
                     PlanillaPartido, RolComplejo, Torneo, limpiar_trazabilidad_vieja)
from .services import campeonato as motor
from .services import planilla


def _cancha(nombre, slug, dueno):
    c = ComplejoDeportivo.objects.create(nombre=nombre, slug=slug, organizador=dueno)
    t = Torneo.objects.create(complejo=c, nombre='Copa ' + nombre, organizador=dueno,
                              categoria=Categoria.objects.create(complejo=c, nombre='Libre'))
    Equipo.objects.create(torneo=t, nombre='Barrio Central ' + slug, estado_inscripcion='APROBADO')
    Equipo.objects.create(torneo=t, nombre='Juventud Norte ' + slug, estado_inscripcion='APROBADO')
    motor.iniciar_campeonato(t, 'LIGA')
    return c, Partido.objects.get(torneo=t)


class PlanillasSoporteTest(TestCase):
    def setUp(self):
        self.dueno = User.objects.create_user('dueno_ps', password='x')
        self.otro = User.objects.create_user('otro_ps', password='x')
        self.vocal = User.objects.create_user('vocal_ps', password='x')
        self.admin = User.objects.create_superuser('admin_ps', password='x')
        self.c, self.p = _cancha('Conocoto', 'conocoto', self.dueno)
        self.c2, self.p2 = _cancha('Sangolquí', 'sangolqui', self.otro)
        RolComplejo.objects.create(usuario=self.vocal, complejo=self.c, rol='VOC')
        self.j = Jugador.objects.create(equipo=self.p.equipo_local, nombres='Carlos Andrade', dorsal=9, cedula='1712345678')
        DetallePartido.objects.create(partido=self.p, jugador=self.j, tipo='ASIS', equipo_incidencia=self.j.equipo)
        self.codigo = str(uuid.uuid4())
        self.rev = BitacoraPlanilla.objects.create(
            partido=self.p, tipo='EN_REVISION', usuario=self.vocal, dispositivo='Celular Android (Chrome)', resuelto=False,
            detalle={'eventos': [{'codigo': self.codigo, 'tipo': 'GOL', 'jugador': self.j.id, 'datos': {}}]})
        BitacoraPlanilla.objects.create(partido=self.p2, tipo='EN_REVISION', resuelto=False,
                                        detalle={'eventos': []}, dispositivo='iPhone (Safari)')

    def test_dueno_ve_solo_su_cancha(self):
        self.client.force_login(self.dueno)
        r = self.client.get(reverse('planillas_cancha'))
        self.assertEqual(r.status_code, 200)
        self.assertContains(r, 'Celular Android (Chrome)')
        self.assertNotContains(r, 'iPhone (Safari)')

    def test_vocal_no_entra(self):
        self.client.force_login(self.vocal)
        r = self.client.get(reverse('planillas_cancha'))
        self.assertEqual(r.status_code, 302)

    def test_superusuario_sin_soporte_va_al_panel_saas(self):
        self.client.force_login(self.admin)
        r = self.client.get(reverse('planillas_cancha'))
        self.assertRedirects(r, reverse('gestionar_canchas_saas'), fetch_redirect_response=False)

    def test_superusuario_en_soporte_ve_esa_cancha(self):
        self.client.force_login(self.admin)
        s = self.client.session
        s['complejo_soporte_id'] = self.c2.id
        s.save()
        r = self.client.get(reverse('planillas_cancha'))
        self.assertContains(r, 'iPhone (Safari)')
        self.assertNotContains(r, 'Celular Android (Chrome)')

    def test_aplicar_revision_una_sola_vez(self):
        self.client.force_login(self.dueno)
        url = reverse('resolver_revision', args=[self.rev.id])
        self.client.post(url, {'accion': 'aplicar', 'codigos': [self.codigo]})
        self.client.post(url, {'accion': 'aplicar', 'codigos': [self.codigo]})
        self.p.refresh_from_db()
        self.assertEqual(self.p.goles_local, 1)
        self.assertEqual(DetallePartido.objects.filter(partido=self.p, tipo='GOL').count(), 1)
        self.rev.refresh_from_db()
        self.assertTrue(self.rev.resuelto)
        self.assertEqual(BitacoraPlanilla.objects.filter(partido=self.p, tipo='RESUELTO').count(), 1)

    def test_descartar_no_aplica(self):
        self.client.force_login(self.dueno)
        self.client.post(reverse('resolver_revision', args=[self.rev.id]), {'accion': 'descartar'})
        self.p.refresh_from_db()
        self.assertEqual(self.p.goles_local, 0)
        self.rev.refresh_from_db()
        self.assertTrue(self.rev.resuelto)

    def test_no_resuelve_revision_de_otra_cancha(self):
        self.client.force_login(self.otro)
        r = self.client.post(reverse('resolver_revision', args=[self.rev.id]), {'accion': 'descartar'})
        self.assertEqual(r.status_code, 404)
        self.rev.refresh_from_db()
        self.assertFalse(self.rev.resuelto)

    def test_liberar_planilla(self):
        planilla.tomar(self.p, 'disp-1', 'Celular Android (Chrome)', self.vocal)
        self.client.force_login(self.dueno)
        self.client.post(reverse('liberar_planilla', args=[self.p.id]))
        self.assertFalse(PlanillaPartido.objects.filter(partido=self.p).exists())
        self.assertTrue(BitacoraPlanilla.objects.filter(partido=self.p, tipo='SOLTADA').exists())

    def test_retencion_conserva_revision_pendiente(self):
        viejo = timezone.now() - timedelta(days=40)
        BitacoraPlanilla.objects.create(partido=self.p, tipo='TOMADA')
        BitacoraPlanilla.objects.all().update(fecha=viejo)
        limpiar_trazabilidad_vieja(forzar=True)
        self.assertTrue(BitacoraPlanilla.objects.filter(id=self.rev.id).exists())
        self.assertFalse(BitacoraPlanilla.objects.filter(tipo='TOMADA').exists())
