"""Guarda la petición actual para que las señales sepan QUIÉN hizo un
movimiento de dinero y DESDE DÓNDE (mesa de vocalía o finanzas)."""
from contextvars import ContextVar

_request_actual = ContextVar('nexus_request_actual', default=None)


class RequestActualMiddleware:
    def __init__(self, get_response):
        self.get_response = get_response

    def __call__(self, request):
        token = _request_actual.set(request)
        try:
            return self.get_response(request)
        finally:
            _request_actual.reset(token)


def request_actual():
    return _request_actual.get()


class EnvioSinHistorialMiddleware:
    """Formularios enviados por la plantilla base (cabecera X-Nexus-Envio):
    en vez de redirigir, se responde con la URL de destino y el navegador la
    abre con location.replace(). Así cada «guardar» no deja una entrada más en
    el historial y el botón atrás del celular no repasa pasos ya hechos.

    Además, las páginas con sesión iniciada no se guardan en caché: al volver
    atrás se ven los datos actuales, no un estado viejo.

    Va antes de Session/Messages en MIDDLEWARE para recibir la respuesta con
    sus cookies ya puestas (los mensajes de «guardado» no se pierden)."""

    REDIRECCIONES = (301, 302, 303, 307, 308)

    def __init__(self, get_response):
        self.get_response = get_response

    def __call__(self, request):
        response = self.get_response(request)
        if (request.method == 'POST' and request.headers.get('X-Nexus-Envio') == '1'
                and response.status_code in self.REDIRECCIONES):
            from django.http import JsonResponse
            nueva = JsonResponse({'redirigir': response['Location']})
            nueva.cookies = response.cookies
            return nueva
        user = getattr(request, 'user', None)
        if (user is not None and user.is_authenticated and 'Cache-Control' not in response
                and response.get('Content-Type', '').startswith('text/html')):
            response['Cache-Control'] = 'no-store'
        return response


class EnvioUnicoMiddleware:
    """Cero duplicados en todo el sistema. Los formularios de la plantilla base
    llevan un campo oculto `_envio` con un código único (UUID) que se genera al
    cargar el formulario. El primer POST con ese código «reclama» el código en
    la base de datos (que no acepta dos iguales); si llega otra vez el mismo
    código —reintento por mala señal, doble toque— no se vuelve a ejecutar la
    vista: se responde con el mismo destino de la primera vez.

    Solo cuenta como hecho un envío que terminó en redirección (así trabajan
    todas las vistas de NEXUS al guardar). Si la vista devuelve la página con
    errores o falla, el código se libera para poder corregir y reenviar."""

    REDIRECCIONES = (301, 302, 303, 307, 308)

    def __init__(self, get_response):
        self.get_response = get_response

    def __call__(self, request):
        codigo = self._codigo(request)
        if codigo is None:
            return self.get_response(request)
        from django.db import IntegrityError, transaction
        from django.http import HttpResponse, HttpResponseRedirect
        from .models import EnvioProcesado
        user = request.user if request.user.is_authenticated else None
        try:
            with transaction.atomic():
                envio = EnvioProcesado.objects.create(codigo=codigo, usuario=user, ruta=request.path[:200])
        except IntegrityError:
            previo = EnvioProcesado.objects.filter(codigo=codigo).first()
            if previo is None or previo.usuario_id != (user.id if user else None):
                return HttpResponse("Este envío no es válido. Recarga la página.", status=409)
            destino = previo.respuesta.get('redirigir')
            if destino:
                return HttpResponseRedirect(destino)
            return HttpResponse("Este envío ya se está procesando.", status=409)
        try:
            response = self.get_response(request)
        except Exception:
            EnvioProcesado.objects.filter(pk=envio.pk).delete()
            raise
        if response.status_code in self.REDIRECCIONES:
            envio.respuesta = {'redirigir': response['Location']}
            envio.save(update_fields=['respuesta'])
        else:
            EnvioProcesado.objects.filter(pk=envio.pk).delete()
        return response

    @staticmethod
    def _codigo(request):
        if request.method != 'POST':
            return None
        import uuid
        valor = request.POST.get('_envio')
        if not valor:
            return None
        try:
            return uuid.UUID(valor)
        except (ValueError, AttributeError, TypeError):
            return None


