"""Protección de datos personales (LOPDP, Ecuador): política de privacidad,
términos de uso, registro del consentimiento, «Mis datos» (descargar y
pedir cambios o la eliminación) y el aviso que obliga a aceptar la versión
vigente a quien todavía no lo hizo."""
import json

from django.conf import settings
from django.contrib import messages
from django.contrib.auth.decorators import login_required
from django.core.mail import send_mail
from django.http import HttpResponse
from django.shortcuts import redirect, render
from django.utils import timezone
from django.utils.http import url_has_allowed_host_and_scheme
from django.views.decorators.http import require_POST

from .limites import ip_cliente, superado
from .models import ConsentimientoDatos, Equipo, Perfil, RolComplejo, SolicitudDatos, VERSION_POLITICA

CORREO_PRIVACIDAD = getattr(settings, 'CORREO_PRIVACIDAD', '') or settings.EMAIL_HOST_USER


def datos_responsable():
    """Quién responde por los datos, para las páginas legales. Se completa
    con variables de entorno (NEXUS_RESPONSABLE, NEXUS_RUC, NEXUS_DIRECCION,
    CORREO_PRIVACIDAD); lo que falte simplemente no se muestra."""
    return {
        'nombre': getattr(settings, 'NEXUS_RESPONSABLE', ''),
        'ruc': getattr(settings, 'NEXUS_RUC', ''),
        'direccion': getattr(settings, 'NEXUS_DIRECCION', ''),
        'correo': getattr(settings, 'CORREO_PRIVACIDAD', ''),
        'whatsapp': '593987408528',
    }


def registrar_consentimiento(usuario, request, medio):
    return ConsentimientoDatos.objects.create(usuario=usuario, version=VERSION_POLITICA,
                                              ip=_ip_valida(ip_cliente(request)), medio=medio)


def _ip_valida(ip):
    import ipaddress
    try:
        return str(ipaddress.ip_address(ip))
    except ValueError:
        return None


def tiene_consentimiento_vigente(usuario):
    return ConsentimientoDatos.objects.filter(usuario=usuario, version=VERSION_POLITICA).exists()


def politica_privacidad(request):
    return render(request, 'core/legal_privacidad.html', {'version': VERSION_POLITICA, 'responsable': datos_responsable()})


def terminos_uso(request):
    return render(request, 'core/legal_terminos.html', {'version': VERSION_POLITICA, 'responsable': datos_responsable()})


def _destino(request):
    destino = request.POST.get('next') or request.GET.get('next') or ''
    if destino and url_has_allowed_host_and_scheme(destino, allowed_hosts={request.get_host()},
                                                   require_https=request.is_secure()):
        return destino
    return ''


@login_required
def aceptar_politica(request):
    """Quien entra sin haber aceptado la versión vigente pasa por aquí."""
    destino = _destino(request)
    if request.method == 'POST':
        if request.POST.get('acepta') == 'on':
            if not tiene_consentimiento_vigente(request.user):
                registrar_consentimiento(request.user, request, 'ACEPTACION')
            return redirect(destino or 'dashboard')
        messages.error(request, 'Para seguir usando NEXUS SPORTOPS tienes que aceptar la política de privacidad y los términos.')
    return render(request, 'core/legal_aceptar.html', {'next': destino, 'version': VERSION_POLITICA})


@login_required
def mis_datos(request):
    usuario = request.user
    perfil = Perfil.objects.filter(usuario=usuario).first()
    if request.method == 'POST':
        if superado(request, 'solicitud-datos', maximo=5, ventana=3600, valor=usuario.id):
            messages.error(request, 'Ya enviaste varias solicitudes en la última hora. Te responderemos por correo.')
            return redirect('mis_datos')
        tipo = request.POST.get('tipo', '')
        if tipo not in dict(SolicitudDatos.TIPOS):
            messages.error(request, 'Elige qué quieres pedir.')
            return redirect('mis_datos')
        solicitud = SolicitudDatos.objects.create(usuario=usuario, tipo=tipo,
                                                  detalle=(request.POST.get('detalle') or '')[:1500])
        aviso = (f"{usuario.get_full_name() or usuario.username} (usuario {usuario.username}, correo {usuario.email or 'sin correo'}) "
                 f"pidió: {solicitud.get_tipo_display()}.\n\nDetalle: {solicitud.detalle or '—'}\n\n"
                 "La ley da 15 días para responder.")
        send_mail(f"Solicitud de datos personales: {solicitud.get_tipo_display()}", aviso,
                  settings.EMAIL_HOST_USER, [CORREO_PRIVACIDAD], fail_silently=True)
        messages.success(request, 'Recibimos tu solicitud. Te responderemos en un máximo de 15 días.')
        return redirect('mis_datos')

    return render(request, 'core/mis_datos.html', {
        'perfil': perfil,
        'consentimientos': ConsentimientoDatos.objects.filter(usuario=usuario)[:5],
        'solicitudes': SolicitudDatos.objects.filter(usuario=usuario)[:10],
        'equipos': Equipo.objects.filter(dirigente=usuario).select_related('torneo__complejo'),
        'roles': RolComplejo.objects.filter(usuario=usuario).select_related('complejo'),
        'tipos': SolicitudDatos.TIPOS,
        'responsable': datos_responsable(),
    })


