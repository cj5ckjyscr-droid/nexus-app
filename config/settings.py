"""
Django settings for config project.
"""

from pathlib import Path
import os
import environ # Librería para leer el archivo .env en producción
import dj_database_url
from dotenv import load_dotenv

# 1. INICIALIZAR ENVIROMENT
env = environ.Env(
    DEBUG=(bool, True) # Por defecto True para evitar errores en la computadora local
)

# Build paths inside the project like this: BASE_DIR / 'subdir'.
BASE_DIR = Path(__file__).resolve().parent.parent

# Leer el archivo .env si existe (creado en la consola)
environ.Env.read_env(os.path.join(BASE_DIR, '.env'))


# Render define la variable RENDER en sus servidores: así se sabe si esto es
# producción aunque falte alguna variable, y nunca se cae en valores de
# desarrollo por olvido.
EN_PRODUCCION = bool(os.getenv('RENDER')) or os.getenv('NEXUS_PRODUCCION') == '1'

# Será False en producción para que no salgan pantallas de error con el
# código, las rutas y la configuración del sistema.
DEBUG = os.getenv('DEBUG', 'False' if EN_PRODUCCION else 'True') == 'True'

# La clave secreta firma las sesiones, los enlaces para cambiar la contraseña
# y los mensajes. En producción va SIEMPRE por variable de entorno. Si falta,
# se genera una al arrancar (cierra las sesiones en cada reinicio) en vez de
# usar una clave que cualquiera puede leer en el código.
SECRET_KEY = os.getenv('SECRET_KEY', '')
if not SECRET_KEY:
    if EN_PRODUCCION:
        import secrets as _secrets
        import sys as _sys
        SECRET_KEY = _secrets.token_urlsafe(64)
        print('⚠️  SECRET_KEY no está configurada: se usa una temporal. Defínela en Render.', file=_sys.stderr)
    else:
        SECRET_KEY = 'solo-para-desarrollo-local-nunca-en-produccion'

# Dominios desde los que se atiende el sistema. Con '*' cualquiera podía
# mandar otro dominio y, por ejemplo, envenenar los enlaces de «olvidé mi
# contraseña». En Render: ALLOWED_HOSTS=tu-servicio.onrender.com,tudominio.com
ALLOWED_HOSTS = [h.strip() for h in os.getenv(
    'ALLOWED_HOSTS', '.onrender.com' if EN_PRODUCCION else 'localhost,127.0.0.1,[::1],testserver'
).split(',') if h.strip()]
CSRF_TRUSTED_ORIGINS = [f"https://{h.lstrip('.')}" if not h.startswith('.') else f"https://*{h}"
                        for h in ALLOWED_HOSTS if h not in ('localhost', '127.0.0.1', '[::1]', 'testserver')]

# Ruta del admin de Django. No se publica en /admin/ (lo primero que prueban
# los bots): solo existe si se define DJANGO_ADMIN_URL con una ruta propia,
# por ejemplo «gestion-k39x7/». En desarrollo local queda en /admin/.
DJANGO_ADMIN_URL = os.getenv('DJANGO_ADMIN_URL', '' if EN_PRODUCCION else 'admin/').strip().strip('/')

# Token secreto del endpoint de automatización diaria del SaaS
# (/api/cron/revision-diaria/). Sin la variable, el endpoint queda cerrado.
CRON_SECRET_TOKEN = os.getenv('CRON_SECRET_TOKEN', '')

# Application definition
INSTALLED_APPS = [
    'django.contrib.admin',
    'django.contrib.auth',
    'django.contrib.contenttypes',
    'django.contrib.sessions',
    'django.contrib.messages',
    'django.contrib.staticfiles',

    # --- LIBRERÍAS DE UTILIDAD ---
    'django.contrib.humanize', # ¡IMPORTANTE! Para formatear dinero ($1,200.00)

    # --- MIS APPS ---
    'core',

    # --- ESTILOS Y FORMULARIOS ---
    'crispy_forms',
    'crispy_bootstrap5',
    'cloudinary',
    'cloudinary_storage',
]

