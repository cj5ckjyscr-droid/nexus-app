"""Planilla de canchas del inicio público."""
from datetime import date, timedelta

from django.contrib.auth.models import User
from django.test import TestCase
from django.urls import reverse
from django.utils import timezone

from .models import Categoria, ComplejoDeportivo, Equipo, Partido, Torneo
from .services import campeonato as motor
from .templatetags.nexus_extras import iniciales_cancha
from .views import canchas_para_vitrina


class VitrinaCanchasTest(TestCase):
    def cancha(self, nombre, **extra):
        u = User.objects.create_user(nombre.lower().replace(' ', '_')[:30], password='x')
        return ComplejoDeportivo.objects.create(nombre=nombre, slug=nombre.lower().replace(' ', '-'), organizador=u, **extra)

    def con_liga(self, c):
        t = Torneo.objects.create(complejo=c, nombre=f"Liga {c.nombre}", organizador=c.organizador,
                                  categoria=Categoria.objects.create(complejo=c, nombre='Libre'))
        for n in ("Barrio Central", "Juventud Norte", "Atlético Sur", "Los Halcones"):
            Equipo.objects.create(torneo=t, nombre=n, estado_inscripcion='APROBADO')
        motor.iniciar_campeonato(t, 'LIGA')
        return Partido.objects.filter(torneo=t).first()

    def test_orden_y_datos(self):
        self.cancha("Alborada")                                    # sin torneos
        p = self.con_liga(self.cancha("La Venecia"))
        p.fecha_hora = timezone.now() + timedelta(days=2); p.save()
        p = self.con_liga(self.cancha("Valle Hermoso"))
        p.estado = 'VIVO'; p.save()
        self.cancha("Vencida", fecha_vencimiento=date.today() - timedelta(days=1))
        self.cancha("Suspendida", activo=False)
        canchas = canchas_para_vitrina()
        self.assertEqual([c.nombre for c in canchas], ["Valle Hermoso", "La Venecia", "Alborada"])
        self.assertTrue(canchas[0].en_juego)
        self.assertEqual((canchas[1].n_torneos, canchas[1].n_equipos), (1, 4))
        self.assertIsNotNone(canchas[1].proximo)
        r = self.client.get(reverse('landing_principal'))
        self.assertContains(r, "Partido en juego ahora")
        self.assertNotContains(r, "Vencida")

    def test_iniciales(self):
        self.assertEqual(iniciales_cancha('Cancha "El Chulo"'), "EC")
        self.assertEqual(iniciales_cancha("Cancha Valle Hermoso 2"), "VH")
        self.assertEqual(iniciales_cancha("Cancha 5"), "C5")