class CanchaSuspendidaMiddleware:
    """Cuando el súper usuario suspende una cancha, quien solo pertenece a
    canchas suspendidas (su dueño, su staff, sus vocales y sus dirigentes) ya
    no entra a ninguna pantalla: ve el aviso de suspensión, aunque tuviera la
    sesión abierta. Solo puede cerrar sesión. Quien además pertenece a otra
    cancha activa sigue entrando, y las vistas le niegan lo de la suspendida.
    El súper usuario conserva el panel SaaS, pero tampoco puede abrir la
    cancha suspendida en modo soporte."""

    LIBRES = ('/static/', '/media/', '/logout/', '/sw.js', '/manifest', '/privacidad/', '/terminos/', '/robots.txt')

    def __init__(self, get_response):
        self.get_response = get_response

    def __call__(self, request):
        usuario = getattr(request, 'user', None)
        if usuario is not None and usuario.is_authenticated and usuario.is_superuser:
            salida = self._sacar_del_soporte(request)
            if salida is not None:
                return salida
        if usuario is not None and usuario.is_authenticated and not usuario.is_superuser \
                and not request.path.startswith(self.LIBRES):
            suspendida = self._cancha_suspendida(usuario)
            if suspendida is not None:
                from django.shortcuts import render
                from .views import numero_whatsapp
                return render(request, 'core/cancha_suspendida.html', {
                    'complejo': suspendida, 'wsp_cancha': numero_whatsapp(suspendida.telefono_contacto),
                    'rol_nav_efectivo': 'SUSPENDIDA',  # sin menús de rol: todos llevarían al mismo aviso
                }, status=403)
        return self.get_response(request)

    @staticmethod
    def _sacar_del_soporte(request):
        """Si el súper usuario está en modo soporte en una cancha que ahora está
        suspendida, sale del modo soporte: una cancha suspendida no la abre
        nadie. Sigue en el panel SaaS, donde puede reactivarla."""
        cid = request.session.get('complejo_soporte_id') if hasattr(request, 'session') else None
        if not cid:
            return None
        from .models import ComplejoDeportivo
        cancha = ComplejoDeportivo.objects.filter(id=cid).only('id', 'nombre', 'activo').first()
        if cancha is not None and cancha.activo:
            return None
        request.session.pop('complejo_soporte_id', None)
        if cancha is None:
            return None
        from django.contrib import messages
        from django.shortcuts import redirect
        messages.warning(request, f"Saliste del modo soporte: {cancha.nombre} está suspendida y nadie puede entrar. "
                                  "Reactívala si necesitas atenderla.")
        if request.path.startswith('/nexus-admin/'):
            return None  # ya está en el panel SaaS: que siga a donde iba
        return redirect('editar_cancha_saas', cancha_id=cancha.id)

    @staticmethod
    def _cancha_suspendida(usuario):
        """La cancha suspendida que deja fuera a este usuario, o None si
        pertenece a alguna cancha activa o a ninguna."""
        from django.db.models import Q
        from .models import ComplejoDeportivo
        canchas = list(ComplejoDeportivo.objects.filter(
            Q(organizador=usuario) | Q(usuarios__usuario=usuario) | Q(torneos__equipos__dirigente=usuario)
        ).distinct().only('id', 'nombre', 'logo', 'activo', 'organizador_id', 'telefono_contacto'))
        if not canchas or any(c.activo for c in canchas):
            return None
        return canchas[0]


class ConsentimientoMiddleware:
    """Quien tiene cuenta y no aceptó la versión vigente de la política de
    privacidad y los términos, la acepta antes de seguir (una sola vez por
    versión). No interrumpe las llamadas de la app ni los formularios a
    medio enviar: solo las páginas que se abren con el navegador."""

    LIBRES = ('/static/', '/media/', '/logout/', '/privacidad/', '/terminos/', '/aceptar-politica/',
              '/sw.js', '/manifest', '/api/', '/tareas/')

    def __init__(self, get_response):
        self.get_response = get_response

    def __call__(self, request):
        from django.conf import settings
        usuario = getattr(request, 'user', None)
        if (getattr(settings, 'NEXUS_PEDIR_CONSENTIMIENTO', True)
                and request.method == 'GET' and usuario is not None and usuario.is_authenticated
                and not usuario.is_superuser and not request.path.startswith(self.LIBRES)
                and 'text/html' in request.META.get('HTTP_ACCEPT', 'text/html')):
            from .views_privacidad import tiene_consentimiento_vigente
            if not tiene_consentimiento_vigente(usuario):
                from urllib.parse import urlencode
                from django.shortcuts import redirect
                return redirect('/aceptar-politica/?' + urlencode({'next': request.get_full_path()}))
        return self.get_response(request)


class CabecerasSeguridadMiddleware:
    """Cabeceras que Django no pone solo: qué permisos del navegador puede
    usar la página y que los buscadores no guarden las pantallas privadas."""

    def __init__(self, get_response):
        self.get_response = get_response

    def __call__(self, request):
        respuesta = self.get_response(request)
        respuesta.setdefault('Permissions-Policy', 'geolocation=(), microphone=(), payment=(), usb=(), camera=(self)')
        respuesta.setdefault('Cross-Origin-Resource-Policy', 'same-site')
        usuario = getattr(request, 'user', None)
        if usuario is not None and usuario.is_authenticated:
            respuesta.setdefault('X-Robots-Tag', 'noindex, nofollow')
        return respuesta


class LimiteVisitasMiddleware:
    """Freno contra el scraping y los ataques que tumban el servidor a puro
    pedido: si una misma IP pide demasiadas páginas en poco tiempo, recibe
    «espera un momento» (429). Los límites son holgados porque en una
    cancha muchos celulares salen a internet con la misma IP."""

    LIBRES = ('/static/', '/media/', '/sw.js', '/manifest')
    MAXIMO_ANONIMO = 300      # páginas cada 5 minutos sin sesión
    MAXIMO_CON_SESION = 1200  # con sesión (la mesa de vocalía consulta seguido)
    VENTANA = 300

    def __init__(self, get_response):
        self.get_response = get_response

    def __call__(self, request):
        if not request.path.startswith(self.LIBRES):
            from .limites import superado
            usuario = getattr(request, 'user', None)
            con_sesion = usuario is not None and usuario.is_authenticated
            if con_sesion and usuario.is_superuser:
                return self.get_response(request)
            maximo = self.MAXIMO_CON_SESION if con_sesion else self.MAXIMO_ANONIMO
            if superado(request, 'visitas-con-sesion' if con_sesion else 'visitas', maximo, self.VENTANA):
                from django.http import HttpResponse
                r = HttpResponse('Demasiadas visitas seguidas desde tu conexión. Espera unos minutos y vuelve a intentarlo.',
                                 status=429, content_type='text/plain; charset=utf-8')
                r['Retry-After'] = str(self.VENTANA)
                return r
        return self.get_response(request)
