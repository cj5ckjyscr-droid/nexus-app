from datetime import timedelta
from decimal import Decimal
from unittest.mock import patch

from django.contrib.auth import authenticate
from django.contrib.auth.models import User
from django.contrib.sessions.backends.db import SessionStore
from django.core.files.uploadedfile import SimpleUploadedFile
from django.test import Client, RequestFactory, TestCase, override_settings
from django.utils import timezone

from .models import (
    AbonoSancion, ComplejoDeportivo, Configuracion, DetallePartido, Equipo,
    FotoGaleria, Jugador, Partido, Pago, Perfil, PlanSuscripcion, RolComplejo,
    Sancion, Torneo,
)


def firma_png():
    import base64, io
    from PIL import Image, ImageDraw
    img = Image.new("RGBA", (900, 400), (0, 0, 0, 0))
    ImageDraw.Draw(img).line([(80, 300), (300, 120), (600, 320), (820, 150)], fill=(0, 0, 0, 255), width=6)
    buf = io.BytesIO()
    img.save(buf, "PNG")
    return "data:image/png;base64," + base64.b64encode(buf.getvalue()).decode()


def imagen_falsa(nombre="foto.jpg"):
    return SimpleUploadedFile(nombre, b"contenido-de-prueba", content_type="image/jpeg")


class DosCanchasTestCase(TestCase):
    """Fixture base: dos ComplejoDeportivo (tenants) totalmente independientes,
    Cancha A y Cancha B, cada uno con su propio dueño, torneo, equipos,
    jugador, partido, sanción y foto de galería."""

    def setUp(self):
        self.plan = PlanSuscripcion.objects.create(
            nombre="Básico", precio_mensual=Decimal("10.00"),
            max_torneos=5, max_categorias_por_torneo=5,
        )

        self.org_a = User.objects.create_user("org_a", password="pass12345")
        self.complejo_a = ComplejoDeportivo.objects.create(
            nombre="Cancha A", slug="cancha-a", organizador=self.org_a,
            plan=self.plan, activo=True,
        )
        # En producción, gestionar_canchas_saas crea este RolComplejo
        # automáticamente al registrar la cancha; lo replicamos aquí.
        RolComplejo.objects.create(usuario=self.org_a, complejo=self.complejo_a, rol="ORG")
        self.torneo_a = Torneo.objects.create(
            complejo=self.complejo_a, nombre="Torneo A", organizador=self.org_a,
            costo_inscripcion=Decimal("50.00"),
        )
        self.equipo_a = Equipo.objects.create(
            torneo=self.torneo_a, dirigente=self.org_a, nombre="Equipo A",
            estado_inscripcion="APROBADO",
        )
        self.equipo_a2 = Equipo.objects.create(
            torneo=self.torneo_a, dirigente=self.org_a, nombre="Equipo A2",
            estado_inscripcion="APROBADO",
        )
        self.jugador_a = Jugador.objects.create(
            equipo=self.equipo_a, nombres="Jugador A", dorsal=10, cedula="1710034065",
        )
        self.partido_a = Partido.objects.create(
            torneo=self.torneo_a, equipo_local=self.equipo_a, equipo_visita=self.equipo_a2,
        )
        self.sancion_a = Sancion.objects.create(
            torneo=self.torneo_a, equipo=self.equipo_a, tipo="ADMIN",
            monto=Decimal("20.00"), descripcion="Deuda inscripción A", pagada=False,
        )
        self.foto_a = FotoGaleria.objects.create(
            complejo=self.complejo_a, titulo="Foto A", imagen=imagen_falsa("a.jpg"),
        )
        self.pago_a = Pago.objects.create(equipo=self.equipo_a, monto=Decimal("5.00"))

        self.org_b = User.objects.create_user("org_b", password="pass12345")
        self.complejo_b = ComplejoDeportivo.objects.create(
            nombre="Cancha B", slug="cancha-b", organizador=self.org_b,
            plan=self.plan, activo=True,
        )
        RolComplejo.objects.create(usuario=self.org_b, complejo=self.complejo_b, rol="ORG")
        self.torneo_b = Torneo.objects.create(
            complejo=self.complejo_b, nombre="Torneo B", organizador=self.org_b,
            costo_inscripcion=Decimal("50.00"),
        )
        self.equipo_b = Equipo.objects.create(
            torneo=self.torneo_b, dirigente=self.org_b, nombre="Equipo B",
            estado_inscripcion="APROBADO",
        )
        self.equipo_b2 = Equipo.objects.create(
            torneo=self.torneo_b, dirigente=self.org_b, nombre="Equipo B2",
            estado_inscripcion="APROBADO",
        )
        self.jugador_b = Jugador.objects.create(
            equipo=self.equipo_b, nombres="Jugador B", dorsal=7, cedula="1710034073",
        )
        self.partido_b = Partido.objects.create(
            torneo=self.torneo_b, equipo_local=self.equipo_b, equipo_visita=self.equipo_b2,
        )
        self.sancion_b = Sancion.objects.create(
            torneo=self.torneo_b, equipo=self.equipo_b, tipo="ADMIN",
            monto=Decimal("30.00"), descripcion="Deuda inscripción B", pagada=False,
        )
        self.foto_b = FotoGaleria.objects.create(
            complejo=self.complejo_b, titulo="Foto B", imagen=imagen_falsa("b.jpg"),
        )
        self.pago_b = Pago.objects.create(equipo=self.equipo_b, monto=Decimal("8.00"))


class ConfiguracionPorComplejoTest(DosCanchasTestCase):
    def test_organizador_no_comparte_configuracion_con_otra_cancha(self):
        self.client.login(username="org_a", password="pass12345")
        self.client.post("/configuracion/", {"iva_porcentaje": "18.00"})

        self.client.login(username="org_b", password="pass12345")
        self.client.post("/configuracion/", {"iva_porcentaje": "5.00"})

        config_a = Configuracion.objects.get(complejo=self.complejo_a)
        config_b = Configuracion.objects.get(complejo=self.complejo_b)

        self.assertEqual(config_a.iva_porcentaje, Decimal("18.00"))
        self.assertEqual(config_b.iva_porcentaje, Decimal("5.00"))


class GaleriaPorComplejoTest(DosCanchasTestCase):
    def test_organizador_no_ve_fotos_de_otra_cancha(self):
        self.client.login(username="org_a", password="pass12345")
        response = self.client.get("/medios/")

        fotos_mostradas = list(response.context["fotos"])
        self.assertIn(self.foto_a, fotos_mostradas)
        self.assertNotIn(self.foto_b, fotos_mostradas)

    def test_organizador_no_puede_borrar_foto_de_otra_cancha(self):
        self.client.login(username="org_a", password="pass12345")
        self.client.post(f"/medios/eliminar-foto/{self.foto_b.id}/")

        self.assertTrue(FotoGaleria.objects.filter(id=self.foto_b.id).exists())


class CancelarInscripcionTest(DosCanchasTestCase):
    def test_organizador_no_puede_cancelar_inscripcion_de_equipo_de_otra_cancha(self):
        self.client.login(username="org_a", password="pass12345")
        self.client.post(f"/cancelar-inscripcion/{self.equipo_b.id}/", {})

        self.equipo_b.refresh_from_db()
        self.assertEqual(self.equipo_b.estado_inscripcion, "APROBADO")


class CarnetsTest(DosCanchasTestCase):
    def test_usuario_ajeno_no_puede_imprimir_carnets_de_otra_cancha(self):
        User.objects.create_user("aficionado", password="pass12345")
        self.client.login(username="aficionado", password="pass12345")

        response = self.client.get(f"/imprimir-carnets/{self.equipo_a.id}/")

        self.assertNotEqual(response.status_code, 200)

    def test_organizador_no_puede_imprimir_carnets_de_otra_cancha(self):
        self.client.login(username="org_b", password="pass12345")

        response = self.client.get(f"/imprimir-carnets/{self.equipo_a.id}/")

        self.assertNotEqual(response.status_code, 200)


class ReciboPagoTest(DosCanchasTestCase):
    """Usamos raise_request_exception=False para que un error inesperado
    dentro de la vista (por ejemplo, el bug preexistente y no relacionado
    del filtro 'floatform' en acta_pago_pdf.html) no se confunda con el
    bloqueo de acceso que estamos verificando aquí: la única respuesta
    aceptable para estos casos es una redirección (302), nunca un 200
    ni un crash."""

    def test_anonimo_no_puede_ver_recibo_de_pago(self):
        client = self.client_class(raise_request_exception=False)
        response = client.get(f"/pago/pdf/{self.pago_a.id}/")

        self.assertEqual(response.status_code, 302)

    def test_organizador_no_puede_ver_recibo_de_pago_de_otra_cancha(self):
        client = self.client_class(raise_request_exception=False)
        client.login(username="org_b", password="pass12345")

        response = client.get(f"/pago/pdf/{self.pago_a.id}/")

        self.assertEqual(response.status_code, 302)


class RegistrarPagoTest(DosCanchasTestCase):
    def test_organizador_no_puede_registrar_pago_a_equipo_de_otra_cancha(self):
        self.client.login(username="org_a", password="pass12345")

        pagos_previos_equipo_b = Pago.objects.filter(equipo=self.equipo_b).count()

        # POST directo sin '?equipo=' en la URL, intentando inyectar un
        # equipo de la Cancha B en el campo 'equipo' del formulario.
        self.client.post("/pago/registrar/", {
            "equipo": self.equipo_b.id,
            "monto": "10.00",
            "fecha": "2026-01-01",
        })

        self.assertEqual(
            Pago.objects.filter(equipo=self.equipo_b).count(),
            pagos_previos_equipo_b,
        )


class EliminarMultaTest(DosCanchasTestCase):
    def test_vocal_no_puede_borrar_sancion_sin_partido_de_otra_cancha(self):
        # sancion_b no tiene 'partido' asociado (es una deuda administrativa
        # de inscripción), que es justo el caso que se salta la verificación
        # de acceso en el código actual.
        self.assertIsNone(self.sancion_b.partido)

        self.client.login(username="org_a", password="pass12345")
        self.client.post(f"/vocalia/eliminar_multa/{self.sancion_b.id}/")

        self.assertTrue(Sancion.objects.filter(id=self.sancion_b.id).exists())


class RevertirCobroSancionTest(DosCanchasTestCase):
    def test_vocal_no_puede_reversar_abono_de_sancion_de_otra_cancha(self):
        from .models import AbonoSancion

        self.sancion_b.monto_pagado = Decimal("10.00")
        self.sancion_b.save()
        AbonoSancion.objects.create(sancion=self.sancion_b, monto=Decimal("10.00"))

        self.client.login(username="org_a", password="pass12345")
        self.client.post(f"/sancion/reversar/{self.sancion_b.id}/")

        self.sancion_b.refresh_from_db()
        self.assertEqual(self.sancion_b.monto_pagado, Decimal("10.00"))


class GestionarVocaliaTest(DosCanchasTestCase):
    def test_vocal_no_puede_cobrar_deuda_de_sancion_de_otra_cancha(self):
        self.client.login(username="org_a", password="pass12345")

        self.client.post(f"/vocalia/{self.partido_a.id}/", {
            "cobrar_deuda": "1",
            "sancion_id": self.sancion_b.id,
            "monto_abono": "30.00",
        })

        self.sancion_b.refresh_from_db()
        self.assertEqual(self.sancion_b.monto_pagado, Decimal("0.00"))
        self.assertFalse(self.sancion_b.pagada)

    def test_vocal_no_puede_multar_equipo_de_otra_cancha_desde_su_propio_partido(self):
        self.client.login(username="org_a", password="pass12345")

        multas_previas_equipo_b = Sancion.objects.filter(equipo=self.equipo_b).count()

        self.client.post(f"/vocalia/{self.partido_a.id}/", {
            "nueva_multa": "1",
            "equipo_multa": self.equipo_b.id,
            "motivo_multa": "Multa inyectada desde otra cancha",
            "monto_multa": "5.00",
        })

        self.assertEqual(
            Sancion.objects.filter(equipo=self.equipo_b).count(),
            multas_previas_equipo_b,
        )

    def test_vocal_no_puede_registrar_incidencia_a_jugador_de_otro_equipo(self):
        self.client.login(username="org_a", password="pass12345")

        goles_antes = self.partido_a.goles_local

        # jugador_b no juega en este partido (ni siquiera es de esta cancha).
        self.client.post(f"/vocalia/incidencia/{self.partido_a.id}/", {
            "jugador_id": self.jugador_b.id,
            "tipo": "GOL",
            "minuto": "10",
        })

        self.partido_a.refresh_from_db()
        self.assertEqual(self.partido_a.goles_local, goles_antes)
        self.assertFalse(
            self.jugador_b.detallepartido_set.filter(partido=self.partido_a).exists()
        )


class AutomatizacionDiariaSaasTest(TestCase):
    """El token del cron debe leerse de settings (configurable por variable
    de entorno), no estar hardcodeado en la vista."""

    @override_settings(CRON_SECRET_TOKEN="otro-token-de-prueba")
    def test_acepta_el_token_configurado_en_settings(self):
        response = self.client.get("/api/cron/revision-diaria/?token=otro-token-de-prueba")
        self.assertEqual(response.status_code, 200)

    @override_settings(CRON_SECRET_TOKEN="otro-token-de-prueba")
    def test_rechaza_el_token_viejo_si_settings_cambio(self):
        response = self.client.get("/api/cron/revision-diaria/?token=NEXUS_SECRETO_2026")
        self.assertEqual(response.status_code, 403)


class LimiteJugadoresPorPlanTest(DosCanchasTestCase):
    def test_no_deja_fichar_mas_jugadores_que_el_limite_del_plan(self):
        self.plan.max_jugadores = 1
        self.plan.save()
        # complejo_a ya tiene 1 jugador (jugador_a) por el fixture base.

        self.client.login(username="org_a", password="pass12345")
        self.client.post(f"/jugadores/?equipo={self.equipo_a2.id}", {
            "equipo": self.equipo_a2.id,
            "autoriza_datos": "on", "nombres": "Jugador Nuevo",
            "dorsal": "99",
            "cedula": "1710000017",
        })

        self.assertEqual(
            Jugador.objects.filter(equipo__torneo__complejo=self.complejo_a).count(), 1,
        )

    def test_limite_de_una_cancha_no_afecta_a_la_otra(self):
        self.plan.max_jugadores = 1
        self.plan.save()
        # complejo_a está al límite (1/1), pero complejo_b debe poder seguir
        # fichando dentro de su propio cupo independiente.
        self.equipo_b.cupos_pagados = 10
        self.equipo_b.save()
        self.jugador_b.delete()  # dejamos a complejo_b en 0/1 para este caso

        self.client.login(username="org_b", password="pass12345")
        self.client.post(f"/jugadores/?equipo={self.equipo_b.id}", {
            "equipo": self.equipo_b.id,
            "autoriza_datos": "on", "nombres": "Jugador B Nuevo",
            "dorsal": "9",
            "cedula": "1710000025",
        })

        self.assertEqual(
            Jugador.objects.filter(equipo__torneo__complejo=self.complejo_b).count(), 1,
        )


