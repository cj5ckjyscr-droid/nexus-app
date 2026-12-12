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