@login_required
@require_POST
def descargar_mis_datos(request):
    """Derecho de acceso y portabilidad: todo lo que NEXUS guarda de la
    persona, en un archivo JSON que puede abrir o llevar a otro servicio."""
    if superado(request, 'descarga-datos', maximo=10, ventana=3600, valor=request.user.id):
        messages.error(request, 'Descargaste tus datos varias veces en la última hora. Intenta más tarde.')
        return redirect('mis_datos')
    u = request.user
    perfil = Perfil.objects.filter(usuario=u).first()
    datos = {
        'generado_en': timezone.now().isoformat(),
        'cuenta': {'usuario': u.username, 'nombres': u.first_name, 'apellidos': u.last_name, 'correo': u.email,
                   'creada_en': u.date_joined.isoformat(), 'ultimo_ingreso': u.last_login.isoformat() if u.last_login else None},
        'perfil': {'cedula': getattr(perfil, 'cedula', None), 'telefono': getattr(perfil, 'telefono', None)} if perfil else None,
        'roles_en_canchas': [{'cancha': r.complejo.nombre, 'rol': r.rol} for r in RolComplejo.objects.filter(usuario=u).select_related('complejo')],
        'equipos_que_dirige': [{'equipo': e.nombre, 'torneo': e.torneo.nombre, 'cancha': e.torneo.complejo.nombre,
                                'estado': e.estado_inscripcion, 'telefono_contacto': e.telefono_contacto}
                               for e in Equipo.objects.filter(dirigente=u).select_related('torneo__complejo')],
        # Las fichas de jugador NO se incluyen: la cédula de la cuenta la escribe
        # la propia persona y nadie la verificó, así que bastaría registrarse con
        # la cédula de otro jugador para llevarse sus datos. Se piden con una
        # solicitud y la cancha confirma la identidad antes de entregarlas.
        'fichas_de_jugador': 'Para recibir tus fichas de jugador, envía una solicitud desde «Mis datos»: '
                             'confirmamos tu identidad con la cancha antes de entregarlas.',
        'consentimientos': [{'version': c.version, 'aceptado_en': c.aceptado_en.isoformat(), 'medio': c.get_medio_display()}
                            for c in ConsentimientoDatos.objects.filter(usuario=u)],
    }
    respuesta = HttpResponse(json.dumps(datos, ensure_ascii=False, indent=2), content_type='application/json; charset=utf-8')
    respuesta['Content-Disposition'] = f'attachment; filename="mis-datos-nexus-{u.username}.json"'
    return respuesta


def robots_txt(request):
    """Los buscadores pueden indexar lo público (inicio, canchas, precios,
    vitrina); no las pantallas con sesión ni las rutas internas. Los bots
    que no respetan este archivo los frena LimiteVisitasMiddleware."""
    privadas = ['/dashboard/', '/nexus-admin/', '/api/', '/tareas/', '/vocalia/', '/jugadores/', '/finanzas/',
                '/mis-datos/', '/aceptar-politica/', '/password_reset/', '/reset/', '/soporte/', '/prueba/',
                '/solicitar-inscripcion/', '/admin_jugadores/', '/admin_usuarios/', '/imprimir-carnets/',
                '/mis-finanzas-equipo/', '/planillas/', '/pago/', '/configuracion/', '/saas/', '/push/', '/acta/']
    lineas = ['User-agent: *'] + [f'Disallow: {r}' for r in privadas] + [
        '', '# Bots de entrenamiento de IA: sin permiso para copiar el contenido.',
        'User-agent: GPTBot', 'Disallow: /', 'User-agent: CCBot', 'Disallow: /',
        'User-agent: Google-Extended', 'Disallow: /', 'User-agent: anthropic-ai', 'Disallow: /',
        'User-agent: ClaudeBot', 'Disallow: /', 'User-agent: Bytespider', 'Disallow: /', '']
    return HttpResponse('\n'.join(lineas), content_type='text/plain; charset=utf-8')
