"""Vista pública del campeonato: fecha que se abre al entrar, ganadores y partido en juego."""
from django.contrib.auth.models import User
from django.test import TestCase
from django.urls import reverse

from .models import Categoria, ComplejoDeportivo, Equipo, Partido, Torneo
from .services import campeonato as motor


class CampeonatoVistaTest(TestCase):
    def setUp(self):
        u = User.objects.create_user('dueno_vh', password='x')
        c = ComplejoDeportivo.objects.create(nombre='Valle Hermoso', slug='valle-hermoso', organizador=u)
        self.t = Torneo.objects.create(complejo=c, nombre='Copa Valle', organizador=u,
                                       categoria=Categoria.objects.create(complejo=c, nombre='Señor'))
        for n in ("King del Valle", "Los Tigres", "Aslan FC", "PSV"):
            Equipo.objects.create(torneo=self.t, nombre=n, estado_inscripcion='APROBADO')
        motor.iniciar_campeonato(self.t, 'LIGA')
        self.url = reverse('ver_campeonato', args=[self.t.id])

    def test_abre_en_la_fecha_que_se_esta_jugando(self):
        f1 = Partido.objects.filter(torneo=self.t, numero_fecha=1)
        for p in f1:
            p.estado, p.goles_local, p.goles_visita = 'JUG', 3, 1
            p.save()
        vivo = Partido.objects.filter(torneo=self.t, numero_fecha=2).first()
        vivo.estado = 'VIVO'
        vivo.save()
        r = self.client.get(self.url)
        self.assertEqual(r.status_code, 200)
        self.assertEqual(r.context['fecha_actual'], 2)
        self.assertEqual([p.id for p in r.context['en_juego']], [vivo.id])
        fecha1 = r.context['jornadas'][0]
        self.assertEqual((fecha1['jugados'], fecha1['pct']), (2, 100))
        self.assertTrue(all(p.lado_ganador == 'L' for p in fecha1['partidos']))
        self.assertContains(r, 'En juego ahora')

    def test_sin_partidos_en_juego_abre_la_ultima_si_todo_termino(self):
        Partido.objects.filter(torneo=self.t).update(estado='JUG', goles_local=1, goles_visita=1)
        r = self.client.get(self.url)
        ultima = r.context['jornadas'][-1]['numero']
        self.assertEqual(r.context['fecha_actual'], ultima)
        self.assertIsNone(r.context['jornadas'][0]['partidos'][0].lado_ganador)
