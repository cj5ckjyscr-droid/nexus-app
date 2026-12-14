"""Páginas públicas de marca: inicio, guía para instalar y página del desarrollador."""
from django.test import TestCase
from django.urls import reverse


class PaginasDeMarcaTest(TestCase):
    def test_inicio_lleva_a_instalar_y_al_desarrollador(self):
        r = self.client.get(reverse('landing_principal'))
        self.assertEqual(r.status_code, 200)
        self.assertContains(r, reverse('instalar_app'))
        self.assertContains(r, reverse('desarrollador'))
        self.assertContains(r, 'core/marca/escudo-chico.webp')

    def test_instalar_sin_sesion(self):
        r = self.client.get(reverse('instalar_app'))
        self.assertEqual(r.status_code, 200)
        for texto in ('Android', 'iPhone', 'Computadora', 'Agregar a inicio', 'Instalar aplicación'):
            self.assertContains(r, texto)

    def test_desarrollador_sin_sesion(self):
        r = self.client.get(reverse('desarrollador'))
        self.assertEqual(r.status_code, 200)
        self.assertContains(r, 'Deyvi Rivera')
        self.assertContains(r, 'wa.me/593987408528')
        for servicio in ('Sistemas a medida', 'Páginas web', 'Apps instalables', 'Sistemas deportivos'):
            self.assertContains(r, servicio)