MIDDLEWARE = [
    'django.middleware.security.SecurityMiddleware',
    'core.middleware.EnvioSinHistorialMiddleware',
    'whitenoise.middleware.WhiteNoiseMiddleware',
    'django.contrib.sessions.middleware.SessionMiddleware',
    'django.middleware.common.CommonMiddleware',
    'django.middleware.csrf.CsrfViewMiddleware',
    'django.contrib.auth.middleware.AuthenticationMiddleware',
    'django.contrib.messages.middleware.MessageMiddleware',
    'core.middleware.LimiteVisitasMiddleware',
    'core.middleware.CanchaSuspendidaMiddleware',
    'core.middleware.ConsentimientoMiddleware',
    'core.middleware.EnvioUnicoMiddleware',
    'django.middleware.clickjacking.XFrameOptionsMiddleware',
    'core.middleware.RequestActualMiddleware',
    'core.middleware.CabecerasSeguridadMiddleware',
]

ROOT_URLCONF = 'config.urls'

TEMPLATES = [
    {
        'BACKEND': 'django.template.backends.django.DjangoTemplates',
        'DIRS': [BASE_DIR / 'templates'], # Busca plantillas en la carpeta global
        'APP_DIRS': True,
        'OPTIONS': {
            'context_processors': [
                'django.template.context_processors.request',
                'django.contrib.auth.context_processors.auth',
                'django.contrib.messages.context_processors.messages',
                'core.context_processors.configuracion_global',
            ],
        },
    },
]

WSGI_APPLICATION = 'config.wsgi.application'


# Database
DATABASES = {
    'default': dj_database_url.config(
        default=f"sqlite:///{BASE_DIR / 'db.sqlite3'}",
        conn_max_age=600,
        conn_health_checks=True,
    )
}

# Permite iniciar sesión con usuario o con cédula (ver core/backends.py)
AUTHENTICATION_BACKENDS = [
    'core.backends.UsuarioOCedulaBackend',
]

# Password validation
AUTH_PASSWORD_VALIDATORS = [
    {
        'NAME': 'django.contrib.auth.password_validation.UserAttributeSimilarityValidator',
    },
    {
        'NAME': 'django.contrib.auth.password_validation.MinimumLengthValidator',
    },
    {
        'NAME': 'django.contrib.auth.password_validation.CommonPasswordValidator',
    },
    {
        'NAME': 'django.contrib.auth.password_validation.NumericPasswordValidator',
    },
]


# Internationalization (CONFIGURACIÓN PARA ECUADOR)
LANGUAGE_CODE = 'es' # Español
TIME_ZONE = 'America/Guayaquil' # Hora de Ecuador
USE_I18N = True
USE_TZ = True

# Modo navideño (decoración festiva en todas las pantallas y en la imagen de
# horarios; los carnets nunca cambian). "auto": del 1 de diciembre al 6 de
# enero. "si" lo fuerza encendido y "no" lo apaga.
NEXUS_NAVIDAD = os.getenv('NEXUS_NAVIDAD', 'auto').strip().lower()


# Static files (CSS, JavaScript, Images)
STATIC_URL = 'static/'
# Usa os.path.join para evitar problemas de rutas en diferentes sistemas operativos
STATICFILES_DIRS = [os.path.join(BASE_DIR, 'core', 'static')]
STATIC_ROOT = os.path.join(BASE_DIR, 'staticfiles')

# Media files (Fotos de Jugadores, Escudos)
MEDIA_URL = '/media/'
MEDIA_ROOT = os.path.join(BASE_DIR, 'media')

# Configuración de Archivos Estáticos (CSS, JS) para Producción
STATICFILES_STORAGE = 'whitenoise.storage.CompressedManifestStaticFilesStorage'

# Configuración de Fotos (Si existe la variable en Koyeb, usa Cloudinary)
if os.getenv('CLOUDINARY_URL'):
    DEFAULT_FILE_STORAGE = 'cloudinary_storage.storage.MediaCloudinaryStorage'


DEFAULT_AUTO_FIELD = 'django.db.models.BigAutoField'

# --- REDIRECCIONES DE LOGIN ---
LOGIN_URL = 'login'
LOGIN_REDIRECT_URL = 'dashboard'
LOGOUT_REDIRECT_URL = 'login'

# --- GOOGLE SIGN-IN ---
# Crear en https://console.cloud.google.com/apis/credentials (tipo "ID de
# cliente de OAuth" > "Aplicación web"). El botón de Google se oculta solo
# si esta variable no está configurada.
GOOGLE_CLIENT_ID = os.getenv('GOOGLE_CLIENT_ID', '')

# Avisos push (web push). Las claves se generan con: python manage.py generar_claves_push
VAPID_PUBLICA = os.getenv('VAPID_PUBLICA', '')
VAPID_PRIVADA = os.getenv('VAPID_PRIVADA', '')
VAPID_CONTACTO = os.getenv('VAPID_CONTACTO', 'mailto:avisos@nexus-sportops.app')
# Token de las tareas programadas (recordatorios): lo envía el workflow de GitHub Actions.
TAREAS_TOKEN = os.getenv('TAREAS_TOKEN', '')