class CierreDiarioCajaTest(DosCanchasTestCase):
    def setUp(self):
        super().setUp()
        self.hoy = timezone.localtime(timezone.now()).date()

        # Cancha A: una inscripción abonada hoy ($20) + un pago directo hoy ($5, ya viene del fixture).
        self.abono_a = AbonoSancion.objects.create(sancion=self.sancion_a, monto=Decimal("20.00"))

        # Cancha B: un abono de sanción hoy que NO debe filtrarse a la caja de A.
        self.abono_b = AbonoSancion.objects.create(sancion=self.sancion_b, monto=Decimal("30.00"))

        # Un abono de la Cancha A pero de ayer: no debe salir en la caja de HOY.
        self.sancion_a_vieja = Sancion.objects.create(
            torneo=self.torneo_a, equipo=self.equipo_a, tipo="ADMIN",
            monto=Decimal("15.00"), descripcion="Deuda vieja A", pagada=False,
        )
        self.abono_a_viejo = AbonoSancion.objects.create(sancion=self.sancion_a_vieja, monto=Decimal("15.00"))
        AbonoSancion.objects.filter(id=self.abono_a_viejo.id).update(
            fecha=timezone.now() - timedelta(days=1)
        )

    def test_caja_de_una_cancha_no_incluye_movimientos_de_otra(self):
        self.client.login(username="org_a", password="pass12345")
        response = self.client.get("/finanzas/caja-diaria/")

        self.assertEqual(response.context["total_inscripciones"], 20.0)
        self.assertEqual(response.context["total_pagos_directos"], 5.0)
        self.assertEqual(response.context["total_ingresos"], 25.0)

    def test_caja_no_incluye_abonos_de_otro_dia(self):
        self.client.login(username="org_a", password="pass12345")
        response = self.client.get("/finanzas/caja-diaria/")

        descripciones = [m["descripcion"] for m in response.context["multas_cobradas"]]
        self.assertNotIn("Deuda vieja A", descripciones)

    def test_caja_respeta_el_filtro_de_fecha(self):
        self.client.login(username="org_a", password="pass12345")
        ayer = (self.hoy - timedelta(days=1)).isoformat()

        response = self.client.get(f"/finanzas/caja-diaria/?fecha={ayer}")

        self.assertEqual(response.context["total_multas"], 15.0)
        self.assertEqual(response.context["total_inscripciones"], 0.0)


class VocaliaFirmasTest(DosCanchasTestCase):
    def test_guardar_informe_registra_las_firmas_digitales(self):
        self.client.login(username="org_a", password="pass12345")

        firma = firma_png()
        self.client.post(f"/vocalia/{self.partido_a.id}/", {
            "guardar_informe": "1",
            "informe_vocal": "Sin novedad",
            "informe_arbitro": "Partido normal",
            "firma_local_base64": firma,
            "firma_visita_base64": firma,
            "validado_local": "on",
            "validado_visita": "on",
        })

        self.partido_a.refresh_from_db()
        # Las firmas se guardan comprimidas (recortadas, blanco y negro)
        self.assertTrue(self.partido_a.firma_local_base64.startswith("data:image/png;base64,"))
        self.assertTrue(self.partido_a.firma_visita_base64.startswith("data:image/png;base64,"))
        self.assertLess(len(self.partido_a.firma_local_base64), len(firma))
        self.assertEqual(self.partido_a.estado, "JUG")

    def test_firma_invalida_no_se_guarda_y_no_finaliza(self):
        self.client.login(username="org_a", password="pass12345")
        self.client.post(f"/vocalia/{self.partido_a.id}/", {
            "guardar_informe": "1",
            "firma_local_base64": "data:image/png;base64,AAAA",
            "firma_visita_base64": "data:image/png;base64,BBBB",
            "validado_local": "on",
            "validado_visita": "on",
        })
        self.partido_a.refresh_from_db()
        self.assertIsNone(self.partido_a.firma_local_base64)
        self.assertEqual(self.partido_a.estado, "ACTA")

    def test_vocal_de_otra_cancha_no_puede_firmar_partido_ajeno(self):
        self.client.login(username="org_b", password="pass12345")

        self.client.post(f"/vocalia/{self.partido_a.id}/", {
            "guardar_informe": "1",
            "firma_local_base64": "data:image/png;base64,INTRUSO",
        })

        self.partido_a.refresh_from_db()
        self.assertNotEqual(self.partido_a.firma_local_base64, "data:image/png;base64,INTRUSO")


class GestionarUsuariosTest(DosCanchasTestCase):
    def test_no_ve_ni_encuentra_usuarios_de_otra_cancha(self):
        self.client.login(username="org_a", password="pass12345")

        response = self.client.get("/usuarios/gestionar/", {"q": "org_b"})

        usuarios_listados = [p.usuario for p in response.context["perfiles"]]
        self.assertNotIn(self.org_b, usuarios_listados)


class CambiarEstadoTorneoTest(DosCanchasTestCase):
    def test_organizador_no_puede_cambiar_estado_de_torneo_de_otra_cancha(self):
        self.client.login(username="org_a", password="pass12345")

        self.client.post(f"/torneos/estado/{self.torneo_b.id}/")

        self.torneo_b.refresh_from_db()
        self.assertTrue(self.torneo_b.activo)

    def test_no_puede_reabrir_torneo_si_ya_esta_en_el_limite_del_plan(self):
        self.plan.max_torneos = 1
        self.plan.save()
        self.torneo_a.activo = False
        self.torneo_a.save()
        Torneo.objects.create(complejo=self.complejo_a, nombre="Otro Torneo A", organizador=self.org_a, activo=True)

        self.client.login(username="org_a", password="pass12345")
        self.client.post(f"/torneos/estado/{self.torneo_a.id}/")

        self.torneo_a.refresh_from_db()
        self.assertFalse(self.torneo_a.activo)

    def test_organizador_puede_finalizar_y_reabrir_su_propio_torneo(self):
        self.client.login(username="org_a", password="pass12345")

        self.client.post(f"/torneos/estado/{self.torneo_a.id}/")
        self.torneo_a.refresh_from_db()
        self.assertFalse(self.torneo_a.activo)

        self.client.post(f"/torneos/estado/{self.torneo_a.id}/")
        self.torneo_a.refresh_from_db()
        self.assertTrue(self.torneo_a.activo)


class GestionarMediosMultiUploadTest(DosCanchasTestCase):
    def test_puede_subir_varias_fotos_a_la_vez_y_quedan_en_su_cancha(self):
        self.client.login(username="org_a", password="pass12345")

        self.client.post("/medios/", {
            "btn_foto": "1",
            "titulo": "Fotos del torneo",
            "orden": "0",
            "imagen": [imagen_falsa("una.jpg"), imagen_falsa("dos.jpg")],
        })

        nuevas = FotoGaleria.objects.filter(complejo=self.complejo_a, titulo="Fotos del torneo")
        self.assertEqual(nuevas.count(), 2)


class GestionarSolicitudesTest(DosCanchasTestCase):
    def setUp(self):
        super().setUp()
        self.equipo_a.estado_inscripcion = "PENDIENTE"
        self.equipo_a.save()

    def test_la_pagina_carga_sin_reventar(self):
        self.client.login(username="org_a", password="pass12345")
        response = self.client.get("/solicitudes/")
        self.assertEqual(response.status_code, 200)

    def test_aprobar_solicitud_no_revienta_y_actualiza_estado(self):
        self.client.login(username="org_a", password="pass12345")
        response = self.client.post("/solicitudes/", {"equipo_id": self.equipo_a.id, "accion": "APROBAR"})

        self.assertEqual(response.status_code, 302)
        self.equipo_a.refresh_from_db()
        self.assertEqual(self.equipo_a.estado_inscripcion, "APROBADO")


class NotificarEquipoWhatsappTest(DosCanchasTestCase):
    def test_no_puede_notificar_a_equipo_de_otra_cancha(self):
        self.equipo_b.telefono_contacto = "0991234567"
        self.equipo_b.save()

        self.client.login(username="org_a", password="pass12345")
        response = self.client.get(f"/finanzas/notificar-whatsapp/{self.equipo_b.id}/")

        self.assertNotEqual(response.status_code, 200)
        self.assertNotIn("wa.me", response.get("Location", ""))

    def test_genera_enlace_de_whatsapp_para_su_propio_equipo(self):
        self.equipo_a.telefono_contacto = "0991234567"
        self.equipo_a.save()

        self.client.login(username="org_a", password="pass12345")
        response = self.client.get(f"/finanzas/notificar-whatsapp/{self.equipo_a.id}/")

        self.assertTrue(response["Location"].startswith("https://wa.me/593991234567?text="))


class GenerarHorariosImagenTest(DosCanchasTestCase):
    def setUp(self):
        super().setUp()
        self.partido_a.estado = "PROG"
        self.partido_a.fecha_hora = timezone.now() + timedelta(days=1)
        self.partido_a.save()

        self.partido_b.estado = "PROG"
        self.partido_b.fecha_hora = timezone.now() + timedelta(days=1)
        self.partido_b.save()

    def test_solo_muestra_partidos_de_su_propia_cancha(self):
        self.client.login(username="org_a", password="pass12345")
        response = self.client.get("/horarios/imagen/")

        partidos_mostrados = list(response.context["partidos"])
        self.assertIn(self.partido_a, partidos_mostrados)
        self.assertNotIn(self.partido_b, partidos_mostrados)


class MisFinanzasEquipoTest(DosCanchasTestCase):
    """org_a es dirigente de DOS equipos (equipo_a y equipo_a2) en el
    fixture base — el .get() de gestion_futbol asumía un solo equipo por
    dirigente y hubiera reventado con MultipleObjectsReturned aquí."""

    def test_no_revienta_cuando_el_dirigente_tiene_varios_equipos(self):
        self.client.login(username="org_a", password="pass12345")
        response = self.client.get("/mis-finanzas-equipo/")
        self.assertEqual(response.status_code, 200)

    def test_puede_elegir_entre_sus_equipos_y_ver_solo_esas_deudas(self):
        Sancion.objects.create(torneo=self.torneo_a, equipo=self.equipo_a, tipo="ADMIN", monto=Decimal("10.00"), descripcion="Deuda equipo A", pagada=False)
        Sancion.objects.create(torneo=self.torneo_a, equipo=self.equipo_a2, tipo="ADMIN", monto=Decimal("20.00"), descripcion="Deuda equipo A2", pagada=False)

        self.client.login(username="org_a", password="pass12345")
        response = self.client.get(f"/mis-finanzas-equipo/?equipo={self.equipo_a2.id}")

        self.assertEqual(response.context["equipo"], self.equipo_a2)
        descripciones = [s.descripcion for s in response.context["sanciones"]]
        self.assertIn("Deuda equipo A2", descripciones)
        self.assertNotIn("Deuda equipo A", descripciones)

    def test_no_puede_ver_finanzas_de_equipo_de_otro_dirigente(self):
        self.client.login(username="org_a", password="pass12345")
        response = self.client.get(f"/mis-finanzas-equipo/?equipo={self.equipo_b.id}")

        self.assertNotEqual(response.context["equipo"], self.equipo_b)


class LoginPorCedulaTest(DosCanchasTestCase):
    def setUp(self):
        super().setUp()
        self.org_a.perfil.cedula = "1710000009"
        self.org_a.perfil.save()
        self.org_b.perfil.cedula = "1710000017"
        self.org_b.perfil.save()

    def test_puede_iniciar_sesion_con_la_cedula(self):
        user = authenticate(username="1710000009", password="pass12345")
        self.assertEqual(user, self.org_a)

    def test_sigue_pudiendo_iniciar_sesion_con_el_username(self):
        user = authenticate(username="org_a", password="pass12345")
        self.assertEqual(user, self.org_a)

    def test_cedula_de_un_usuario_no_autentica_a_otro_con_su_propia_clave(self):
        user = authenticate(username="1710000009", password="otra-clave-cualquiera")
        self.assertIsNone(user)

    def test_cedula_inexistente_no_revienta(self):
        user = authenticate(username="9999999999", password="pass12345")
        self.assertIsNone(user)

    def test_login_por_cedula_via_formulario_funciona_end_to_end(self):
        response = self.client.post("/login/", {"username": "1710000017", "password": "pass12345"})
        self.assertRedirects(response, "/dashboard/", fetch_redirect_response=False)

    def test_registro_publico_no_revienta_al_iniciar_sesion_automaticamente(self):
        response = self.client.post("/registro/", {
            "username": "1701000000",
            "password1": "ClaveSegura123!",
            "password2": "ClaveSegura123!",
            "first_name": "Nuevo",
            "last_name": "Fan",
            "email": "nuevo_fan@example.com",
            "acepta_politica": "on", "inicio_registro": inicio_registro_valido(),
        })
        self.assertEqual(response.status_code, 302)


class ComplejoDeportivoEsDemoTest(TestCase):
    def test_es_demo_por_defecto_es_false(self):
        plan = PlanSuscripcion.objects.create(nombre="Plan X", precio_mensual=Decimal("10.00"))
        organizador = User.objects.create_user("dueno_real", password="pass12345")
        complejo = ComplejoDeportivo.objects.create(
            nombre="Cancha Real", slug="cancha-real", organizador=organizador, plan=plan,
        )
        self.assertFalse(complejo.es_demo)
        self.assertIsNone(complejo.fecha_asignacion_prueba)

    def test_puede_marcar_como_demo_con_fecha_de_asignacion(self):
        plan = PlanSuscripcion.objects.create(nombre="Plan Y", precio_mensual=Decimal("0.00"))
        usuario = User.objects.create_user("usuario_demo", password="pass12345")
        ahora = timezone.now()
        complejo = ComplejoDeportivo.objects.create(
            nombre="Cancha Demo", slug="cancha-demo", organizador=usuario, plan=plan,
            es_demo=True, fecha_asignacion_prueba=ahora,
        )
        self.assertTrue(complejo.es_demo)
        self.assertEqual(complejo.fecha_asignacion_prueba, ahora)


from .services.pruebas import (
    NOMBRE_PLAN_DEMO, crear_entorno_prueba, eliminar_entorno_prueba,
    obtener_equipo_simulado, obtener_o_crear_plan_demo,
)


class CrearEntornoPruebaBaseTest(TestCase):
    def test_crea_complejo_demo_propiedad_del_usuario(self):
        usuario = User.objects.create_user("tester1", password="pass12345")

        complejo = crear_entorno_prueba(usuario)

        self.assertTrue(complejo.es_demo)
        self.assertEqual(complejo.organizador, usuario)
        self.assertTrue(complejo.activo)
        self.assertIsNone(complejo.fecha_vencimiento)
        self.assertIsNotNone(complejo.fecha_asignacion_prueba)
        self.assertTrue(RolComplejo.objects.filter(usuario=usuario, complejo=complejo, rol="ORG").exists())

    def test_usa_un_plan_demo_con_limites_generosos(self):
        usuario = User.objects.create_user("tester2", password="pass12345")

        complejo = crear_entorno_prueba(usuario)

        self.assertEqual(complejo.plan.nombre, "Plan Demo (Prueba)")
        self.assertGreaterEqual(complejo.plan.max_jugadores, 36)

    def test_reutiliza_el_mismo_plan_demo_entre_usuarios(self):
        usuario1 = User.objects.create_user("tester3", password="pass12345")
        usuario2 = User.objects.create_user("tester4", password="pass12345")

        complejo1 = crear_entorno_prueba(usuario1)
        complejo2 = crear_entorno_prueba(usuario2)

        self.assertEqual(complejo1.plan_id, complejo2.plan_id)
        self.assertEqual(PlanSuscripcion.objects.filter(nombre="Plan Demo (Prueba)").count(), 1)

    def test_no_permite_asignar_a_quien_ya_es_organizador_de_una_cancha_real(self):
        plan = PlanSuscripcion.objects.create(nombre="Plan Z", precio_mensual=Decimal("10.00"))
        dueno_real = User.objects.create_user("dueno_real2", password="pass12345")
        ComplejoDeportivo.objects.create(
            nombre="Cancha Real 2", slug="cancha-real-2", organizador=dueno_real, plan=plan,
        )

        with self.assertRaises(ValueError):
            crear_entorno_prueba(dueno_real)

    def test_no_permite_asignar_dos_veces_al_mismo_usuario_sin_revocar(self):
        usuario = User.objects.create_user("tester5", password="pass12345")
        crear_entorno_prueba(usuario)

        with self.assertRaises(ValueError):
            crear_entorno_prueba(usuario)


