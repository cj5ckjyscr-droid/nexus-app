from django import template
from django.core.files.storage import default_storage

register = template.Library()


@register.filter
def url_archivo(nombre):
    """URL pública de un archivo guardado (sirve con almacenamiento local o
    Cloudinary) a partir de su nombre, p. ej. el escudo que llega en un
    .values(). Vacío si no hay archivo."""
    if not nombre:
        return ''
    try:
        return default_storage.url(str(nombre))
    except Exception:
        return ''


@register.filter
def iniciales(nombre):
    partes = str(nombre or '').split()
    return ''.join(p[0] for p in partes[:2]).upper()


# Palabras que casi todas las canchas llevan: no sirven para distinguirlas.
_GENERICAS_CANCHA = {'cancha', 'canchas', 'complejo', 'estadio', 'coliseo', 'club', 'centro', 'deportivo',
                     'la', 'el', 'los', 'las', 'de', 'del', 'y'}


@register.filter
def iniciales_cancha(nombre):
    """«Cancha "El Chulo"» -> EC, «Cancha Valle Hermoso 2» -> VH. Solo letras;
    si todo es genérico, se usan las primeras palabras tal cual."""
    import re
    palabras = re.findall(r"[^\W\d_]+", str(nombre or ''))
    utiles = [p for p in palabras if p.lower() not in _GENERICAS_CANCHA]
    if len(utiles) < 2 and len(palabras) >= 2:
        # «Cancha "El Chulo"»: el nombre propio es lo que sigue a la palabra genérica
        sin_tipo = [p for p in palabras if p.lower() not in {'cancha', 'canchas', 'complejo', 'estadio', 'coliseo'}]
        utiles = sin_tipo if len(sin_tipo) >= 2 else palabras
    if not utiles:  # «Cancha 5»: también valen los números
        utiles = re.findall(r"\w+", str(nombre or ''))
    return ''.join(p[0] for p in utiles[:2]).upper()
