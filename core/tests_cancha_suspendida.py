"""Una cancha que no pagó: el público ve un aviso, nunca un error 500."""
from datetime import date, timedelta
from decimal import Decimal

from django.contrib.auth.models import User
from django.test import TestCase
from django.urls import reverse

from .models import Categoria, ComplejoDeportivo, Equipo, PlanSuscripcion, Torneo
from .services import campeonato as motor


class CanchaSuspendidaTest(TestCase):
    def setUp(self):
        plan = PlanSuscripcion.objects.create(nombre="Básico", precio_mensual=Decimal("10"), max_torneos=3,
                                              max_categorias_por_torneo=1)
        self.org = User.objects.create_user("org_pinos", password="pass12345", first_name="Marco")
        self.complejo = ComplejoDeportivo.objects.create(
            nombre="Complejo Los Pinos", slug="los-pinos", organizador=self.org, plan=plan,
            fecha_vencimiento=date.today() + timedelta(days=10))
        cat = Categoria.objects.create(complejo=self.complejo, nombre="Libre")
        self.torneo = Torneo.objects.create(complejo=self.complejo, nombre="Liga Barrial de Conocoto",
                                            organizador=self.org, categoria=cat)
        for n in ("San Roque", "La Floresta", "Chillogallo", "Tumbaco"):
            Equipo.objects.create(torneo=self.torneo, nombre=n, estado_inscripcion='APROBADO')
        motor.iniciar_campeonato(self.torneo, 'LIGA')

    def paginas(self):
        t = self.torneo.id
        return [reverse('portal_complejo', args=['los-pinos']), reverse('ver_campeonato', args=[t]),
                reverse('tabla_posiciones', args=[t]), reverse('tabla_posiciones_f2', args=[t]),
                reverse('tabla_goleadores', args=[t]), reverse('proxima_jornada', args=[t]),
                reverse('llaves_eliminatorias', args=[t]), reverse('fixture_pdf_campeonato', args=[t])]

    def revisar(self):
        vistas = {}
        for url in self.paginas():
            try:
                r = self.client.get(url)
            except Exception as e:  # noqa: BLE001
                self.fail(f"{url}: {type(e).__name__}: {e}")
            self.assertLess(r.status_code, 500, url)
            vistas[url] = r
        return vistas

    def test_al_dia_se_ve_normal(self):
        r = self.revisar()[reverse('portal_complejo', args=['los-pinos'])]
        self.assertContains(r, "Liga Barrial de Conocoto")

    def test_suspendida_muestra_aviso_al_espectador(self):
        self.complejo.activo = False
        self.complejo.save()
        for url, r in self.revisar().items():
            if r.status_code == 200 and 'pdf' not in r.get('Content-Type', ''):
                self.assertContains(r, "Portal en pausa", msg_prefix=url)
                self.assertNotContains(r, "San Roque", msg_prefix=url)

    def test_vencida_muestra_aviso_al_espectador(self):
        self.complejo.fecha_vencimiento = date.today() - timedelta(days=3)
        self.complejo.save()
        for url, r in self.revisar().items():
            if r.status_code == 200 and 'pdf' not in r.get('Content-Type', ''):
                self.assertContains(r, "Portal en pausa", msg_prefix=url)

    def test_dueno_ve_el_motivo(self):
        self.complejo.fecha_vencimiento = date.today() - timedelta(days=3)
        self.complejo.save()
        self.client.login(username="org_pinos", password="pass12345")
        r = self.client.get(reverse('portal_complejo', args=['los-pinos']))
        self.assertContains(r, "Tu plan venció")