class CrearEntornoPruebaEquiposYJugadoresTest(TestCase):
    def test_crea_un_torneo_con_seis_equipos(self):
        usuario = User.objects.create_user("tester6", password="pass12345")

        complejo = crear_entorno_prueba(usuario)

        torneo = Torneo.objects.get(complejo=complejo)
        self.assertEqual(Equipo.objects.filter(torneo=torneo).count(), 6)

    def test_cada_equipo_tiene_seis_jugadores_con_dorsales_del_uno_al_seis(self):
        usuario = User.objects.create_user("tester7", password="pass12345")

        complejo = crear_entorno_prueba(usuario)

        for equipo in Equipo.objects.filter(torneo__complejo=complejo):
            dorsales = sorted(equipo.jugadores.values_list("dorsal", flat=True))
            self.assertEqual(dorsales, [1, 2, 3, 4, 5, 6])

    def test_36_jugadores_con_cedulas_unicas(self):
        usuario = User.objects.create_user("tester8", password="pass12345")

        complejo = crear_entorno_prueba(usuario)

        jugadores = Jugador.objects.filter(equipo__torneo__complejo=complejo)
        self.assertEqual(jugadores.count(), 36)
        cedulas = list(jugadores.values_list("cedula", flat=True))
        self.assertEqual(len(cedulas), len(set(cedulas)))

    def test_equipos_estan_aprobados_y_el_usuario_de_prueba_es_el_dirigente(self):
        usuario = User.objects.create_user("tester9", password="pass12345")

        complejo = crear_entorno_prueba(usuario)

        for equipo in Equipo.objects.filter(torneo__complejo=complejo):
            self.assertEqual(equipo.estado_inscripcion, "APROBADO")
            self.assertEqual(equipo.dirigente, usuario)
            self.assertGreater(equipo.cupos_disponibles, 0)


class CrearEntornoPruebaPartidosTest(TestCase):
    def test_crea_partidos_jugados_y_partidos_futuros(self):
        usuario = User.objects.create_user("tester10", password="pass12345")

        complejo = crear_entorno_prueba(usuario)

        partidos = Partido.objects.filter(torneo__complejo=complejo)
        self.assertEqual(partidos.filter(estado="JUG").count(), 3)
        self.assertEqual(partidos.filter(estado="PROG").count(), 3)

    def test_partidos_futuros_tienen_fecha_en_el_futuro_y_sin_resultado(self):
        usuario = User.objects.create_user("tester11", password="pass12345")

        complejo = crear_entorno_prueba(usuario)

        ahora = timezone.now()
        for partido in Partido.objects.filter(torneo__complejo=complejo, estado="PROG"):
            self.assertIsNotNone(partido.fecha_hora)
            self.assertGreater(partido.fecha_hora, ahora)
            self.assertEqual(partido.goles_local, 0)
            self.assertEqual(partido.goles_visita, 0)

    def test_hay_al_menos_una_tarjeta_amarilla_y_una_roja_con_su_multa(self):
        usuario = User.objects.create_user("tester12", password="pass12345")

        complejo = crear_entorno_prueba(usuario)

        self.assertTrue(DetallePartido.objects.filter(
            partido__torneo__complejo=complejo, tipo="TA",
        ).exists())
        self.assertTrue(DetallePartido.objects.filter(
            partido__torneo__complejo=complejo, tipo="TR",
        ).exists())
        self.assertTrue(Sancion.objects.filter(
            torneo__complejo=complejo, tipo="AMARILLA",
        ).exists())
        self.assertTrue(Sancion.objects.filter(
            torneo__complejo=complejo, tipo="ROJA",
        ).exists())

    def test_tarjeta_roja_incrementa_el_contador_del_jugador(self):
        usuario = User.objects.create_user("tester13", password="pass12345")

        complejo = crear_entorno_prueba(usuario)

        jugador_expulsado = Jugador.objects.get(
            equipo__torneo__complejo=complejo,
            detallepartido__tipo="TR",
        )
        self.assertEqual(jugador_expulsado.rojas_directas_acumuladas, 1)

    def test_partidos_jugados_tienen_goles_registrados_como_detalle(self):
        usuario = User.objects.create_user("tester14", password="pass12345")

        complejo = crear_entorno_prueba(usuario)

        goles = DetallePartido.objects.filter(partido__torneo__complejo=complejo, tipo="GOL")
        self.assertGreaterEqual(goles.count(), 4)


class EliminarEntornoPruebaTest(TestCase):
    def test_borra_el_complejo_demo_y_todos_sus_datos(self):
        usuario = User.objects.create_user("tester15", password="pass12345")
        complejo = crear_entorno_prueba(usuario)
        complejo_id = complejo.id

        eliminar_entorno_prueba(usuario)

        self.assertFalse(ComplejoDeportivo.objects.filter(id=complejo_id).exists())
        self.assertFalse(Torneo.objects.filter(complejo_id=complejo_id).exists())
        self.assertFalse(Equipo.objects.filter(torneo__complejo_id=complejo_id).exists())
        self.assertFalse(Jugador.objects.filter(equipo__torneo__complejo_id=complejo_id).exists())
        self.assertFalse(Partido.objects.filter(torneo__complejo_id=complejo_id).exists())
        self.assertFalse(Sancion.objects.filter(torneo__complejo_id=complejo_id).exists())
        self.assertFalse(RolComplejo.objects.filter(complejo_id=complejo_id).exists())

    def test_no_afecta_cancha_real_del_mismo_usuario_si_no_es_demo(self):
        # Caso defensivo: aunque hoy no debería poder coexistir (organizador
        # es OneToOne), confirmamos que el filtro es siempre es_demo=True.
        plan = PlanSuscripcion.objects.create(nombre="Plan W", precio_mensual=Decimal("10.00"))
        usuario = User.objects.create_user("dueno_real3", password="pass12345")
        cancha_real = ComplejoDeportivo.objects.create(
            nombre="Cancha Real 3", slug="cancha-real-3", organizador=usuario, plan=plan,
            es_demo=False,
        )

        eliminar_entorno_prueba(usuario)

        self.assertTrue(ComplejoDeportivo.objects.filter(id=cancha_real.id).exists())

    def test_es_idempotente_si_el_usuario_no_tiene_entorno_de_prueba(self):
        usuario = User.objects.create_user("tester16", password="pass12345")

        eliminar_entorno_prueba(usuario)  # no debe lanzar excepción

        self.assertFalse(ComplejoDeportivo.objects.filter(organizador=usuario).exists())

    def test_reasignar_despues_de_revocar_genera_datos_frescos(self):
        usuario = User.objects.create_user("tester17", password="pass12345")
        complejo1 = crear_entorno_prueba(usuario)
        equipo1_ids = set(Equipo.objects.filter(torneo__complejo=complejo1).values_list("id", flat=True))

        eliminar_entorno_prueba(usuario)
        complejo2 = crear_entorno_prueba(usuario)
        equipo2_ids = set(Equipo.objects.filter(torneo__complejo=complejo2).values_list("id", flat=True))

        self.assertNotEqual(complejo1.id, complejo2.id)
        self.assertEqual(equipo1_ids.intersection(equipo2_ids), set())
        self.assertEqual(Equipo.objects.filter(torneo__complejo=complejo2).count(), 6)


class GestionarRolesPruebaTest(TestCase):
    def setUp(self):
        self.superadmin = User.objects.create_superuser("elsuper", password="pass12345")
        self.candidato = User.objects.create_user("candidato1", password="pass12345")

    def test_usuario_normal_no_puede_acceder(self):
        self.client.login(username="candidato1", password="pass12345")
        response = self.client.get("/nexus-admin/pruebas/")
        self.assertNotEqual(response.status_code, 200)

    def test_superadmin_puede_asignar_el_rol(self):
        self.client.login(username="elsuper", password="pass12345")

        response = self.client.post("/nexus-admin/pruebas/", {
            "usuario_id": self.candidato.id, "asignar": "1",
        })

        self.assertEqual(response.status_code, 302)
        self.assertTrue(ComplejoDeportivo.objects.filter(organizador=self.candidato, es_demo=True).exists())

    def test_superadmin_puede_quitar_el_rol(self):
        crear_entorno_prueba(self.candidato)
        self.client.login(username="elsuper", password="pass12345")

        response = self.client.post("/nexus-admin/pruebas/", {
            "usuario_id": self.candidato.id, "quitar": "1",
        })

        self.assertEqual(response.status_code, 302)
        self.assertFalse(ComplejoDeportivo.objects.filter(organizador=self.candidato).exists())

    def test_no_puede_asignar_a_un_organizador_real_via_el_panel(self):
        plan = PlanSuscripcion.objects.create(nombre="Plan V", precio_mensual=Decimal("10.00"))
        ComplejoDeportivo.objects.create(
            nombre="Cancha Real 4", slug="cancha-real-4", organizador=self.candidato, plan=plan,
        )
        self.client.login(username="elsuper", password="pass12345")

        self.client.post("/nexus-admin/pruebas/", {
            "usuario_id": self.candidato.id, "asignar": "1",
        })

        self.assertEqual(ComplejoDeportivo.objects.filter(organizador=self.candidato).count(), 1)
        self.assertFalse(ComplejoDeportivo.objects.filter(organizador=self.candidato, es_demo=True).exists())

    def test_la_lista_muestra_el_estado_de_cada_usuario(self):
        crear_entorno_prueba(self.candidato)
        self.client.login(username="elsuper", password="pass12345")

        response = self.client.get("/nexus-admin/pruebas/")

        filas = {fila["usuario"]: fila for fila in response.context["filas"]}
        self.assertTrue(filas[self.candidato]["tiene_prueba"])


class DashboardSaasExcluyeDemoTest(TestCase):
    def test_canchas_demo_no_aparecen_en_el_control_saas(self):
        superadmin = User.objects.create_superuser("elsuper2", password="pass12345")
        usuario_demo = User.objects.create_user("candidato2", password="pass12345")
        plan = PlanSuscripcion.objects.create(nombre="Plan U", precio_mensual=Decimal("10.00"))
        organizador_real = User.objects.create_user("dueno_real5", password="pass12345")
        cancha_real = ComplejoDeportivo.objects.create(
            nombre="Cancha Real 5", slug="cancha-real-5", organizador=organizador_real, plan=plan,
        )
        cancha_demo = crear_entorno_prueba(usuario_demo)

        self.client.login(username="elsuper2", password="pass12345")
        response = self.client.get("/nexus-admin/")

        canchas_mostradas = [c.id for c in response.context["canchas"]]
        self.assertIn(cancha_real.id, canchas_mostradas)
        self.assertNotIn(cancha_demo.id, canchas_mostradas)


class BannerModoPruebaTest(TestCase):
    def test_usuario_de_prueba_ve_el_banner(self):
        usuario = User.objects.create_user("tester18", password="pass12345")
        crear_entorno_prueba(usuario)
        self.client.login(username="tester18", password="pass12345")

        response = self.client.get("/dashboard/")

        self.assertTrue(response.context["es_entorno_prueba"])
        self.assertContains(response, "PRUEBA")

    def test_usuario_normal_no_ve_el_banner(self):
        plan = PlanSuscripcion.objects.create(nombre="Plan T", precio_mensual=Decimal("10.00"))
        organizador = User.objects.create_user("dueno_real6", password="pass12345")
        ComplejoDeportivo.objects.create(
            nombre="Cancha Real 6", slug="cancha-real-6", organizador=organizador, plan=plan,
        )
        self.client.login(username="dueno_real6", password="pass12345")

        response = self.client.get("/dashboard/")

        self.assertFalse(response.context["es_entorno_prueba"])

    def test_anonimo_no_revienta(self):
        response = self.client.get("/login/")
        self.assertEqual(response.status_code, 200)


class PreciosPublicosExcluyePlanDemoTest(TestCase):
    def test_el_plan_demo_no_aparece_en_la_pagina_publica_de_precios(self):
        PlanSuscripcion.objects.create(nombre="Plan Básico", precio_mensual=Decimal("10.00"))
        usuario = User.objects.create_user("tester23", password="pass12345")
        crear_entorno_prueba(usuario)  # crea (o reutiliza) el Plan Demo (Prueba)

        response = self.client.get("/precios/")

        nombres_planes = [p.nombre for p in response.context["planes"]]
        self.assertNotIn(NOMBRE_PLAN_DEMO, nombres_planes)
        self.assertIn("Plan Básico", nombres_planes)


class LandingPrincipalExcluyeDemoTest(TestCase):
    def test_las_canchas_demo_no_aparecen_en_el_landing_publico(self):
        plan = PlanSuscripcion.objects.create(nombre="Plan Real", precio_mensual=Decimal("10.00"))
        organizador_real = User.objects.create_user("dueno_real7", password="pass12345")
        cancha_real = ComplejoDeportivo.objects.create(
            nombre="Cancha Real 7", slug="cancha-real-7", organizador=organizador_real,
            plan=plan, activo=True,
        )
        usuario_demo = User.objects.create_user("tester24", password="pass12345")
        cancha_demo = crear_entorno_prueba(usuario_demo)

        response = self.client.get("/")

        ids_mostrados = [c.id for c in response.context["canchas"]]
        self.assertIn(cancha_real.id, ids_mostrados)
        self.assertNotIn(cancha_demo.id, ids_mostrados)


class CrearEntornoPruebaEsAtomicoTest(TestCase):
    def test_una_falla_a_mitad_de_la_siembra_no_deja_nada_a_medio_crear(self):
        usuario = User.objects.create_user("tester28", password="pass12345")

        with patch(
            "core.services.pruebas._sembrar_partidos",
            side_effect=RuntimeError("fallo simulado a mitad de la siembra"),
        ):
            with self.assertRaises(RuntimeError):
                crear_entorno_prueba(usuario)

        # Como crear_entorno_prueba está envuelta en transaction.atomic,
        # el fallo revierte TODO: no debe quedar ni el ComplejoDeportivo,
        # ni el RolComplejo, ni el Torneo/Categoría, ni los equipos ya
        # sembrados antes del fallo.
        self.assertFalse(ComplejoDeportivo.objects.filter(organizador=usuario).exists())
        self.assertFalse(RolComplejo.objects.filter(usuario=usuario).exists())
        self.assertFalse(Torneo.objects.filter(organizador=usuario).exists())
        self.assertFalse(Equipo.objects.filter(dirigente=usuario).exists())

    def test_una_colision_de_nombre_no_deja_organizador_a_medio_provisionar(self):
        plan = PlanSuscripcion.objects.create(nombre="Plan Colisión", precio_mensual=Decimal("10.00"))
        otro_organizador = User.objects.create_user("dueno_real9", password="pass12345")
        usuario = User.objects.create_user("tester29", password="pass12345")
        # Una cancha real que por coincidencia tiene el mismo nombre único
        # que usaría crear_entorno_prueba para este usuario.
        ComplejoDeportivo.objects.create(
            nombre=f"Demo - {usuario.username}", slug="colision-slug",
            organizador=otro_organizador, plan=plan,
        )

        from django.db import IntegrityError
        with self.assertRaises(IntegrityError):
            crear_entorno_prueba(usuario)

        # El usuario no queda "medio organizador": no se le creó nada.
        self.assertFalse(ComplejoDeportivo.objects.filter(organizador=usuario).exists())


