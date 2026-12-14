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
