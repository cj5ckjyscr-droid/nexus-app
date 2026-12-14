"""Páginas públicas de marca: inicio, guía para instalar y página del desarrollador."""
from django.test import TestCase
from django.urls import reverse


class PaginasDeMarcaTest(TestCase):
    def test_inicio_lleva_a_instalar_y_al_desarrollador(self):
        r = self.client.get(reverse('landing_principal'))
        self.assertEqual(r.status_code, 200)
        self.assertContains(r, reverse('instalar_app'))
        self.assertContains(r, reverse('desarrollador'))
        self.assertContains(r, 'core/marca/emblema.webp')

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


class BoletoDePreciosTest(TestCase):
    """El boleto del inicio muestra el plan público más barato, nunca uno oculto."""

    def test_muestra_el_plan_publico_mas_barato(self):
        from .models import PlanSuscripcion
        PlanSuscripcion.objects.create(nombre='Plan Barrio', precio_mensual=15, visible_publico=True)
        PlanSuscripcion.objects.create(nombre='Plan Parroquia', precio_mensual=30, visible_publico=True)
        PlanSuscripcion.objects.create(nombre='Plan Interno', precio_mensual=5, visible_publico=False)
        r = self.client.get(reverse('landing_principal'))
        self.assertEqual(r.context['precio_desde'], 15)
        self.assertContains(r, '<p class="b-precio">$15</p>', html=False)

    def test_sin_planes_pide_el_precio_por_whatsapp(self):
        r = self.client.get(reverse('landing_principal'))
        self.assertIsNone(r.context['precio_desde'])
        self.assertContains(r, 'Pedir precio')

    def test_el_formulario_de_cierre_va_a_whatsapp(self):
        r = self.client.get(reverse('landing_principal'))
        self.assertContains(r, 'action="https://wa.me/593987408528"')
        self.assertContains(r, 'id="tablaVivo"')