class GestionarRolesPruebaColisionDeNombreTest(TestCase):
    def test_colision_de_nombre_muestra_mensaje_de_error_amigable_y_no_bloquea_reintentos(self):
        superadmin = User.objects.create_superuser("elsuper5", password="pass12345")
        plan = PlanSuscripcion.objects.create(nombre="Plan Colisión 2", precio_mensual=Decimal("10.00"))
        otro_organizador = User.objects.create_user("dueno_real10", password="pass12345")
        candidato = User.objects.create_user("candidato3", password="pass12345")
        ComplejoDeportivo.objects.create(
            nombre=f"Demo - {candidato.username}", slug="colision-slug-2",
            organizador=otro_organizador, plan=plan,
        )

        self.client.login(username="elsuper5", password="pass12345")
        response = self.client.post("/nexus-admin/pruebas/", {
            "usuario_id": candidato.id, "asignar": "1",
        }, follow=True)

        mensajes = [str(m) for m in response.context["messages"]]
        self.assertTrue(any("nombre en conflicto" in m for m in mensajes))
        # El candidato no quedó a medio provisionar: puede reintentar
        # (no dispara el ValueError de "ya es organizador").
        self.assertFalse(ComplejoDeportivo.objects.filter(organizador=candidato).exists())


class PortalComplejoBloqueaDemoTest(TestCase):
    def setUp(self):
        self.usuario_demo = User.objects.create_user("tester25", password="pass12345")
        self.complejo_demo = crear_entorno_prueba(self.usuario_demo)

    def test_visitante_anonimo_no_puede_ver_el_portal_de_una_cancha_demo(self):
        response = self.client.get(f"/cancha/{self.complejo_demo.slug}/")
        self.assertEqual(response.status_code, 404)

    def test_otro_usuario_logueado_no_puede_ver_el_portal_de_una_cancha_demo_ajena(self):
        otro = User.objects.create_user("tester26", password="pass12345")
        self.client.login(username="tester26", password="pass12345")

        response = self.client.get(f"/cancha/{self.complejo_demo.slug}/")

        self.assertEqual(response.status_code, 404)

    def test_el_dueno_del_entorno_de_prueba_si_puede_ver_su_propio_portal(self):
        self.client.login(username="tester25", password="pass12345")

        response = self.client.get(f"/cancha/{self.complejo_demo.slug}/")

        self.assertEqual(response.status_code, 200)

    def test_el_superusuario_puede_ver_el_portal_de_cualquier_cancha_demo(self):
        User.objects.create_superuser("elsuper3", password="pass12345")
        self.client.login(username="elsuper3", password="pass12345")

        response = self.client.get(f"/cancha/{self.complejo_demo.slug}/")

        self.assertEqual(response.status_code, 200)


class GestionarCanchasSaasExcluyeDemoTest(TestCase):
    def test_las_canchas_demo_no_aparecen_en_gestionar_canchas_saas(self):
        superadmin = User.objects.create_superuser("elsuper4", password="pass12345")
        plan = PlanSuscripcion.objects.create(nombre="Plan Real 2", precio_mensual=Decimal("10.00"))
        organizador_real = User.objects.create_user("dueno_real8", password="pass12345")
        cancha_real = ComplejoDeportivo.objects.create(
            nombre="Cancha Real 8", slug="cancha-real-8", organizador=organizador_real, plan=plan,
        )
        usuario_demo = User.objects.create_user("tester27", password="pass12345")
        cancha_demo = crear_entorno_prueba(usuario_demo)

        self.client.login(username="elsuper4", password="pass12345")
        response = self.client.get("/nexus-admin/canchas/")

        ids_mostrados = [c.id for c in response.context["canchas"]]
        self.assertIn(cancha_real.id, ids_mostrados)
        self.assertNotIn(cancha_demo.id, ids_mostrados)


class SiembraDemoNombresRealistasTest(TestCase):
    def test_el_torneo_y_la_categoria_tienen_nombres_realistas(self):
        usuario = User.objects.create_user("nombres1", password="pass12345")

        complejo = crear_entorno_prueba(usuario)

        torneo = Torneo.objects.get(complejo=complejo)
        self.assertEqual(torneo.nombre, "Copa Apertura 2026")
        self.assertEqual(torneo.categoria.nombre, "Segunda Categoría")

    def test_los_seis_equipos_tienen_nombres_de_liga_barrial_no_genericos(self):
        usuario = User.objects.create_user("nombres2", password="pass12345")

        complejo = crear_entorno_prueba(usuario)

        nombres_equipos = list(
            Equipo.objects.filter(torneo__complejo=complejo).order_by('id').values_list('nombre', flat=True)
        )
        self.assertEqual(nombres_equipos, [
            "Deportivo Chillos", "Atlético Valle", "Real San Rafael",
            "Juventud Amaguaña", "Unión Sangolquí", "Estrella del Valle",
        ])
        for nombre in nombres_equipos:
            self.assertNotIn("Demo", nombre)

    def test_los_36_jugadores_tienen_nombre_y_apellido_reales_y_unicos(self):
        usuario = User.objects.create_user("nombres3", password="pass12345")

        complejo = crear_entorno_prueba(usuario)

        nombres = list(
            Jugador.objects.filter(equipo__torneo__complejo=complejo).values_list('nombres', flat=True)
        )
        self.assertEqual(len(nombres), 36)
        self.assertEqual(len(set(nombres)), 36)
        for nombre in nombres:
            self.assertNotIn("Demo", nombre)
            self.assertNotIn("Jugador ", nombre)
            self.assertEqual(len(nombre.split()), 2)


class ObtenerEquipoSimuladoTest(TestCase):
    def _request_con_sesion(self, usuario, equipo_id=None):
        request = RequestFactory().get('/')
        request.user = usuario
        request.session = SessionStore()
        if equipo_id is not None:
            request.session['equipo_simulado_id'] = equipo_id
        return request

    def test_sin_nada_en_sesion_devuelve_none(self):
        usuario = User.objects.create_user("simulador1", password="pass12345")

        request = self._request_con_sesion(usuario)

        self.assertIsNone(obtener_equipo_simulado(request))

    def test_devuelve_el_equipo_si_es_dirigente_de_su_propia_cancha_demo(self):
        usuario = User.objects.create_user("simulador2", password="pass12345")
        complejo = crear_entorno_prueba(usuario)
        mi_equipo = Equipo.objects.filter(torneo__complejo=complejo).first()

        request = self._request_con_sesion(usuario, equipo_id=mi_equipo.id)

        self.assertEqual(obtener_equipo_simulado(request), mi_equipo)

    def test_no_confia_en_un_equipo_de_otro_usuario_de_prueba(self):
        usuario = User.objects.create_user("simulador3", password="pass12345")
        crear_entorno_prueba(usuario)
        otro_usuario = User.objects.create_user("simulador4", password="pass12345")
        otro_complejo = crear_entorno_prueba(otro_usuario)
        equipo_ajeno = Equipo.objects.filter(torneo__complejo=otro_complejo).first()

        request = self._request_con_sesion(usuario, equipo_id=equipo_ajeno.id)

        self.assertIsNone(obtener_equipo_simulado(request))

    def test_no_confia_en_un_equipo_de_una_cancha_real(self):
        plan = PlanSuscripcion.objects.create(nombre="Plan RS", precio_mensual=Decimal("10.00"))
        usuario = User.objects.create_user("simulador5", password="pass12345")
        complejo_real = ComplejoDeportivo.objects.create(
            nombre="Cancha Real RS", slug="cancha-real-rs", organizador=usuario, plan=plan,
        )
        torneo_real = Torneo.objects.create(complejo=complejo_real, nombre="Torneo Real RS", organizador=usuario)
        equipo_real = Equipo.objects.create(
            torneo=torneo_real, dirigente=usuario, nombre="Equipo Real RS", estado_inscripcion="APROBADO",
        )

        request = self._request_con_sesion(usuario, equipo_id=equipo_real.id)

        self.assertIsNone(obtener_equipo_simulado(request))

    def test_deja_de_encontrar_el_equipo_si_le_revocan_el_rol_de_prueba_a_mitad_de_sesion(self):
        usuario = User.objects.create_user("simulador6", password="pass12345")
        complejo = crear_entorno_prueba(usuario)
        mi_equipo = Equipo.objects.filter(torneo__complejo=complejo).first()
        request = self._request_con_sesion(usuario, equipo_id=mi_equipo.id)
        self.assertIsNotNone(obtener_equipo_simulado(request))

        eliminar_entorno_prueba(usuario)

        self.assertIsNone(obtener_equipo_simulado(request))

    def test_no_confia_en_un_equipo_ajeno_aunque_el_usuario_figure_como_dirigente(self):
        usuario = User.objects.create_user("simulador7", password="pass12345")
        otro_usuario = User.objects.create_user("simulador8", password="pass12345")
        complejo_ajeno = crear_entorno_prueba(otro_usuario)
        torneo_ajeno = Torneo.objects.get(complejo=complejo_ajeno)
        equipo_con_dirigente_prestado = Equipo.objects.create(
            torneo=torneo_ajeno, dirigente=usuario, nombre="Equipo Infiltrado", estado_inscripcion="APROBADO",
        )

        request = self._request_con_sesion(usuario, equipo_id=equipo_con_dirigente_prestado.id)

        self.assertIsNone(obtener_equipo_simulado(request))


class DashboardConEquipoSimuladoTest(TestCase):
    def test_dashboard_trata_al_organizador_demo_como_dirigente_del_equipo_elegido(self):
        usuario = User.objects.create_user("dashsim1", password="pass12345")
        complejo = crear_entorno_prueba(usuario)
        mi_equipo = Equipo.objects.filter(torneo__complejo=complejo).order_by('id').first()
        self.client.login(username="dashsim1", password="pass12345")
        session = self.client.session
        session['equipo_simulado_id'] = mi_equipo.id
        session.save()

        response = self.client.get("/dashboard/")

        self.assertEqual(response.context["mi_rol_principal"], "DIR")
        self.assertEqual(response.context["mi_equipo"], mi_equipo)

    def test_sin_equipo_simulado_el_organizador_demo_sigue_viendo_su_propio_panel_org(self):
        usuario = User.objects.create_user("dashsim2", password="pass12345")
        crear_entorno_prueba(usuario)
        self.client.login(username="dashsim2", password="pass12345")

        response = self.client.get("/dashboard/")

        self.assertEqual(response.context["mi_rol_principal"], "ORG")


class GestionarJugadoresConEquipoSimuladoTest(TestCase):
    def setUp(self):
        self.usuario = User.objects.create_user("fichsim1", password="pass12345")
        self.complejo = crear_entorno_prueba(self.usuario)
        self.mi_equipo = Equipo.objects.filter(torneo__complejo=self.complejo).order_by('id').first()
        self.client.login(username="fichsim1", password="pass12345")
        session = self.client.session
        session['equipo_simulado_id'] = self.mi_equipo.id
        session.save()

    def test_sin_parametro_equipo_en_la_url_usa_el_equipo_simulado_por_defecto(self):
        response = self.client.get("/jugadores/")

        self.assertEqual(response.context["equipo_obj"], self.mi_equipo)
        self.assertTrue(response.context["es_dirigente"])

    def test_puede_fichar_un_jugador_nuevo_en_el_equipo_simulado(self):
        jugadores_antes = self.mi_equipo.jugadores.count()

        response = self.client.post("/jugadores/", {
            "equipo": self.mi_equipo.id,
            "autoriza_datos": "on", "nombres": "Jugador De Prueba Fichado",
            "dorsal": "88",
            "cedula": "1700000001",
        })

        self.assertEqual(response.status_code, 302)
        self.assertEqual(self.mi_equipo.jugadores.count(), jugadores_antes + 1)

    def test_solo_ve_el_equipo_simulado_aunque_pida_otro_equipo_demo(self):
        # Simulando a un dirigente se ve SOLO ese equipo; para probar otro hay
        # que salir y elegirlo en "Dirigente de Equipo".
        otro_equipo = Equipo.objects.filter(torneo__complejo=self.complejo).exclude(id=self.mi_equipo.id).first()

        response = self.client.get(f"/jugadores/?equipo={otro_equipo.id}")

        self.assertEqual(response.context["equipo_obj"], self.mi_equipo)
        self.assertEqual(list(response.context["equipos_activos"]), [self.mi_equipo])


class MisFinanzasEquipoConEquipoSimuladoTest(TestCase):
    def setUp(self):
        self.usuario = User.objects.create_user("finsim1", password="pass12345")
        self.complejo = crear_entorno_prueba(self.usuario)
        # El equipo simulado NO es el de menor PK, para que el test detecte
        # si la vista sigue cayendo de vuelta a mis_equipos.first().
        self.mi_equipo = Equipo.objects.filter(torneo__complejo=self.complejo).order_by('id').last()
        self.client.login(username="finsim1", password="pass12345")
        session = self.client.session
        session['equipo_simulado_id'] = self.mi_equipo.id
        session.save()

    def test_sin_parametro_equipo_en_la_url_usa_el_equipo_simulado_por_defecto(self):
        response = self.client.get("/mis-finanzas-equipo/")

        self.assertEqual(response.context["equipo"], self.mi_equipo)


class RolNavEfectivoContextProcessorTest(TestCase):
    def test_usuario_normal_sin_simulacion_tiene_el_mismo_rol_de_siempre(self):
        plan = PlanSuscripcion.objects.create(nombre="Plan Nav", precio_mensual=Decimal("10.00"))
        organizador = User.objects.create_user("navctx1", password="pass12345")
        ComplejoDeportivo.objects.create(
            nombre="Cancha Nav", slug="cancha-nav", organizador=organizador, plan=plan,
        )
        self.client.login(username="navctx1", password="pass12345")

        response = self.client.get("/dashboard/")

        self.assertEqual(response.context["rol_nav_efectivo"], "ORG")
        self.assertContains(response, "Gestor Administrativo")

    def test_usuario_de_prueba_con_equipo_simulado_activo_ve_el_panel_real_de_dirigente(self):
        usuario = User.objects.create_user("navctx2", password="pass12345")
        complejo = crear_entorno_prueba(usuario)
        mi_equipo = Equipo.objects.filter(torneo__complejo=complejo).first()
        self.client.login(username="navctx2", password="pass12345")
        session = self.client.session
        session['equipo_simulado_id'] = mi_equipo.id
        session.save()

        response = self.client.get("/dashboard/")

        self.assertEqual(response.context["rol_nav_efectivo"], "DIR")
        self.assertContains(response, 'href="/jugadores/"')
        self.assertContains(response, 'href="/mis-finanzas-equipo/"')
        self.assertNotContains(response, "Gestor Administrativo")
        self.assertNotContains(response, 'href="/equipos/"')

    def test_usuario_sin_fila_perfil_no_rompe_el_context_processor(self):
        # Antes vivía en templates (silent_variable_failure la tapaba); ahora
        # que corre en un context processor, un RelatedObjectDoesNotExist sin
        # capturar tumbaría CADA página con un 500 para este usuario.
        usuario = User.objects.create_user("navctx3", password="pass12345")
        usuario.perfil.delete()
        self.client.login(username="navctx3", password="pass12345")

        response = self.client.get("/dashboard/")

        self.assertEqual(response.status_code, 200)
        self.assertEqual(response.context["rol_nav_efectivo"], "FAN")


