"""Avisos push de NEXUS.

- Salen después del commit (`transaction.on_commit`): nunca se avisa algo que
  luego se revirtió.
- Se envían en segundo plano para no demorar la respuesta a quien hizo el
  cambio.
- Si no hay claves VAPID configuradas o falta `pywebpush`, no se envía nada y
  todo lo demás sigue igual.
- Lo que va en el aviso es lo mismo que ya es público (nombres de equipos,
  marcador) o es del propio destinatario: nunca cédulas, teléfonos ni montos
  de otros."""
import json
import logging
import threading

from django.conf import settings
from django.db import connection, transaction
from django.db.models import Q
from django.utils import timezone

logger = logging.getLogger(__name__)
EN_HILO = True          # las pruebas lo apagan para enviar en el mismo hilo


# Solo se envía a los servicios de avisos de los navegadores. Así nadie puede
# registrar una dirección cualquiera para que el servidor le haga peticiones.
SERVICIOS_PUSH = ('fcm.googleapis.com', 'updates.push.services.mozilla.com', 'push.services.mozilla.com',
                  'web.push.apple.com', 'notify.windows.com')


def destino_valido(endpoint):
    from urllib.parse import urlparse
    try:
        u = urlparse(str(endpoint or ''))
    except ValueError:
        return False
    host = (u.hostname or '').rstrip('.').lower()
    return (u.scheme == 'https' and len(str(endpoint)) <= 600 and u.port in (None, 443)
            and any(host == h or host.endswith('.' + h) for h in SERVICIOS_PUSH))


def configurado():
    return bool(getattr(settings, 'VAPID_PUBLICA', '') and getattr(settings, 'VAPID_PRIVADA', ''))


def _webpush():
    try:
        from pywebpush import WebPushException, webpush
    except ImportError:          # sin la dependencia instalada no se envía nada
        return None, None
    return webpush, WebPushException


def _enviar_a(subs, datos):
    """subs: [(id, endpoint, p256dh, auth)]. Borra las que ya no existen."""
    from .models import SuscripcionPush
    webpush, WebPushException = _webpush()
    if webpush is None:
        return
    muertas = []
    cuerpo = json.dumps(datos)
    for sid, endpoint, p256dh, auth in subs:
        if not destino_valido(endpoint):
            muertas.append(sid)
            continue
        try:
            webpush(subscription_info={'endpoint': endpoint, 'keys': {'p256dh': p256dh, 'auth': auth}},
                    data=cuerpo, vapid_private_key=settings.VAPID_PRIVADA,
                    vapid_claims={'sub': settings.VAPID_CONTACTO}, ttl=3600, timeout=10)
        except WebPushException as e:
            estado = getattr(getattr(e, 'response', None), 'status_code', None)
            if estado in (404, 410):
                muertas.append(sid)
            else:
                logger.warning("Aviso push no enviado (%s)", estado)
        except Exception:        # red caída o servicio lento: se pierde ese aviso, nada más
            logger.warning("Aviso push no enviado", exc_info=True)
    if muertas:
        SuscripcionPush.objects.filter(id__in=muertas).delete()


def _en_segundo_plano(subs, datos):
    try:
        _enviar_a(subs, datos)
    finally:
        connection.close()


def suscripciones(usuarios=(), equipos=(), torneos=()):
    from .models import SuscripcionPush
    filtro = Q(pk__in=[])
    usuarios = [u for u in usuarios if u is not None]
    if usuarios:
        filtro |= Q(usuario__in=usuarios)
    if equipos:
        filtro |= Q(seguimientos__equipo__in=equipos)
    if torneos:
        filtro |= Q(seguimientos__torneo__in=torneos)
    return SuscripcionPush.objects.filter(filtro).distinct()


def notificar(titulo, cuerpo, url='/', usuarios=(), equipos=(), torneos=(), etiqueta=None):
    """Programa un aviso para cuando se confirme la transacción actual."""
    if not configurado():
        return
    datos = {'titulo': titulo[:80], 'cuerpo': cuerpo[:180], 'url': url}
    if etiqueta:
        datos['etiqueta'] = etiqueta
    usuarios, equipos, torneos = list(usuarios), list(equipos), list(torneos)

    def despachar():
        subs = list(suscripciones(usuarios, equipos, torneos).values_list('id', 'endpoint', 'p256dh', 'auth'))
        if not subs:
            return
        if EN_HILO:
            threading.Thread(target=_en_segundo_plano, args=(subs, datos), daemon=True).start()
        else:
            _enviar_a(subs, datos)
    transaction.on_commit(despachar)


# ---------------------------------------------------------------------------
# A quién
# ---------------------------------------------------------------------------

def administradores(complejo):
    """Dueño y staff (ORG) de una cancha."""
    from django.contrib.auth.models import User
    return list(User.objects.filter(Q(id=complejo.organizador_id) |
                                    Q(roles_cancha__complejo=complejo, roles_cancha__rol='ORG')).distinct())


