"""Límites de intentos contra ataques de fuerza bruta, registros masivos y
scraping. Cuentan en la caché de Django por ventana de tiempo: si alguien
pasa el máximo, recibe un aviso y debe esperar.

    if superado(request, 'login-ip', maximo=10, ventana=300):
        ...  # demasiados intentos

No reemplazan a un firewall o a Cloudflare delante del servidor, pero
cortan el abuso más común sin depender de servicios externos."""
import hashlib
import time

from django.core.cache import caches


def ip_cliente(request):
    """IP de quien hace la petición, sin creer lo que el propio visitante
    pueda inventar en las cabeceras.

    - CF-Connecting-IP solo vale si Cloudflare está delante del servidor
      (NEXUS_CONFIAR_CLOUDFLARE=1): Cloudflare la reescribe siempre.
    - De X-Forwarded-For se toma la entrada que agregó el último proxy de
      confianza (Render agrega una), contando desde la derecha. Las de la
      izquierda las puede escribir cualquiera."""
    from django.conf import settings
    if getattr(settings, 'NEXUS_CONFIAR_CLOUDFLARE', False):
        valor = request.META.get('HTTP_CF_CONNECTING_IP', '').strip()
        if valor:
            return valor
    proxies = getattr(settings, 'NEXUS_PROXIES_CONFIABLES', 0)
    partes = [x.strip() for x in request.META.get('HTTP_X_FORWARDED_FOR', '').split(',') if x.strip()]
    if proxies and len(partes) >= proxies:
        return partes[-proxies]
    return request.META.get('REMOTE_ADDR', '') or 'desconocida'


def clave_ip_cliente(request):
    """IP para los CONTADORES de límites (IPv6 agrupada por bloque /64).
    Para guardar como prueba (consentimientos) se usa ip_cliente: exacta."""
    return _agrupar(ip_cliente(request))


def _agrupar(ip):
    """Con IPv6 cada conexión recibe millones de direcciones (un bloque /64):
    se cuentan como una sola para que no baste cambiar de dirección."""
    import ipaddress
    try:
        dir_ip = ipaddress.ip_address(ip)
    except ValueError:
        return ip
    if dir_ip.version == 6:
        if dir_ip.ipv4_mapped:
            return str(dir_ip.ipv4_mapped)
        return str(ipaddress.ip_network(f'{dir_ip}/64', strict=False))
    return str(dir_ip)


def _clave(nombre, valor, ventana):
    bloque = int(time.time() // ventana)
    huella = hashlib.sha256(str(valor).encode()).hexdigest()[:24]
    return f"limite:{nombre}:{huella}:{bloque}"


def _memoria(nombre):
    """Las visitas van en su propia memoria; todo lo demás (contraseñas,
    registros, correos, cédulas) en la de seguridad, que no se desborda."""
    return caches['visitas' if nombre.startswith('visitas') else 'seguridad']


def contar(nombre, valor, ventana):
    """Suma un intento y devuelve cuántos van en esta ventana."""
    memoria, clave = _memoria(nombre), _clave(nombre, valor, ventana)
    if memoria.add(clave, 1, ventana + 5):
        return 1
    try:
        return memoria.incr(clave)
    except ValueError:  # la clave venció justo entre add e incr
        memoria.add(clave, 1, ventana + 5)
        return 1


def intentos(nombre, valor, ventana):
    return _memoria(nombre).get(_clave(nombre, valor, ventana), 0)


def superado(request, nombre, maximo, ventana, valor=None, sumar=True):
    """True si este visitante (o `valor`, por ejemplo un usuario) ya pasó
    `maximo` intentos en `ventana` segundos."""
    from django.conf import settings
    if not getattr(settings, 'NEXUS_LIMITES', True):
        return False  # apagados en las pruebas automáticas (salvo las que los prueban)
    valor = clave_ip_cliente(request) if valor is None else valor
    if sumar:
        return contar(nombre, valor, ventana) > maximo   # este intento ya va contado
    return intentos(nombre, valor, ventana) >= maximo   # solo se consulta: llegó al tope