class ActivarYSalirModoDirigenteTest(TestCase):
    def setUp(self):
        self.usuario = User.objects.create_user("activar1", password="pass12345")
        self.complejo = crear_entorno_prueba(self.usuario)
        self.mi_equipo = Equipo.objects.filter(torneo__complejo=self.complejo).order_by('id').first()
        self.client.login(username="activar1", password="pass12345")

    def test_activar_redirige_al_dashboard_y_este_muestra_el_panel_real_de_dirigente(self):
        response = self.client.post(f"/prueba/dirigente/activar/{self.mi_equipo.id}/", follow=True)

        self.assertRedirects(response, "/dashboard/")
        self.assertEqual(response.context["mi_rol_principal"], "DIR")
        self.assertEqual(response.context["mi_equipo"], self.mi_equipo)

    def test_no_puede_activar_un_equipo_que_no_es_suyo(self):
        otro_usuario = User.objects.create_user("activar2", password="pass12345")
        otro_complejo = crear_entorno_prueba(otro_usuario)
        equipo_ajeno = Equipo.objects.filter(torneo__complejo=otro_complejo).first()

        response = self.client.post(f"/prueba/dirigente/activar/{equipo_ajeno.id}/")

        self.assertEqual(response.status_code, 404)

    def test_un_usuario_sin_rol_de_prueba_no_puede_activar_nada(self):
        self.client.logout()
        User.objects.create_user("activar3", password="pass12345")
        self.client.login(username="activar3", password="pass12345")

        response = self.client.post(f"/prueba/dirigente/activar/{self.mi_equipo.id}/")

        self.assertNotEqual(response.status_code, 200)

    def test_salir_del_modo_dirigente_vuelve_a_la_vista_de_organizador(self):
        self.client.post(f"/prueba/dirigente/activar/{self.mi_equipo.id}/")

        response = self.client.post("/prueba/dirigente/salir/", follow=True)

        self.assertEqual(response.context["mi_rol_principal"], "ORG")

    def test_el_banner_de_modo_prueba_muestra_el_boton_salir_solo_si_esta_activo(self):
        response_antes = self.client.get("/dashboard/")
        self.assertNotContains(response_antes, "Salir del modo Dirigente")

        self.client.post(f"/prueba/dirigente/activar/{self.mi_equipo.id}/")
        response_activo = self.client.get("/dashboard/")

        self.assertContains(response_activo, "Salir del modo Dirigente")


class SelectorDirigenteRediseniadoTest(TestCase):
    def test_cada_tarjeta_de_equipo_tiene_boton_para_entrar_como_dirigente(self):
        usuario = User.objects.create_user("selector1", password="pass12345")
        complejo = crear_entorno_prueba(usuario)
        un_equipo = Equipo.objects.filter(torneo__complejo=complejo).first()
        self.client.login(username="selector1", password="pass12345")

        response = self.client.get("/prueba/dirigente/")

        self.assertContains(response, un_equipo.nombre)
        self.assertContains(response, f'action="/prueba/dirigente/activar/{un_equipo.id}/"')
        self.assertContains(response, "Entrar como Dirigente")


class ModoDirigenteSimuladoFlujoCompletoTest(TestCase):
    def setUp(self):
        self.usuario = User.objects.create_user("flujo1", password="pass12345")
        self.complejo_demo = crear_entorno_prueba(self.usuario)
        self.mi_equipo = Equipo.objects.filter(torneo__complejo=self.complejo_demo).order_by('id').first()
        self.client.login(username="flujo1", password="pass12345")

    def test_flujo_completo_activar_fichar_y_salir(self):
        # 1. Activa el modo Dirigente para su primer equipo demo.
        self.client.post(f"/prueba/dirigente/activar/{self.mi_equipo.id}/")

        # 2. El dashboard real ya lo trata como Dirigente de ese equipo.
        dash = self.client.get("/dashboard/")
        self.assertEqual(dash.context["mi_rol_principal"], "DIR")

        # 2b. El tile de Finanzas también respeta el equipo simulado.
        finanzas = self.client.get("/mis-finanzas-equipo/")
        self.assertEqual(finanzas.context["equipo"], self.mi_equipo)

        # 3. Ficha un jugador nuevo desde la pantalla real de Dirigente.
        jugadores_antes = self.mi_equipo.jugadores.count()
        ficha = self.client.post("/jugadores/", {
            "equipo": self.mi_equipo.id,
            "autoriza_datos": "on", "nombres": "Jugador Fichado En Flujo",
            "dorsal": "91",
            "cedula": "1710000090",
        })
        self.assertEqual(ficha.status_code, 302)
        self.assertEqual(self.mi_equipo.jugadores.count(), jugadores_antes + 1)

        # 4. Sale del modo Dirigente y vuelve a ver su panel de Organizador.
        self.client.post("/prueba/dirigente/salir/")
        dash_final = self.client.get("/dashboard/")
        self.assertEqual(dash_final.context["mi_rol_principal"], "ORG")

    def test_revocar_el_rol_de_prueba_con_el_modo_activo_no_rompe_el_dashboard(self):
        self.client.post(f"/prueba/dirigente/activar/{self.mi_equipo.id}/")

        eliminar_entorno_prueba(self.usuario)

        response = self.client.get("/dashboard/")

        self.assertEqual(response.status_code, 200)
        self.assertEqual(response.context["mi_rol_principal"], "FAN")

    def test_las_urls_de_las_vistas_paralelas_eliminadas_ya_no_existen(self):
        from django.urls import NoReverseMatch, reverse
        with self.assertRaises(NoReverseMatch):
            reverse('prueba_ver_como_dirigente', args=[self.mi_equipo.id])


class DashboardGestorAdministrativoAgrupadoTest(TestCase):
    def test_el_gestor_administrativo_esta_agrupado_en_tres_bloques(self):
        plan = PlanSuscripcion.objects.create(nombre="Plan Grupos", precio_mensual=Decimal("10.00"))
        organizador = User.objects.create_user("grupos1", password="pass12345")
        ComplejoDeportivo.objects.create(
            nombre="Cancha Grupos", slug="cancha-grupos", organizador=organizador, plan=plan,
        )
        self.client.login(username="grupos1", password="pass12345")

        response = self.client.get("/dashboard/")

        self.assertContains(response, "Competición")
        self.assertContains(response, "Fichajes y Cobros")
        self.assertContains(response, "Cancha y Sistema")
        for path in ['/configuracion/', '/torneos/', '/equipos/', '/programar/',
                     '/jugadores/', '/admin_jugadores/', '/finanzas/',
                     '/finanzas/caja-diaria/', '/medios/', '/admin_usuarios/']:
            self.assertContains(response, f'href="{path}"')


class NavSuperAdminAgrupadaTest(TestCase):
    def test_el_menu_superadmin_agrupa_canchas_planes_y_roles_en_un_dropdown(self):
        User.objects.create_superuser("navgrupo1", password="pass12345")
        self.client.login(username="navgrupo1", password="pass12345")

        response = self.client.get("/nexus-admin/")

        self.assertContains(response, "Panel SaaS")
        self.assertContains(response, 'href="/nexus-admin/canchas/"')
        self.assertContains(response, 'href="/nexus-admin/planes/"')
        self.assertContains(response, 'href="/nexus-admin/pruebas/"')
        self.assertContains(response, 'href="/nexus-admin/"')


class RegistrarEquipoAsignaDirigenteDelComplejoTest(TestCase):
    """El bug original: crear un equipo no pedía ningún dirigente (el
    formulario no tenía ese campo) y el guardado reventaba con
    IntegrityError. El fix agrega el campo, pero restringido SIEMPRE a
    usuarios que ya pertenecen a la cancha del organizador — nunca a
    cualquier usuario del sistema, que es compartido entre varias canchas."""

    def setUp(self):
        self.plan = PlanSuscripcion.objects.create(nombre="Plan Equipos", precio_mensual=Decimal("10.00"))
        self.organizador = User.objects.create_user("org_equipos", password="pass12345")
        self.complejo = ComplejoDeportivo.objects.create(
            nombre="Cancha Equipos", slug="cancha-equipos", organizador=self.organizador, plan=self.plan,
        )
        self.torneo = Torneo.objects.create(complejo=self.complejo, nombre="Torneo Equipos", organizador=self.organizador, activo=True)

        self.usuario_de_mi_cancha = User.objects.create_user("usuario_propio", password="pass12345")
        RolComplejo.objects.create(usuario=self.usuario_de_mi_cancha, complejo=self.complejo, rol="FAN")

        self.otro_organizador = User.objects.create_user("org_ajeno", password="pass12345")
        self.otro_complejo = ComplejoDeportivo.objects.create(
            nombre="Cancha Ajena", slug="cancha-ajena", organizador=self.otro_organizador, plan=self.plan,
        )
        self.usuario_de_otra_cancha = User.objects.create_user("usuario_ajeno", password="pass12345")
        RolComplejo.objects.create(usuario=self.usuario_de_otra_cancha, complejo=self.otro_complejo, rol="FAN")

        self.client.login(username="org_equipos", password="pass12345")

    def test_crear_equipo_sin_dirigente_no_revienta_y_pide_elegir_uno(self):
        response = self.client.post("/equipos/", {
            "torneo": self.torneo.id, "nombre": "Equipo Sin Dirigente", "estado_inscripcion": "APROBADO",
        })

        self.assertEqual(response.status_code, 200)
        self.assertFalse(Equipo.objects.filter(nombre="Equipo Sin Dirigente").exists())
        self.assertIn("dirigente", response.context["form"].errors)

    def test_puede_asignar_como_dirigente_a_un_usuario_que_ya_pertenece_a_su_cancha(self):
        response = self.client.post("/equipos/", {
            "torneo": self.torneo.id, "nombre": "Equipo Propio", "estado_inscripcion": "APROBADO",
            "dirigente": self.usuario_de_mi_cancha.id,
        })

        self.assertEqual(response.status_code, 302)
        equipo = Equipo.objects.get(nombre="Equipo Propio")
        self.assertEqual(equipo.dirigente, self.usuario_de_mi_cancha)
        # Ya tenía un RolComplejo (FAN) en esta cancha desde el setUp; el
        # get_or_create no lo "sube" a DIR si ya existía — solo lo crea
        # si no existía. Confirmamos que sigue ahí (idempotente).
        self.assertTrue(RolComplejo.objects.filter(usuario=self.usuario_de_mi_cancha, complejo=self.complejo).exists())

    def test_el_organizador_puede_asignarse_a_si_mismo_como_dirigente(self):
        response = self.client.post("/equipos/", {
            "torneo": self.torneo.id, "nombre": "Equipo Del Dueno", "estado_inscripcion": "APROBADO",
            "dirigente": self.organizador.id,
        })

        self.assertEqual(response.status_code, 302)
        self.assertEqual(Equipo.objects.get(nombre="Equipo Del Dueno").dirigente, self.organizador)

    def test_no_puede_asignar_como_dirigente_a_un_usuario_de_otra_cancha(self):
        response = self.client.post("/equipos/", {
            "torneo": self.torneo.id, "nombre": "Equipo Intruso", "estado_inscripcion": "APROBADO",
            "dirigente": self.usuario_de_otra_cancha.id,
        })

        self.assertEqual(response.status_code, 200)
        self.assertFalse(Equipo.objects.filter(nombre="Equipo Intruso").exists())
        self.assertIn("dirigente", response.context["form"].errors)

    def test_el_selector_de_dirigente_solo_lista_usuarios_de_mi_cancha(self):
        response = self.client.get("/equipos/")

        opciones = list(response.context["form"].fields["dirigente"].queryset)
        self.assertIn(self.usuario_de_mi_cancha, opciones)
        self.assertIn(self.organizador, opciones)
        self.assertNotIn(self.usuario_de_otra_cancha, opciones)

    def test_editar_equipo_tambien_restringe_el_selector_a_mi_cancha(self):
        equipo = Equipo.objects.create(
            torneo=self.torneo, dirigente=self.usuario_de_mi_cancha, nombre="Equipo Editable", estado_inscripcion="APROBADO",
        )

        response = self.client.get(f"/equipos/editar/{equipo.id}/")

        opciones = list(response.context["form"].fields["dirigente"].queryset)
        self.assertIn(self.usuario_de_mi_cancha, opciones)
        self.assertNotIn(self.usuario_de_otra_cancha, opciones)

    def test_editar_equipo_no_permite_reasignar_a_un_dirigente_de_otra_cancha(self):
        equipo = Equipo.objects.create(
            torneo=self.torneo, dirigente=self.usuario_de_mi_cancha, nombre="Equipo Editable 2", estado_inscripcion="APROBADO",
        )

        response = self.client.post(f"/equipos/editar/{equipo.id}/", {
            "torneo": self.torneo.id, "nombre": "Equipo Editable 2", "estado_inscripcion": "APROBADO",
            "dirigente": self.usuario_de_otra_cancha.id,
        })

        self.assertEqual(response.status_code, 200)
        equipo.refresh_from_db()
        self.assertEqual(equipo.dirigente, self.usuario_de_mi_cancha)

    def test_no_puede_inscribir_un_equipo_en_un_torneo_de_otra_cancha(self):
        torneo_ajeno = Torneo.objects.create(complejo=self.otro_complejo, nombre="Torneo Ajeno", organizador=self.otro_organizador, activo=True)

        response = self.client.post("/equipos/", {
            "torneo": torneo_ajeno.id, "nombre": "Equipo Colado", "estado_inscripcion": "APROBADO",
            "dirigente": self.usuario_de_mi_cancha.id,
        })

        self.assertEqual(response.status_code, 200)
        self.assertFalse(Equipo.objects.filter(nombre="Equipo Colado").exists())
        self.assertIn("torneo", response.context["form"].errors)