def _dirigentes(*equipos):
    return [e.dirigente for e in equipos if e is not None and e.dirigente_id]


def _hora(fecha):
    dias = ['lun', 'mar', 'mié', 'jue', 'vie', 'sáb', 'dom']
    f = timezone.localtime(fecha)
    return f"{dias[f.weekday()]} {f:%d/%m %H:%M}"


def _ruta(nombre, *args):
    from django.urls import reverse
    return reverse(nombre, args=args)


# ---------------------------------------------------------------------------
# Avisos
# ---------------------------------------------------------------------------

def _del_partido(p, titulo, cuerpo, etiqueta):
    notificar(titulo, cuerpo, url=_ruta('ver_campeonato', p.torneo_id),
              usuarios=_dirigentes(p.equipo_local, p.equipo_visita),
              equipos=[p.equipo_local_id, p.equipo_visita_id], torneos=[p.torneo_id],
              etiqueta=f'partido-{p.id}-{etiqueta}')


def partido_en_vivo(p):
    _del_partido(p, 'Empezó el partido', f'{p.equipo_local.nombre} vs {p.equipo_visita.nombre} ya está en juego.', 'vivo')


def partido_final(p):
    if p.estado == 'WO':
        cuerpo = f'{p.equipo_local.nombre} vs {p.equipo_visita.nombre} terminó por W.O.'
    else:
        cuerpo = f'{p.equipo_local.nombre} {p.goles_local}-{p.goles_visita} {p.equipo_visita.nombre}'
        if p.hubo_penales:
            cuerpo += f' (penales {p.penales_local}-{p.penales_visita})'
    _del_partido(p, 'Resultado final', cuerpo, 'final')


def partido_programado(p):
    _del_partido(p, 'Partido programado',
                 f'{p.equipo_local.nombre} vs {p.equipo_visita.nombre}, {_hora(p.fecha_hora)}.', 'hora')


def recordatorio(p):
    _del_partido(p, 'Tu partido empieza en 1 hora',
                 f'{p.equipo_local.nombre} vs {p.equipo_visita.nombre}, {timezone.localtime(p.fecha_hora):%H:%M}.',
                 'recordatorio')


def nueva_solicitud(equipo):
    notificar('Nueva solicitud de inscripción', f'{equipo.nombre} quiere entrar a {equipo.torneo.nombre}.',
              url=_ruta('gestionar_solicitudes'), usuarios=administradores(equipo.torneo.complejo),
              etiqueta=f'solicitud-{equipo.id}')


def inscripcion_resuelta(equipo):
    aprobada = equipo.estado_inscripcion == 'APROBADO'
    notificar('Inscripción aprobada' if aprobada else 'Inscripción rechazada',
              f'{equipo.nombre} ya juega {equipo.torneo.nombre}.' if aprobada
              else f'{equipo.nombre} no fue aceptado en {equipo.torneo.nombre}. Revisa el motivo en la app.',
              url='/', usuarios=_dirigentes(equipo), etiqueta=f'inscripcion-{equipo.id}')


def sancion_nueva(s):
    if s.tipo == 'INSCRIPCION':
        return
    if s.jugador_id:
        cuerpo = f'{s.jugador.nombres} ({s.equipo.nombre}): {s.get_tipo_display().lower()}.'
    else:
        cuerpo = f'Multa para {s.equipo.nombre}: {s.descripcion or s.get_tipo_display()}.'
    notificar('Nueva sanción' if s.jugador_id else 'Multa pendiente', cuerpo, url=_ruta('mis_finanzas_equipo'),
              usuarios=_dirigentes(s.equipo), etiqueta=f'sancion-{s.id}')


def plan_por_vencer(complejo):
    notificar('Tu plan vence en 3 días',
              f'El plan de {complejo.nombre} vence el {complejo.fecha_vencimiento:%d/%m}. Renuévalo para no perder el acceso.',
              url='/', usuarios=administradores(complejo), etiqueta=f'plan-{complejo.id}')


def avisar_revision(partido):
    """Hay cambios de planilla por revisar (al dueño y al staff)."""
    notificar('Cambios por revisar', f'La planilla de {partido.equipo_local.nombre} vs {partido.equipo_visita.nombre} '
              'recibió cambios de un teléfono que ya no la tenía.', url=_ruta('planillas_cancha'),
              usuarios=administradores(partido.torneo.complejo), etiqueta=f'revision-{partido.id}')


def avisar_planilla_forzada(partido, por, anterior=None):
    """La planilla pasó a otro dispositivo: se avisa a quien la tenía."""
    if anterior is None:
        return
    notificar('Tu planilla pasó a otro dispositivo',
              f'{por.get_username()} tomó la planilla de {partido.equipo_local.nombre} vs {partido.equipo_visita.nombre}.',
              url=_ruta('gestionar_vocalia', partido.id), usuarios=[anterior], etiqueta=f'planilla-{partido.id}')
