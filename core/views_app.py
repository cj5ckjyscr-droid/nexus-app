"""App instalable (PWA): service worker, manifest y página «sin internet»."""
import hashlib
import json
from pathlib import Path

from django.conf import settings
from django.http import HttpResponse, JsonResponse
from django.shortcuts import render
from django.template.loader import get_template
from django.templatetags.static import static
from django.views.decorators.cache import cache_control

# Librerías externas que usa la plantilla base: se guardan para que las
# páginas guardadas se vean bien sin internet.
EXTERNOS = [
    'https://cdn.jsdelivr.net/npm/bootstrap@5.3.2/dist/css/bootstrap.min.css',
    'https://cdn.jsdelivr.net/npm/bootstrap@5.3.2/dist/js/bootstrap.bundle.min.js',
    'https://cdn.jsdelivr.net/npm/bootstrap-icons@1.11.1/font/bootstrap-icons.css',
    'https://cdn.jsdelivr.net/npm/bootstrap-icons@1.11.1/font/fonts/bootstrap-icons.woff2?2820a3852bdb9a5832199cc61cec4e65',
    'https://fonts.googleapis.com/css2?family=Outfit:wght@400;500;700;800&family=Inter:wght@400;500;600;700;800&family=Barlow+Condensed:ital,wght@0,600;0,700;0,800;1,800&display=swap',
    'https://cdnjs.cloudflare.com/ajax/libs/animate.css/4.1.1/animate.min.css',
]

ARCHIVOS_ARMAZON = [
    'core/nexus_bd.js', 'core/avisos.js', 'core/app.js', 'core/deportivo.css', 'core/avisos.css',
    'core/navidad.css', 'core/navidad.js', 'core/campeonato.js', 'core/vocalia.js', 'core/vocalia_cola.js',
    'core/camara.js', 'core/iconos/icono-192.png', 'core/iconos/apple-touch-icon.png',
    'core/marca/emblema.webp', 'core/marca/escudo-chico.webp',
]


def _precarga():
    urls = ['/sin-internet/']
    for ruta in ARCHIVOS_ARMAZON:
        try:
            urls.append(static(ruta))
        except ValueError:
            pass   # archivo aún no recopilado (collectstatic): se guardará al usarse
    return urls


_HUELLA = None


def _huella_estaticos():
    """Huella del contenido de los archivos estáticos de la app. Las URLs no
    llevan hash (StaticFilesStorage), así que sin esto un teléfono seguiría con
    el JS viejo tras un despliegue. Se calcula una vez por proceso (cada
    despliegue reinicia) y siempre en desarrollo."""
    global _HUELLA
    if _HUELLA and not settings.DEBUG:
        return _HUELLA
    raiz = Path(__file__).resolve().parent / 'static'
    h = hashlib.sha1()
    for archivo in sorted(raiz.rglob('*')):
        if archivo.is_file():
            h.update(str(archivo.relative_to(raiz)).encode())
            h.update(archivo.read_bytes())
    _HUELLA = h.hexdigest()
    return _HUELLA


@cache_control(no_cache=True)
def service_worker(request):
    precarga = _precarga()
    fuente = get_template('core/sw.js').template.source
    version = hashlib.sha1((fuente + '|'.join(precarga + EXTERNOS) + _huella_estaticos()).encode()).hexdigest()[:10]
    cuerpo = get_template('core/sw.js').render({
        'version': 'v' + version,
        'precarga': json.dumps(precarga),
        'externos': json.dumps(EXTERNOS),
        'static_url': settings.STATIC_URL,
        'icono': static('core/iconos/icono-192.png'),
        'vocalia_cola': static('core/vocalia_cola.js'),
        'nexus_bd': static('core/nexus_bd.js'),
    })
    resp = HttpResponse(cuerpo, content_type='application/javascript; charset=utf-8')
    resp['Service-Worker-Allowed'] = '/'
    return resp


@cache_control(max_age=3600)
def manifest(request):
    datos = {
        'name': 'NEXUS SPORTOPS',
        'short_name': 'NEXUS',
        'description': 'Campeonatos, tablas y vocalía de tu cancha.',
        'id': '/',
        'start_url': '/app/inicio/',
        'scope': '/',
        'display': 'standalone',
        'orientation': 'portrait',
        'background_color': '#0E4A2E',
        'theme_color': '#0E4A2E',
        'lang': 'es',
        'icons': [
            {'src': static('core/iconos/icono-192.png'), 'sizes': '192x192', 'type': 'image/png'},
            {'src': static('core/iconos/icono-512.png'), 'sizes': '512x512', 'type': 'image/png'},
            {'src': static('core/iconos/icono-maskable-512.png'), 'sizes': '512x512', 'type': 'image/png', 'purpose': 'maskable'},
        ],
    }
    return JsonResponse(datos, content_type='application/manifest+json')


def sin_internet(request):
    """Se guarda al instalar el service worker y se muestra cuando no hay red y
    la página pedida no está disponible sin internet."""
    return render(request, 'core/sin_internet.html')


def inicio_app(request):
    """Punto de entrada de la app instalada: cada quien a su lugar."""
    from django.shortcuts import redirect
    if request.user.is_authenticated:
        if request.user.is_superuser:
            return redirect('dashboard_saas')
        return redirect('dashboard')
    return redirect('landing_principal')