class DirigenteNoVeJugadoresDeOtroEquipoTest(TestCase):
    """Al fichar/ver jugadores, un Dirigente solo debe ver su propio
    equipo — nunca el de otro equipo, ni siquiera pasando su ID por la
    URL. Las tablas de estadísticas/goleadores/sanciones sí son
    intencionalmente visibles para todos (torneo completo), pero fichar
    jugadores es un dato privado de cada equipo."""

    def setUp(self):
        plan = PlanSuscripcion.objects.create(nombre="Plan Aislamiento", precio_mensual=Decimal("10.00"))
        organizador = User.objects.create_user("org_aislamiento", password="pass12345")
        complejo = ComplejoDeportivo.objects.create(
            nombre="Cancha Aislamiento", slug="cancha-aislamiento", organizador=organizador, plan=plan,
        )
        torneo = Torneo.objects.create(complejo=complejo, nombre="Torneo Aislamiento", organizador=organizador, activo=True)

        self.dirigente_a = User.objects.create_user("dirigente_a", password="pass12345")
        self.equipo_a = Equipo.objects.create(torneo=torneo, dirigente=self.dirigente_a, nombre="Equipo A", estado_inscripcion="APROBADO")
        Jugador.objects.create(equipo=self.equipo_a, nombres="Jugador De A", dorsal=1, cedula="1710000201")

        self.dirigente_b = User.objects.create_user("dirigente_b", password="pass12345")
        self.equipo_b = Equipo.objects.create(torneo=torneo, dirigente=self.dirigente_b, nombre="Equipo B", estado_inscripcion="APROBADO")
        Jugador.objects.create(equipo=self.equipo_b, nombres="Jugador De B", dorsal=1, cedula="1710000202")

        self.client.login(username="dirigente_a", password="pass12345")

    def test_ve_su_propio_plantel_por_defecto(self):
        response = self.client.get("/jugadores/")

        self.assertEqual(response.context["equipo_obj"], self.equipo_a)
        nombres = [j.nombres for j in response.context["jugadores"]]
        self.assertIn("Jugador De A", nombres)
        self.assertNotIn("Jugador De B", nombres)

    def test_no_puede_ver_el_plantel_de_otro_equipo_pasando_su_id_por_la_url(self):
        response = self.client.get(f"/jugadores/?equipo={self.equipo_b.id}")

        # Se ignora el intento y cae de vuelta a su propio equipo — nunca
        # muestra el plantel ajeno.
        self.assertNotEqual(response.context["equipo_obj"], self.equipo_b)
        nombres = [j.nombres for j in response.context["jugadores"]]
        self.assertNotIn("Jugador De B", nombres)


class MultiplesUsuariosSimultaneosTest(TestCase):
    """Varios usuarios (de cualquier rol) deben poder tener sesión activa
    AL MISMO TIEMPO sin pisarse entre sí — cada Client() de este test
    simula un navegador/usuario real e independiente, con su propia
    cookie de sesión. Se entrelazan sus acciones a propósito (A, luego B,
    luego A de nuevo) para detectar cualquier estado compartido por
    accidente entre requests de usuarios distintos."""

    def setUp(self):
        self.plan = PlanSuscripcion.objects.create(nombre="Plan Multi", precio_mensual=Decimal("10.00"))

        self.super_user = User.objects.create_superuser("multi_super", password="pass12345")

        self.org_a = User.objects.create_user("multi_org_a", password="pass12345")
        self.complejo_a = ComplejoDeportivo.objects.create(nombre="Cancha Multi A", slug="cancha-multi-a", organizador=self.org_a, plan=self.plan, activo=True)
        self.torneo_a = Torneo.objects.create(complejo=self.complejo_a, nombre="Torneo Multi A", organizador=self.org_a, activo=True)
        self.dirigente_a = User.objects.create_user("multi_dir_a", password="pass12345")
        RolComplejo.objects.create(usuario=self.dirigente_a, complejo=self.complejo_a, rol="DIR")
        self.equipo_a = Equipo.objects.create(torneo=self.torneo_a, dirigente=self.dirigente_a, nombre="Equipo Multi A", estado_inscripcion="APROBADO", cupos_pagados=10)

        self.org_b = User.objects.create_user("multi_org_b", password="pass12345")
        self.complejo_b = ComplejoDeportivo.objects.create(nombre="Cancha Multi B", slug="cancha-multi-b", organizador=self.org_b, plan=self.plan, activo=True)
        self.torneo_b = Torneo.objects.create(complejo=self.complejo_b, nombre="Torneo Multi B", organizador=self.org_b, activo=True)
        self.dirigente_b = User.objects.create_user("multi_dir_b", password="pass12345")
        RolComplejo.objects.create(usuario=self.dirigente_b, complejo=self.complejo_b, rol="DIR")
        self.equipo_b = Equipo.objects.create(torneo=self.torneo_b, dirigente=self.dirigente_b, nombre="Equipo Multi B", estado_inscripcion="APROBADO", cupos_pagados=10)

        self.usuario_prueba = User.objects.create_user("multi_prueba", password="pass12345")

        # Cinco "navegadores" independientes, cada uno con su propia cookie.
        self.c_super = Client()
        self.c_org_a = Client()
        self.c_dir_a = Client()
        self.c_org_b = Client()
        self.c_dir_b = Client()
        self.c_prueba = Client()

        self.assertTrue(self.c_super.login(username="multi_super", password="pass12345"))
        self.assertTrue(self.c_org_a.login(username="multi_org_a", password="pass12345"))
        self.assertTrue(self.c_dir_a.login(username="multi_dir_a", password="pass12345"))
        self.assertTrue(self.c_org_b.login(username="multi_org_b", password="pass12345"))
        self.assertTrue(self.c_dir_b.login(username="multi_dir_b", password="pass12345"))
        self.assertTrue(self.c_prueba.login(username="multi_prueba", password="pass12345"))

    def test_cada_organizador_ve_solo_su_propia_cancha_aunque_esten_todos_conectados(self):
        # A y B consultan su dashboard entrelazado, no en bloques separados.
        resp_a1 = self.c_org_a.get("/dashboard/")
        resp_b1 = self.c_org_b.get("/dashboard/")
        resp_a2 = self.c_org_a.get("/equipos/")
        resp_b2 = self.c_org_b.get("/equipos/")

        self.assertEqual(resp_a1.context["mi_complejo"], self.complejo_a)
        self.assertEqual(resp_b1.context["mi_complejo"], self.complejo_b)

        nombres_a = [e.nombre for e in resp_a2.context["equipos"]]
        nombres_b = [e.nombre for e in resp_b2.context["equipos"]]
        self.assertIn("Equipo Multi A", nombres_a)
        self.assertNotIn("Equipo Multi B", nombres_a)
        self.assertIn("Equipo Multi B", nombres_b)
        self.assertNotIn("Equipo Multi A", nombres_b)

    def test_cada_dirigente_ficha_en_su_propio_equipo_de_forma_entrelazada(self):
        # Dirigente A ficha un jugador...
        r1 = self.c_dir_a.post("/jugadores/", {
            "equipo": self.equipo_a.id, "autoriza_datos": "on", "nombres": "Jugador Multi Uno", "dorsal": "1", "cedula": "1710000306",
        })
        # ...luego Dirigente B ficha el suyo, en medio...
        r2 = self.c_dir_b.post("/jugadores/", {
            "equipo": self.equipo_b.id, "autoriza_datos": "on", "nombres": "Jugador Multi Dos", "dorsal": "1", "cedula": "1710000314",
        })
        # ...y A vuelve a fichar otro más.
        r3 = self.c_dir_a.post("/jugadores/", {
            "equipo": self.equipo_a.id, "autoriza_datos": "on", "nombres": "Jugador Multi Tres", "dorsal": "2", "cedula": "1710000322",
        })

        self.assertEqual(r1.status_code, 302)
        self.assertEqual(r2.status_code, 302)
        self.assertEqual(r3.status_code, 302)

        self.assertEqual(self.equipo_a.jugadores.count(), 2)
        self.assertEqual(self.equipo_b.jugadores.count(), 1)
        self.assertEqual(set(self.equipo_a.jugadores.values_list("nombres", flat=True)), {"Jugador Multi Uno", "Jugador Multi Tres"})
        self.assertEqual(set(self.equipo_b.jugadores.values_list("nombres", flat=True)), {"Jugador Multi Dos"})

        # Cada dirigente, al recargar su propia pantalla, sigue viendo
        # únicamente su equipo — el entrelazado no contaminó su sesión.
        vista_a = self.c_dir_a.get("/jugadores/")
        vista_b = self.c_dir_b.get("/jugadores/")
        self.assertEqual(vista_a.context["equipo_obj"], self.equipo_a)
        self.assertEqual(vista_b.context["equipo_obj"], self.equipo_b)

    def test_superadmin_y_organizadores_no_se_interfieren_entre_si(self):
        resp_super = self.c_super.get("/nexus-admin/")
        resp_a = self.c_org_a.get("/dashboard/")
        resp_super2 = self.c_super.get("/nexus-admin/canchas/")
        resp_b = self.c_org_b.get("/dashboard/")

        canchas_ids = [c.id for c in resp_super2.context["canchas"]]
        self.assertIn(self.complejo_a.id, canchas_ids)
        self.assertIn(self.complejo_b.id, canchas_ids)
        self.assertEqual(resp_a.context["mi_complejo"], self.complejo_a)
        self.assertEqual(resp_b.context["mi_complejo"], self.complejo_b)
        self.assertEqual(resp_super.status_code, 200)

    def test_usuario_de_prueba_activa_su_modo_dirigente_sin_afectar_a_los_demas(self):
        complejo_demo = crear_entorno_prueba(self.usuario_prueba)
        equipo_demo = Equipo.objects.filter(torneo__complejo=complejo_demo).first()

        # El resto de usuarios ya estaba conectado ANTES de que se creara
        # el entorno de prueba; siguen funcionando bien después.
        self.c_org_a.get("/dashboard/")
        self.c_prueba.post(f"/prueba/dirigente/activar/{equipo_demo.id}/")
        resp_dir_a = self.c_dir_a.get("/jugadores/")
        resp_prueba = self.c_prueba.get("/dashboard/")
        resp_org_b = self.c_org_b.get("/equipos/")

        self.assertEqual(resp_prueba.context["mi_rol_principal"], "DIR")
        self.assertEqual(resp_prueba.context["mi_equipo"], equipo_demo)
        self.assertEqual(resp_dir_a.context["equipo_obj"], self.equipo_a)
        nombres_b = [e.nombre for e in resp_org_b.context["equipos"]]
        self.assertIn("Equipo Multi B", nombres_b)
        self.assertNotIn("Equipo Multi A", nombres_b)


class AsignarDirigenteActualizaSuRolAunqueYaTuvieraOtroTest(TestCase):
    """Bug real encontrado en vivo: si a un usuario que YA tenía otro rol
    (ej. FAN) en la cancha se le asignaba como Dirigente de un equipo,
    RolComplejo.objects.get_or_create() no actualizaba su rol (solo aplica
    `defaults` al crear, nunca si la fila ya existe) — así que
    obtener_rol_principal() seguía devolviendo su rol viejo, y esa persona
    quedaba sin poder usar /jugadores/ como Dirigente. El fix cambia
    get_or_create por update_or_create en los puntos donde se asigna un
    Dirigente."""

    def setUp(self):
        self.plan = PlanSuscripcion.objects.create(nombre="Plan Rol Upgrade", precio_mensual=Decimal("10.00"))
        self.organizador = User.objects.create_user("org_rol_upgrade", password="pass12345")
        self.complejo = ComplejoDeportivo.objects.create(
            nombre="Cancha Rol Upgrade", slug="cancha-rol-upgrade", organizador=self.organizador, plan=self.plan, activo=True,
        )
        self.torneo = Torneo.objects.create(complejo=self.complejo, nombre="Torneo Rol Upgrade", organizador=self.organizador, activo=True)

        self.candidato = User.objects.create_user("candidato_rol_upgrade", password="pass12345")
        RolComplejo.objects.create(usuario=self.candidato, complejo=self.complejo, rol="FAN")

        self.client.login(username="org_rol_upgrade", password="pass12345")

    def test_asignar_como_dirigente_a_un_fan_existente_lo_sube_a_rol_dir(self):
        response = self.client.post("/equipos/", {
            "torneo": self.torneo.id, "nombre": "Equipo Rol Upgrade", "estado_inscripcion": "APROBADO",
            "dirigente": self.candidato.id,
        })

        self.assertEqual(response.status_code, 302)
        rc = RolComplejo.objects.get(usuario=self.candidato, complejo=self.complejo)
        self.assertEqual(rc.rol, "DIR")

    def test_el_ex_fan_ahora_dirigente_puede_usar_la_pantalla_real_de_fichaje(self):
        self.client.post("/equipos/", {
            "torneo": self.torneo.id, "nombre": "Equipo Rol Upgrade 2", "estado_inscripcion": "APROBADO",
            "dirigente": self.candidato.id,
        })

        self.client.logout()
        self.client.login(username="candidato_rol_upgrade", password="pass12345")
        response = self.client.get("/jugadores/")

        self.assertEqual(response.status_code, 200)
        equipo = Equipo.objects.get(nombre="Equipo Rol Upgrade 2")
        self.assertEqual(response.context["equipo_obj"], equipo)


class GoogleLoginCallbackTest(TestCase):
    def test_get_no_inicia_sesion_solo_redirige_al_login(self):
        response = self.client.get("/auth/google/callback/")

        self.assertEqual(response.status_code, 302)
        self.assertFalse("_auth_user_id" in self.client.session)

    def test_post_sin_credential_muestra_error_y_no_revienta(self):
        response = self.client.post("/auth/google/callback/", follow=True)

        self.assertEqual(response.status_code, 200)
        self.assertFalse("_auth_user_id" in self.client.session)

    @patch("core.views.verificar_token_google")
    def test_token_invalido_no_inicia_sesion(self, mock_verificar):
        from core.services.google_auth import GoogleTokenInvalido
        mock_verificar.side_effect = GoogleTokenInvalido("token vencido")

        response = self.client.post("/auth/google/callback/", {"credential": "token-falso"}, follow=True)

        self.assertFalse("_auth_user_id" in self.client.session)
        mensajes = [str(m) for m in response.context["messages"]]
        self.assertTrue(any("token vencido" in m for m in mensajes))

    @patch("core.views.verificar_token_google")
    def test_token_valido_crea_cuenta_nueva_y_la_deja_logueada(self, mock_verificar):
        mock_verificar.return_value = {
            "email": "nuevo.jugador@example.com", "email_verified": True,
            "given_name": "Nuevo", "family_name": "Jugador", "iss": "accounts.google.com",
        }

        response = self.client.post("/auth/google/callback/", {"credential": "token-valido"})

        self.assertEqual(response.status_code, 302)
        usuario = User.objects.get(email="nuevo.jugador@example.com")
        self.assertEqual(int(self.client.session["_auth_user_id"]), usuario.id)
        self.assertFalse(usuario.has_usable_password())

    @patch("core.views.verificar_token_google")
    def test_token_valido_de_un_correo_existente_inicia_sesion_en_esa_cuenta(self, mock_verificar):
        existente = User.objects.create_user("ya_registrado", email="ya.registrado@example.com", password="pass12345")
        mock_verificar.return_value = {
            "email": "ya.registrado@example.com", "email_verified": True,
            "given_name": "Ya", "family_name": "Registrado", "iss": "accounts.google.com",
        }

        response = self.client.post("/auth/google/callback/", {"credential": "token-valido"})

        self.assertEqual(response.status_code, 302)
        self.assertEqual(int(self.client.session["_auth_user_id"]), existente.id)
        self.assertEqual(User.objects.filter(email="ya.registrado@example.com").count(), 1)


class VerificarTokenGoogleTest(TestCase):
    """Prueba el helper de verificación en sí (no la vista), con
    google.oauth2.id_token.verify_oauth2_token mockeado para no llamar a
    Google de verdad."""

    @override_settings(GOOGLE_CLIENT_ID="")
    def test_sin_google_client_id_configurado_rechaza_con_mensaje_claro(self):
        from core.services.google_auth import verificar_token_google, GoogleTokenInvalido
        with self.assertRaises(GoogleTokenInvalido):
            verificar_token_google("cualquier-token")

    @override_settings(GOOGLE_CLIENT_ID="mi-client-id")
    @patch("core.services.google_auth.id_token.verify_oauth2_token")
    def test_rechaza_un_emisor_que_no_es_google(self, mock_verify):
        from core.services.google_auth import verificar_token_google, GoogleTokenInvalido
        mock_verify.return_value = {"iss": "https://malicioso.example.com", "email_verified": True, "email": "a@b.com"}

        with self.assertRaises(GoogleTokenInvalido):
            verificar_token_google("token")

    @override_settings(GOOGLE_CLIENT_ID="mi-client-id")
    @patch("core.services.google_auth.id_token.verify_oauth2_token")
    def test_rechaza_un_correo_no_verificado(self, mock_verify):
        from core.services.google_auth import verificar_token_google, GoogleTokenInvalido
        mock_verify.return_value = {"iss": "accounts.google.com", "email_verified": False, "email": "a@b.com"}

        with self.assertRaises(GoogleTokenInvalido):
            verificar_token_google("token")