# Django activa por defecto la cabecera "Cross-Origin-Opener-Policy: same-origin",
# que corta la referencia window.opener entre la ventana emergente de Google y
# esta página. Sin ella, el script de Google Sign-In no puede hacer postMessage
# de vuelta y la ventana emergente se queda en blanco con un error en consola
# ("Cannot read properties of null (reading 'postMessage')"). Este valor sigue
# protegiendo contra ataques de otras páginas, pero permite que las ventanas
# emergentes que ESTA página abre (como la de Google) mantengan la conexión.
SECURE_CROSS_ORIGIN_OPENER_POLICY = "same-origin-allow-popups"

# --- SEGURIDAD: RECUPERACIÓN DE CONTRASEÑA ---
# El link de "olvidé mi contraseña" expira en 1 hora (Django trae 3 días
# por defecto) — una ventana más corta reduce el riesgo si el correo del
# usuario queda expuesto o el link se comparte por error.
PASSWORD_RESET_TIMEOUT = 3600

# --- SEGURIDAD: COOKIES Y HTTPS (solo en producción, DEBUG=False) ---
# En desarrollo local (sin HTTPS) estas banderas romperían el login, por
# eso solo se activan cuando DEBUG está apagado.
if not DEBUG:
    SESSION_COOKIE_SECURE = True
    CSRF_COOKIE_SECURE = True
    SECURE_SSL_REDIRECT = True
    # Render (y la mayoría de PaaS) están detrás de un proxy que termina el
    # TLS y reenvía por HTTP interno — sin esto Django cree que todo es
    # HTTP y entra en un loop de redirects con SECURE_SSL_REDIRECT activo.
    SECURE_PROXY_SSL_HEADER = ('HTTP_X_FORWARDED_PROTO', 'https')
    SECURE_HSTS_SECONDS = 31536000
    SECURE_HSTS_INCLUDE_SUBDOMAINS = True

# --- SEGURIDAD: CABECERAS Y COOKIES (siempre) ---
SESSION_COOKIE_HTTPONLY = True       # el JavaScript no puede leer la sesión
CSRF_COOKIE_HTTPONLY = True          # los formularios usan el campo oculto, no la cookie
SESSION_COOKIE_SAMESITE = 'Lax'
CSRF_COOKIE_SAMESITE = 'Lax'
SECURE_CONTENT_TYPE_NOSNIFF = True
SECURE_REFERRER_POLICY = 'strict-origin-when-cross-origin'
X_FRAME_OPTIONS = 'DENY'             # nadie puede meter el sistema dentro de otra página
SESSION_COOKIE_AGE = 60 * 60 * 24 * 14   # la sesión dura 14 días como máximo
DATA_UPLOAD_MAX_NUMBER_FIELDS = 2000
FILE_UPLOAD_MAX_MEMORY_SIZE = 5 * 1024 * 1024

# Límites de intentos y de visitas (core/limites.py). Se apagan solo al
# correr las pruebas automáticas, que hacen cientos de pedidos seguidos.
import sys as _sys_limites
NEXUS_LIMITES = not (len(_sys_limites.argv) > 1 and _sys_limites.argv[1] == 'test')
# Igual con el paso de «acepta la política» para las cuentas que ya existían.
NEXUS_PEDIR_CONSENTIMIENTO = NEXUS_LIMITES

# Datos del responsable del tratamiento que se muestran en la política de
# privacidad y los términos (LOPDP). Lo que quede vacío no se muestra.
NEXUS_RESPONSABLE = os.getenv('NEXUS_RESPONSABLE', 'Deyvi Rivera, desarrollador y operador de NEXUS SPORTOPS')
NEXUS_RUC = os.getenv('NEXUS_RUC', '')
NEXUS_DIRECCION = os.getenv('NEXUS_DIRECCION', '')
CORREO_PRIVACIDAD = os.getenv('CORREO_PRIVACIDAD', '')

# De dónde sale la IP real del visitante para los límites de intentos.
# Render pone un proxy delante (agrega una entrada a X-Forwarded-For). Si se
# pone Cloudflare delante, activar NEXUS_CONFIAR_CLOUDFLARE=1.
NEXUS_PROXIES_CONFIABLES = int(os.getenv('NEXUS_PROXIES_CONFIABLES', '1' if EN_PRODUCCION else '0'))
NEXUS_CONFIAR_CLOUDFLARE = os.getenv('NEXUS_CONFIAR_CLOUDFLARE') == '1'

