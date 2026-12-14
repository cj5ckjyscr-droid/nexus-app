"""La ayuda muestra a cada rol solo lo suyo: un dirigente no ve guías del
organizador y el público no ve nada de dirigentes ni organizadores."""
from django.contrib.auth.models import User
from django.test import TestCase
from django.urls import reverse

from . import ayuda
from .models import ComplejoDeportivo, RolComplejo


def _slugs_solo(rol_excluido_de, rol):
    """Guías que NO son del rol dado."""
    return [g['slug'] for g in ayuda.GUIAS if rol not in g['roles']]


class AyudaPorRolTest(TestCase):
    def setUp(self):
        self.dueno = User.objects.create_user('dueno_ay', password='x')
        self.cancha = ComplejoDeportivo.objects.create(nombre='Liga Conocoto', slug='conocoto-ay', organizador=self.dueno)
        self.dirigente = User.objects.create_user('dirigente_ay', password='x')
        RolComplejo.objects.create(usuario=self.dirigente, complejo=self.cancha, rol='DIR')
        self.admin = User.objects.create_superuser('admin_ay', password='x')

    def _guias_en_pagina(self, resp):
        return {g['slug'] for g in resp.context['todas_las_guias']}

    def test_dirigente_no_puede_ver_guias_del_organizador_con_rol_en_la_url(self):
        self.client.force_login(self.dirigente)
        resp = self.client.get(reverse('centro_ayuda') + '?rol=ORG')
        self.assertEqual(resp.context['rol_vista'], 'DIR')
        ajenas = set(_slugs_solo(None, 'DIR'))
        self.assertFalse(self._guias_en_pagina(resp) & ajenas)
        self.assertNotContains(resp, '/ayuda/crear-torneo/')

    def test_publico_solo_ve_preguntas_del_publico(self):
        resp = self.client.get(reverse('centro_ayuda'))
        self.assertEqual(resp.context['rol_vista'], 'FAN')
        for q in resp.context['preguntas']:
            self.assertIn('FAN', q['roles'])
        self.assertNotContains(resp, 'Mi vocal olvidó su contraseña')
        self.assertFalse(self._guias_en_pagina(resp) & set(_slugs_solo(None, 'FAN')))

    def test_guia_de_otro_rol_redirige_a_la_ayuda_propia(self):
        self.client.force_login(self.dirigente)
        resp = self.client.get(reverse('guia_ayuda', args=['crear-torneo']))
        self.assertRedirects(resp, reverse('centro_ayuda'), fetch_redirect_response=False)

    def test_publico_no_abre_guia_de_organizador(self):
        resp = self.client.get(reverse('guia_ayuda', args=['cobros-y-finanzas']))
        self.assertRedirects(resp, reverse('centro_ayuda'), fetch_redirect_response=False)

    def test_superusuario_puede_ver_la_ayuda_de_cualquier_rol(self):
        self.client.force_login(self.admin)
        resp = self.client.get(reverse('centro_ayuda') + '?rol=DIR')
        self.assertEqual(resp.context['rol_vista'], 'DIR')
        resp = self.client.get(reverse('guia_ayuda', args=['mis-pagos']))
        self.assertEqual(resp.status_code, 200)

    def test_guia_de_instalar_la_app_es_para_todos(self):
        guia = ayuda.GUIAS_POR_SLUG['instalar-app']
        self.assertEqual(set(guia['roles']), {'ORG', 'DIR', 'VOC', 'FAN'})
        resp = self.client.get(reverse('guia_ayuda', args=['instalar-app']))
        self.assertEqual(resp.status_code, 200)

    def test_selector_de_roles_solo_para_superusuario(self):
        self.client.force_login(self.dirigente)
        self.assertNotContains(self.client.get(reverse('centro_ayuda')), '?rol=ORG')
        self.client.force_login(self.admin)
        self.assertContains(self.client.get(reverse('centro_ayuda')), '?rol=ORG')


class AyudaEnElInicioTest(TestCase):
    def setUp(self):
        self.dueno = User.objects.create_user('dueno_ini', password='x')
        self.cancha = ComplejoDeportivo.objects.create(nombre='Liga Amaguaña', slug='amaguana-ini', organizador=self.dueno)
        self.dirigente = User.objects.create_user('dirigente_ini', password='x')
        RolComplejo.objects.create(usuario=self.dirigente, complejo=self.cancha, rol='DIR')

    def test_inicio_del_dirigente_muestra_solo_ayuda_de_dirigente(self):
        self.client.force_login(self.dirigente)
        resp = self.client.get(reverse('dashboard'))
        self.assertEqual(resp.status_code, 200)
        guias = resp.context['guias_ayuda']
        self.assertEqual(len(guias), 3)
        for g in guias:
            self.assertIn('DIR', g['roles'])
        self.assertContains(resp, reverse('guia_ayuda', args=[guias[0]['slug']]))
        self.assertNotContains(resp, reverse('guia_ayuda', args=['crear-torneo']))

    def test_cada_rol_tiene_tres_guias_destacadas_propias(self):
        for rol, slugs in ayuda.DESTACADAS.items():
            self.assertEqual(len(slugs), 3)
            for slug in slugs:
                self.assertIn(rol, ayuda.GUIAS_POR_SLUG[slug]['roles'], slug)


class BotonFlotanteDeAyudaTest(TestCase):
    def test_no_ofrece_guias_de_otro_rol(self):
        from django.test import RequestFactory
        from django.urls import resolve
        from .context_processors import configuracion_global as datos_globales
        dueno = User.objects.create_user('dueno_flot', password='x')
        cancha = ComplejoDeportivo.objects.create(nombre='Liga Sangolquí', slug='sangolqui-flot', organizador=dueno)
        dirigente = User.objects.create_user('dirigente_flot', password='x')
        RolComplejo.objects.create(usuario=dirigente, complejo=cancha, rol='DIR')
        req = RequestFactory().get('/torneos/')
        req.user = dirigente
        req.session = {}
        req.resolver_match = resolve(reverse('gestionar_torneos'))
        self.assertIsNone(datos_globales(req)['guia_pantalla'])
        req.user = dueno
        self.assertEqual(datos_globales(req)['guia_pantalla']['slug'], 'crear-torneo')