class RegistroVuelveALaInscripcionTest(TestCase):
    """Quien toca «Inscribir mi equipo» sin cuenta pasa por el login y el
    registro: al terminar debe volver a la inscripción de ese torneo."""
    destino = "/solicitar-inscripcion/7/"

    def datos(self, cedula="1702000009"):
        return {"username": cedula, "password1": "ClaveSegura123!", "password2": "ClaveSegura123!",
                "first_name": "Marco", "last_name": "Guamán", "email": f"{cedula}@example.com",
                "acepta_politica": "on", "inicio_registro": inicio_registro_valido()}

    def test_el_login_pasa_el_destino_al_enlace_de_registro(self):
        r = self.client.get("/login/", {"next": self.destino})
        self.assertContains(r, "/registro/?next=%2Fsolicitar-inscripcion%2F7%2F")

    def test_el_registro_pasa_el_destino_al_enlace_de_login(self):
        r = self.client.get("/registro/", {"next": self.destino})
        self.assertContains(r, "/login/?next=%2Fsolicitar-inscripcion%2F7%2F")

    def test_al_crear_la_cuenta_vuelve_a_la_inscripcion(self):
        r = self.client.post("/registro/?next=" + self.destino, self.datos())
        self.assertRedirects(r, self.destino, fetch_redirect_response=False)

    def test_el_destino_tambien_llega_por_el_formulario(self):
        datos = dict(self.datos("1703000008"), next=self.destino)
        r = self.client.post("/registro/", datos)
        self.assertRedirects(r, self.destino, fetch_redirect_response=False)

    def test_un_destino_externo_se_ignora(self):
        r = self.client.post("/registro/?next=https://otro-sitio.com/", self.datos("1704000007"))
        self.assertRedirects(r, "/dashboard/", fetch_redirect_response=False)

    def test_sin_destino_sigue_yendo_al_panel(self):
        r = self.client.post("/registro/", self.datos("1710034065"))
        self.assertRedirects(r, "/dashboard/", fetch_redirect_response=False)

    @patch("core.views.verificar_token_google")
    def test_con_google_tambien_vuelve_a_la_inscripcion(self, mock_verificar):
        mock_verificar.return_value = {
            "email": "marco.google@example.com", "email_verified": True,
            "given_name": "Marco", "family_name": "Guamán", "iss": "accounts.google.com",
        }
        r = self.client.post("/auth/google/callback/", {"credential": "token-valido", "next": self.destino})
        self.assertRedirects(r, self.destino, fetch_redirect_response=False)


class DirigenteEscribeAlOrganizadorTest(TestCase):
    """En su panel, el dirigente tiene un botón para escribir por WhatsApp
    al organizador de la cancha donde juega su equipo."""

    def setUp(self):
        self.org = User.objects.create_user("org_wsp", password="pass12345")
        self.cancha = ComplejoDeportivo.objects.create(nombre="Cancha El Ejido", slug="el-ejido-wsp",
                                                       organizador=self.org, activo=True, telefono_contacto="0987 654-321")
        self.torneo = Torneo.objects.create(complejo=self.cancha, nombre="Copa Ejido 2026", organizador=self.org)
        self.dir = User.objects.create_user("dir_wsp", password="pass12345", first_name="Marco")
        RolComplejo.objects.create(usuario=self.dir, complejo=self.cancha, rol="DIR")
        self.equipo = Equipo.objects.create(torneo=self.torneo, dirigente=self.dir, nombre="Deportivo Chillos",
                                            estado_inscripcion="APROBADO")
        self.client.login(username="dir_wsp", password="pass12345")

    def test_el_panel_tiene_el_whatsapp_del_organizador(self):
        r = self.client.get("/dashboard/")
        self.assertContains(r, "https://wa.me/593987654321?text=")
        self.assertContains(r, "Deportivo%20Chillos")

    def test_sin_telefono_de_la_cancha_usa_el_del_organizador(self):
        self.cancha.telefono_contacto = ""
        self.cancha.save()
        perfil, _ = Perfil.objects.get_or_create(usuario=self.org)
        perfil.telefono = "+593 99 111 2233"
        perfil.save()
        self.assertContains(self.client.get("/dashboard/"), "https://wa.me/593991112233?text=")

    def test_sin_ningun_numero_no_muestra_el_boton(self):
        self.cancha.telefono_contacto = ""
        self.cancha.save()
        self.assertNotContains(self.client.get("/dashboard/"), "wsp-organizador")

    def test_un_equipo_rechazado_no_da_contacto(self):
        self.equipo.estado_inscripcion = "RECHAZADO"
        self.equipo.save()
        self.assertNotContains(self.client.get("/dashboard/"), "wsp-organizador")


class SuspenderCanchaTest(TestCase):
    """El súper usuario suspende una cancha con un botón: desde ese momento
    nadie de esa cancha entra al sistema hasta que él la reactive."""

    def setUp(self):
        self.admin = User.objects.create_superuser("nexus_admin", password="pass12345")
        self.dueno = User.objects.create_user("dueno_vh", password="pass12345")
        self.cancha = ComplejoDeportivo.objects.create(
            nombre="Cancha Valle Hermoso", slug="valle-hermoso", organizador=self.dueno, activo=True,
            fecha_vencimiento=timezone.localdate() + timedelta(days=20))
        RolComplejo.objects.create(usuario=self.dueno, complejo=self.cancha, rol="ORG")
        self.torneo = Torneo.objects.create(complejo=self.cancha, nombre="Copa Valle", organizador=self.dueno)
        self.vocal = User.objects.create_user("vocal_vh", password="pass12345")
        RolComplejo.objects.create(usuario=self.vocal, complejo=self.cancha, rol="VOC")
        self.dirigente = User.objects.create_user("dir_vh", password="pass12345")
        RolComplejo.objects.create(usuario=self.dirigente, complejo=self.cancha, rol="DIR")
        Equipo.objects.create(torneo=self.torneo, dirigente=self.dirigente, nombre="Atlético Valle",
                              estado_inscripcion="APROBADO")

    def suspender(self):
        c = Client()
        c.login(username="nexus_admin", password="pass12345")
        return c.post(f"/nexus-admin/canchas/{self.cancha.id}/suspender/")

    def entra(self, usuario):
        c = Client()
        c.login(username=usuario, password="pass12345")
        return c.get("/dashboard/")

    def test_el_boton_suspende_la_cancha(self):
        r = self.suspender()
        self.assertEqual(r.status_code, 302)
        self.cancha.refresh_from_db()
        self.assertFalse(self.cancha.activo)
        self.assertIsNotNone(self.cancha.suspendida_desde)

    def test_solo_el_super_usuario_puede_suspender(self):
        c = Client()
        c.login(username="dueno_vh", password="pass12345")
        c.post(f"/nexus-admin/canchas/{self.cancha.id}/suspender/")
        self.cancha.refresh_from_db()
        self.assertTrue(self.cancha.activo)

    def test_suspendida_nadie_de_la_cancha_entra(self):
        self.suspender()
        for usuario in ("dueno_vh", "vocal_vh", "dir_vh"):
            r = self.entra(usuario)
            self.assertEqual(r.status_code, 403, usuario)
            self.assertContains(r, "suspendida", status_code=403)

    def test_la_sesion_abierta_tambien_queda_bloqueada(self):
        c = Client()
        c.login(username="vocal_vh", password="pass12345")
        self.assertEqual(c.get("/dashboard/").status_code, 200)
        self.suspender()
        self.assertEqual(c.get("/dashboard/").status_code, 403)
        self.assertEqual(c.get("/vocalia/app/").status_code, 403)

    def test_puede_cerrar_sesion_aunque_este_suspendida(self):
        self.suspender()
        c = Client()
        c.login(username="dueno_vh", password="pass12345")
        r = c.post("/logout/")
        self.assertEqual(r.status_code, 302)

    def test_quien_tambien_juega_en_otra_cancha_sigue_entrando(self):
        otro = User.objects.create_user("dueno_otra", password="pass12345")
        otra = ComplejoDeportivo.objects.create(nombre="Cancha Capelo", slug="capelo", organizador=otro, activo=True)
        RolComplejo.objects.create(usuario=self.dirigente, complejo=otra, rol="DIR")
        self.suspender()
        self.assertEqual(self.entra("dir_vh").status_code, 200)
        from core.views import es_vocal_o_admin, obtener_mi_complejo
        self.assertFalse(es_vocal_o_admin(self.vocal))
        self.assertIsNone(obtener_mi_complejo(self.dueno))

    def test_el_super_usuario_sigue_entrando(self):
        self.suspender()
        c = Client()
        c.login(username="nexus_admin", password="pass12345")
        self.assertEqual(c.get(f"/nexus-admin/canchas/editar/{self.cancha.id}/").status_code, 200)

    def test_un_pago_no_levanta_la_suspension_a_mano(self):
        self.suspender()
        c = Client()
        c.login(username="nexus_admin", password="pass12345")
        self.cancha.plan = PlanSuscripcion.objects.create(nombre="Plan VH", precio_mensual=Decimal("35.00"))
        self.cancha.save(update_fields=["plan"])
        c.post("/nexus-admin/pagos/", {"complejo": self.cancha.id, "monto": "35.00", "meses": 1,
                                       "fecha_pago": timezone.localdate().isoformat(), "metodo": "EFECTIVO"})
        self.cancha.refresh_from_db()
        self.assertFalse(self.cancha.activo)
        self.assertEqual(self.cancha.pagos_saas.count(), 1)

    def test_el_modo_soporte_tampoco_entra_a_una_cancha_suspendida(self):
        self.suspender()
        c = Client()
        c.login(username="nexus_admin", password="pass12345")
        c.post(f"/nexus-admin/soporte/entrar/{self.cancha.id}/")
        self.assertNotIn("complejo_soporte_id", c.session)

    def test_suspender_saca_al_soporte_que_ya_estaba_dentro(self):
        c = Client()
        c.login(username="nexus_admin", password="pass12345")
        c.post(f"/nexus-admin/soporte/entrar/{self.cancha.id}/")
        self.assertEqual(c.session.get("complejo_soporte_id"), self.cancha.id)
        self.suspender()
        r = c.get("/dashboard/")
        self.assertRedirects(r, f"/nexus-admin/canchas/editar/{self.cancha.id}/", fetch_redirect_response=False)
        self.assertNotIn("complejo_soporte_id", c.session)

    def test_reactivar_devuelve_el_acceso(self):
        self.suspender()
        c = Client()
        c.login(username="nexus_admin", password="pass12345")
        c.post(f"/nexus-admin/canchas/{self.cancha.id}/reactivar/")
        self.cancha.refresh_from_db()
        self.assertTrue(self.cancha.activo)
        self.assertIsNone(self.cancha.suspendida_desde)
        self.assertEqual(self.entra("dueno_vh").status_code, 200)

    def test_la_pantalla_muestra_la_fecha_de_corte_y_el_boton(self):
        c = Client()
        c.login(username="nexus_admin", password="pass12345")
        r = c.get(f"/nexus-admin/canchas/editar/{self.cancha.id}/")
        self.assertContains(r, f'value="{self.cancha.fecha_vencimiento.isoformat()}"')
        self.assertContains(r, f"/nexus-admin/canchas/{self.cancha.id}/suspender/")
        self.assertNotContains(r, 'name="activo"')

    def test_guardar_los_datos_no_cambia_el_estado(self):
        self.suspender()
        c = Client()
        c.login(username="nexus_admin", password="pass12345")
        r = c.post(f"/nexus-admin/canchas/editar/{self.cancha.id}/", {
            "nombre": "Cancha Valle Hermoso", "slug": "valle-hermoso", "organizador": self.dueno.id,
            "fecha_vencimiento": self.cancha.fecha_vencimiento.isoformat(), "telefono_contacto": "0990530243",
            "max_relampagos": 0})
        self.assertEqual(r.status_code, 302)
        self.cancha.refresh_from_db()
        self.assertFalse(self.cancha.activo)


def inicio_registro_valido(segundos_atras=60):
    """Marca de tiempo firmada como la que pone el formulario de registro."""
    import time
    from django.core import signing
    return signing.dumps(str(time.time() - segundos_atras), salt='registro')


def datos_registro(cedula, **extra):
    datos = {"username": cedula, "password1": "ClaveSegura123!", "password2": "ClaveSegura123!",
             "first_name": "Marco", "last_name": "Guamán", "email": f"{cedula}@example.com",
             "acepta_politica": "on", "inicio_registro": inicio_registro_valido()}
    datos.update(extra)
    return datos


class RegistroConsentimientoYAntiBotsTest(TestCase):
    def test_sin_aceptar_la_politica_no_se_crea_la_cuenta(self):
        datos = datos_registro("1702000009")
        del datos["acepta_politica"]
        r = self.client.post("/registro/", datos)
        self.assertEqual(r.status_code, 200)
        self.assertFalse(User.objects.filter(username="1702000009").exists())

    def test_al_registrarse_queda_la_prueba_del_consentimiento(self):
        from core.models import ConsentimientoDatos, VERSION_POLITICA
        self.client.post("/registro/", datos_registro("1702000009"))
        u = User.objects.get(username="1702000009")
        c = ConsentimientoDatos.objects.get(usuario=u)
        self.assertEqual(c.version, VERSION_POLITICA)
        self.assertEqual(c.medio, "REGISTRO")

    def test_el_campo_trampa_frena_a_los_bots(self):
        r = self.client.post("/registro/", datos_registro("1702000009", sitio_web="http://spam"))
        self.assertFalse(User.objects.filter(username="1702000009").exists())

    def test_un_envio_instantaneo_se_rechaza(self):
        self.client.post("/registro/", datos_registro("1702000009", inicio_registro=inicio_registro_valido(0)))
        self.assertFalse(User.objects.filter(username="1702000009").exists())

    @override_settings(NEXUS_LIMITES=True)
    def test_mas_de_cinco_cuentas_por_hora_desde_una_ip_se_frena(self):
        from django.core.cache import caches
        [m.clear() for m in caches.all()]
        cedulas = ["1702000009", "1703000008", "1704000007", "1710034065", "1701000000", "1705000006"]
        for ced in cedulas:
            c = Client()
            c.post("/registro/", datos_registro(ced))
        self.assertEqual(User.objects.filter(username__in=cedulas).count(), 5)
        [m.clear() for m in caches.all()]