# Memoria para los límites de intentos (login, registro, búsquedas). Con un
# solo proceso de gunicorn basta la memoria local; con varios, usar una
# caché compartida (Redis o la base de datos).
# Dos memorias separadas: las visitas (muchísimas claves, una por IP) no
# pueden desplazar a los contadores de contraseñas y registros. Por defecto
# LocMemCache guarda solo 300 claves y borra las viejas al llenarse: con eso
# bastaría visitar desde muchas IP para "olvidar" los fallos de contraseña.
CACHES = {
    'default': {
        'BACKEND': 'django.core.cache.backends.locmem.LocMemCache',
        'LOCATION': 'nexus-general',
        'OPTIONS': {'MAX_ENTRIES': 20000},
    },
    'visitas': {
        'BACKEND': 'django.core.cache.backends.locmem.LocMemCache',
        'LOCATION': 'nexus-visitas',
        'OPTIONS': {'MAX_ENTRIES': 100000, 'CULL_FREQUENCY': 4},
    },
    'seguridad': {
        'BACKEND': 'django.core.cache.backends.locmem.LocMemCache',
        'LOCATION': 'nexus-seguridad',
        'OPTIONS': {'MAX_ENTRIES': 200000, 'CULL_FREQUENCY': 10},
    },
}

# --- CRISPY FORMS (BOOTSTRAP 5) ---
CRISPY_ALLOWED_TEMPLATE_PACKS = "bootstrap5"
CRISPY_TEMPLATE_PACK = "bootstrap5"

# ==========================================
# CONFIGURACIÓN PARA ENVIAR CORREOS (GMAIL)
# ==========================================
# 🔒 Nunca hardcodear credenciales reales aquí — SIEMPRE por variable de
# entorno. Si EMAIL_HOST_PASSWORD no está configurada, se usa la consola
# (los correos se imprimen en la terminal, no se envían de verdad) para
# que el proyecto siga siendo usable en desarrollo sin exponer nada.
#
# Orden de preferencia:
#   1. BREVO_API_KEY      → API web de Brevo por HTTPS (funciona aunque el
#                           servidor bloquee SMTP, como Render gratis).
#   2. EMAIL_HOST_PASSWORD → Gmail por SMTP (contraseña de aplicación).
#   3. Nada               → consola.
# EMAIL_TIMEOUT evita que la página se quede colgada si no hay conexión.
EMAIL_HOST_USER = os.getenv('EMAIL_HOST_USER', 'deyvi2413@gmail.com')
EMAIL_HOST_PASSWORD = os.getenv('EMAIL_HOST_PASSWORD', '')
BREVO_API_KEY = os.getenv('BREVO_API_KEY', '')
EMAIL_TIMEOUT = 10
if BREVO_API_KEY:
    EMAIL_BACKEND = 'core.correo.BrevoBackend'
elif EMAIL_HOST_PASSWORD:
    EMAIL_BACKEND = 'django.core.mail.backends.smtp.EmailBackend'
    EMAIL_HOST = 'smtp.gmail.com'
    EMAIL_PORT = 587
    EMAIL_USE_TLS = True
else:
    EMAIL_BACKEND = 'django.core.mail.backends.console.EmailBackend'
DEFAULT_FROM_EMAIL = os.getenv('DEFAULT_FROM_EMAIL', f'NEXUS SPORTOPS <{EMAIL_HOST_USER}>')

# 💻 CONFIGURACIÓN EN COMPUTADORA LOCAL (DESARROLLO)
# Si existe CLOUDINARY_URL, los archivos (logos, fotos) se suben a Cloudinary
# para que persistan en producción (Render plan gratis usa sqlite en memoria).
# Si no existe la variable, se usan los archivos locales del sistema.
if os.getenv('CLOUDINARY_URL'):
    STORAGES = {
        "default": {
            "BACKEND": "cloudinary_storage.storage.MediaCloudinaryStorage",
        },
        "staticfiles": {
            "BACKEND": "django.contrib.staticfiles.storage.StaticFilesStorage",
        },
    }
else:
    STORAGES = {
        "default": {
            "BACKEND": "django.core.files.storage.FileSystemStorage",
        },
        "staticfiles": {
            "BACKEND": "django.contrib.staticfiles.storage.StaticFilesStorage",
        },
    }