class LoginConLimiteTest(TestCase):
    @override_settings(NEXUS_LIMITES=True)
    def test_tras_ocho_fallos_la_cuenta_se_pausa_aunque_la_clave_sea_buena(self):
        from django.core.cache import caches
        [m.clear() for m in caches.all()]
        User.objects.create_user("victima", password="ClaveBuena123!")
        for _ in range(8):
            self.client.post("/login/", {"username": "victima", "password": "mala"})
        r = self.client.post("/login/", {"username": "victima", "password": "ClaveBuena123!"})
        self.assertEqual(r.status_code, 429)
        self.assertNotIn("_auth_user_id", self.client.session)
        [m.clear() for m in caches.all()]

    def test_el_login_normal_sigue_funcionando(self):
        User.objects.create_user("normal", password="ClaveBuena123!")
        r = self.client.post("/login/", {"username": "normal", "password": "ClaveBuena123!"})
        self.assertEqual(r.status_code, 302)


class AceptarPoliticaTest(TestCase):
    @override_settings(NEXUS_PEDIR_CONSENTIMIENTO=True)
    def test_una_cuenta_sin_aceptar_pasa_por_la_aceptacion_una_sola_vez(self):
        User.objects.create_user("antiguo", password="pass12345")
        self.client.login(username="antiguo", password="pass12345")
        r = self.client.get("/dashboard/")
        self.assertEqual(r.status_code, 302)
        self.assertTrue(r["Location"].startswith("/aceptar-politica/"))
        r = self.client.post("/aceptar-politica/", {"acepta": "on", "next": "/dashboard/"})
        self.assertRedirects(r, "/dashboard/", fetch_redirect_response=False)
        self.assertEqual(self.client.get("/dashboard/").status_code, 200)

    @override_settings(NEXUS_PEDIR_CONSENTIMIENTO=True)
    def test_las_paginas_legales_y_la_app_no_se_interrumpen(self):
        User.objects.create_user("antiguo2", password="pass12345")
        self.client.login(username="antiguo2", password="pass12345")
        self.assertEqual(self.client.get("/privacidad/").status_code, 200)
        self.assertEqual(self.client.get("/terminos/").status_code, 200)


class MisDatosTest(TestCase):
    def setUp(self):
        self.u = User.objects.create_user("1702000009", password="pass12345", first_name="Marco", email="m@example.com")
        Perfil.objects.update_or_create(usuario=self.u, defaults={"cedula": "1702000009", "telefono": "0987654321"})
        self.client.login(username="1702000009", password="pass12345")

    def test_descarga_sus_datos_en_un_archivo(self):
        import json
        r = self.client.post("/mis-datos/descargar/")
        self.assertEqual(r.status_code, 200)
        self.assertIn("attachment", r["Content-Disposition"])
        datos = json.loads(r.content)
        self.assertEqual(datos["cuenta"]["usuario"], "1702000009")
        self.assertEqual(datos["perfil"]["telefono"], "0987654321")

    def test_puede_pedir_que_borren_su_cuenta(self):
        from core.models import SolicitudDatos
        r = self.client.post("/mis-datos/", {"tipo": "ELIMINAR", "detalle": "Ya no juego"})
        self.assertEqual(r.status_code, 302)
        self.assertTrue(SolicitudDatos.objects.filter(usuario=self.u, tipo="ELIMINAR").exists())


class SeguridadGeneralTest(TestCase):
    def test_no_hay_admin_de_django_en_admin_si_no_se_configura(self):
        from django.conf import settings
        if settings.DJANGO_ADMIN_URL == "admin":
            self.skipTest("en desarrollo local el admin queda en /admin/")
        self.assertEqual(self.client.get("/admin/").status_code, 404)

    def test_robots_txt_cierra_lo_privado(self):
        r = self.client.get("/robots.txt")
        self.assertContains(r, "Disallow: /dashboard/")
        self.assertContains(r, "Disallow: /nexus-admin/")

    def test_cabeceras_de_seguridad(self):
        r = self.client.get("/privacidad/")
        self.assertEqual(r["X-Frame-Options"], "DENY")
        self.assertEqual(r["X-Content-Type-Options"], "nosniff")
        self.assertIn("Permissions-Policy", r)

    @override_settings(CRON_SECRET_TOKEN="")
    def test_la_tarea_diaria_sin_token_configurado_queda_cerrada(self):
        r = self.client.get("/api/cron/revision-diaria/?token=")
        self.assertEqual(r.status_code, 403)

    @override_settings(NEXUS_LIMITES=True)
    def test_demasiadas_visitas_seguidas_reciben_429(self):
        from django.core.cache import caches
        from core.middleware import LimiteVisitasMiddleware
        [m.clear() for m in caches.all()]
        with patch.object(LimiteVisitasMiddleware, "MAXIMO_ANONIMO", 3):
            codigos = [self.client.get("/privacidad/").status_code for _ in range(5)]
        self.assertEqual(codigos[:3], [200, 200, 200])
        self.assertEqual(codigos[-1], 429)
        [m.clear() for m in caches.all()]


class AutorizacionDatosJugadorTest(DosCanchasTestCase):
    def fichar(self, **extra):
        self.client.login(username="org_a", password="pass12345")
        datos = {"equipo": self.equipo_a2.id, "nombres": "Luis Rondon", "dorsal": "9",
                 "tipo_documento": "VE", "cedula": "V-12345678"}
        datos.update(extra)
        return self.client.post(f"/jugadores/?equipo={self.equipo_a2.id}", datos)

    def test_sin_la_autorizacion_no_se_ficha(self):
        self.fichar()
        self.assertFalse(Jugador.objects.filter(nombres="Luis Rondon").exists())

    def test_con_la_autorizacion_queda_quien_y_cuando(self):
        self.fichar(autoriza_datos="on")
        j = Jugador.objects.get(nombres="Luis Rondon")
        self.assertIsNotNone(j.datos_autorizados_en)
        self.assertEqual(j.datos_autorizados_por, self.org_a)


class RevisionSeguridadTest(TestCase):
    def test_la_descarga_no_entrega_fichas_por_una_cedula_sin_verificar(self):
        import json
        # Una ficha de jugador con la cédula que otra persona puso en su cuenta.
        plan = PlanSuscripcion.objects.create(nombre="Plan R", precio_mensual=Decimal("10.00"))
        org = User.objects.create_user("org_r", password="pass12345")
        c = ComplejoDeportivo.objects.create(nombre="Cancha R", slug="cancha-r", organizador=org, plan=plan)
        t = Torneo.objects.create(complejo=c, nombre="Torneo R", organizador=org)
        e = Equipo.objects.create(torneo=t, dirigente=org, nombre="Equipo R")
        Jugador.objects.create(equipo=e, nombres="Jugador Real", dorsal=5, cedula="1702000009")
        intruso = User.objects.create_user("1702000009", password="pass12345")
        Perfil.objects.update_or_create(usuario=intruso, defaults={"cedula": "1702000009"})
        self.client.login(username="1702000009", password="pass12345")
        datos = json.loads(self.client.post("/mis-datos/descargar/").content)
        self.assertNotIn("Jugador Real", json.dumps(datos, ensure_ascii=False))

    @override_settings(NEXUS_PROXIES_CONFIABLES=1, NEXUS_CONFIAR_CLOUDFLARE=False)
    def test_la_ip_inventada_en_las_cabeceras_no_se_cree(self):
        from core.limites import ip_cliente
        r = RequestFactory().get("/", HTTP_X_FORWARDED_FOR="1.2.3.4, 200.10.20.30",
                                 HTTP_CF_CONNECTING_IP="9.9.9.9")
        self.assertEqual(ip_cliente(r), "200.10.20.30")

    @override_settings(NEXUS_LIMITES=True)
    def test_alternar_usuario_y_cedula_no_duplica_los_intentos(self):
        from django.core.cache import caches
        [m.clear() for m in caches.all()]
        u = User.objects.create_user("rosa", password="ClaveBuena123!")
        Perfil.objects.update_or_create(usuario=u, defaults={"cedula": "1714567893"})
        for i in range(8):
            self.client.post("/login/", {"username": "rosa" if i % 2 else "1714567893", "password": "mala"})
        r = self.client.post("/login/", {"username": " ROSA ", "password": "ClaveBuena123!"})
        self.assertEqual(r.status_code, 429)
        [m.clear() for m in caches.all()]


class RevisionSeguridadCommitTest(TestCase):
    @override_settings(NEXUS_LIMITES=True, NEXUS_PROXIES_CONFIABLES=1)
    def test_un_atacante_no_deja_sin_entrar_al_dueno_de_la_cuenta(self):
        from django.core.cache import caches
        [m.clear() for m in caches.all()]
        User.objects.create_user("dueno", password="ClaveBuena123!")
        atacante = Client(HTTP_X_FORWARDED_FOR="200.1.1.1")
        for _ in range(8):
            atacante.post("/login/", {"username": "dueno", "password": "mala"})
        self.assertEqual(atacante.post("/login/", {"username": "dueno", "password": "ClaveBuena123!"}).status_code, 429)
        dueno = Client(HTTP_X_FORWARDED_FOR="190.2.2.2")
        self.assertEqual(dueno.post("/login/", {"username": "dueno", "password": "ClaveBuena123!"}).status_code, 302)
        [m.clear() for m in caches.all()]

    @override_settings(NEXUS_LIMITES=True)
    def test_las_visitas_no_borran_los_contadores_de_contrasenas(self):
        from django.core.cache import caches
        from core.limites import contar, intentos
        [m.clear() for m in caches.all()]
        contar("login-usuario", "rosa", 900)
        for i in range(2000):
            contar("visitas", f"10.0.{i // 250}.{i % 250}", 300)
        self.assertEqual(intentos("login-usuario", "rosa", 900), 1)
        [m.clear() for m in caches.all()]

    @override_settings(NEXUS_PROXIES_CONFIABLES=0)
    def test_ipv6_del_mismo_bloque_cuenta_como_una_sola(self):
        from core.limites import clave_ip_cliente, ip_cliente
        a = RequestFactory().get("/", REMOTE_ADDR="2800:bf0:1:2::aaaa")
        b = RequestFactory().get("/", REMOTE_ADDR="2800:bf0:1:2:ffff::1")
        self.assertEqual(clave_ip_cliente(a), clave_ip_cliente(b))
        self.assertEqual(ip_cliente(a), "2800:bf0:1:2::aaaa")  # la prueba guarda la exacta

    @override_settings(NEXUS_PROXIES_CONFIABLES=0)
    def test_el_consentimiento_guarda_la_ipv6_exacta(self):
        from core.models import ConsentimientoDatos
        self.client.post("/registro/", datos_registro("1702000009"), REMOTE_ADDR="2800:bf0:1:2::aaaa")
        c = ConsentimientoDatos.objects.get(usuario__username="1702000009")
        self.assertEqual(c.ip, "2800:bf0:1:2::aaaa")


class ImportarEquipoCanchaSuspendidaTest(DosCanchasTestCase):
    def test_no_se_importa_a_un_torneo_de_cancha_suspendida(self):
        self.complejo_a.activo = False
        self.complejo_a.save()
        self.client.login(username="org_b", password="pass12345")
        r = self.client.get(f"/importar-equipo/{self.torneo_a.id}/")
        self.assertIn(r.status_code, (403, 404))


class CobroMensualidadesTest(DosCanchasTestCase):
    """Pagos de mensualidades del Panel SaaS (core/cobros.py)."""

    def setUp(self):
        super().setUp()
        self.admin = User.objects.create_superuser("jefe_nexus", password="pass12345")
        self.client.login(username="jefe_nexus", password="pass12345")
        self.hoy = timezone.localdate()

    def pagar(self, **extra):
        datos = {"complejo": self.complejo_a.id, "meses": "1", "monto": "10.00",
                 "fecha_pago": self.hoy.isoformat(), "metodo": "EFECTIVO"}
        datos.update(extra)
        return self.client.post("/nexus-admin/pagos/", datos)

    def test_cancha_vencida_cuenta_desde_el_dia_del_pago(self):
        from dateutil.relativedelta import relativedelta
        self.complejo_a.fecha_vencimiento = self.hoy - timedelta(days=40)
        self.complejo_a.activo = False
        self.complejo_a.save()
        self.pagar()
        self.complejo_a.refresh_from_db()
        self.assertEqual(self.complejo_a.fecha_vencimiento, self.hoy + relativedelta(months=1) - timedelta(days=1))
        self.assertTrue(self.complejo_a.activo)

    def test_fin_de_mes_no_se_corre(self):
        from datetime import date
        from core.cobros import calcular_periodo
        self.assertEqual(calcular_periodo(date(2027, 1, 31), date(2027, 1, 20), 1), (date(2027, 2, 1), date(2027, 2, 28)))

    def test_monto_distinto_al_plan_exige_nota(self):
        self.pagar(monto="5.00")
        self.assertFalse(self.complejo_a.pagos_saas.exists())
        self.pagar(monto="5.00", observacion="Descuento por inauguración")
        self.assertEqual(self.complejo_a.pagos_saas.get().monto, Decimal("5.00"))

    def test_no_acepta_fecha_futura_ni_cancha_sin_plan(self):
        self.pagar(fecha_pago=(self.hoy + timedelta(days=1)).isoformat())
        self.assertFalse(self.complejo_a.pagos_saas.exists())
        self.complejo_a.plan = None
        self.complejo_a.save()
        self.pagar()
        self.assertFalse(self.complejo_a.pagos_saas.exists())

    def test_solo_se_anula_el_ultimo_pago(self):
        self.complejo_a.fecha_vencimiento = self.hoy + timedelta(days=5)
        self.complejo_a.save()
        self.pagar()
        self.pagar()
        primero, segundo = self.complejo_a.pagos_saas.order_by("id")
        self.client.post(f"/nexus-admin/pagos/{primero.id}/anular/", {"motivo": "error"})
        primero.refresh_from_db()
        self.assertFalse(primero.anulado)
        self.client.post(f"/nexus-admin/pagos/{segundo.id}/anular/", {"motivo": "repetido"})
        self.client.post(f"/nexus-admin/pagos/{primero.id}/anular/", {"motivo": "error"})
        self.complejo_a.refresh_from_db()
        self.assertEqual(self.complejo_a.fecha_vencimiento, self.hoy + timedelta(days=5))
        self.assertEqual(self.complejo_a.pagos_saas.filter(anulado=True).count(), 2)

    def test_suspendida_a_mano_se_reactiva_solo_si_se_pide(self):
        self.complejo_a.activo = False
        self.complejo_a.suspendida_desde = timezone.now()
        self.complejo_a.save()
        self.pagar()
        self.complejo_a.refresh_from_db()
        self.assertFalse(self.complejo_a.activo)
        self.pagar(reactivar="on")
        self.complejo_a.refresh_from_db()
        self.assertTrue(self.complejo_a.activo)
        self.assertIsNone(self.complejo_a.suspendida_desde)

    def test_los_anulados_no_suman_en_el_panel(self):
        self.pagar()
        pago = self.complejo_a.pagos_saas.get()
        self.client.post(f"/nexus-admin/pagos/{pago.id}/anular/", {"motivo": "prueba"})
        r = self.client.get("/nexus-admin/pagos/")
        self.assertEqual(r.context["cobrado_mes"], 0)
        self.assertEqual(self.client.get("/nexus-admin/pagos/?estado=anulados").status_code, 200)

    def test_un_organizador_no_entra(self):
        c = Client()
        c.login(username="org_a", password="pass12345")
        c.post("/nexus-admin/pagos/", {"complejo": self.complejo_a.id, "meses": "12", "monto": "120.00",
                                       "fecha_pago": self.hoy.isoformat(), "metodo": "EFECTIVO"})
        self.assertFalse(self.complejo_a.pagos_saas.exists())
