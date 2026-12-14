"""Avisos push: registrar el teléfono, seguir campeonatos o equipos y la tarea
programada que envía los recordatorios de 1 hora antes."""
import hmac
import json
from datetime import timedelta

from django.conf import settings
from django.db import transaction
from django.http import JsonResponse
from django.utils import timezone
from django.views.decorators.csrf import csrf_exempt
from django.views.decorators.http import require_GET, require_POST

from . import notificaciones
from .models import ComplejoDeportivo, Equipo, Partido, Seguimiento, SuscripcionPush, Torneo

VENTANA_RECORDATORIO = (timedelta(minutes=55), timedelta(minutes=65))
DIAS_AVISO_PLAN = 3


def _json(request):
    try:
        return json.loads(request.body or b'{}')
    except ValueError:
        return {}


@require_GET
def clave(request):
    return JsonResponse({'clave': settings.VAPID_PUBLICA or None})


@require_POST
def suscribir(request):
    """Guarda (o actualiza) el teléfono. Queda a nombre de quien tiene la sesión
    abierta; sin sesión queda anónimo y solo recibe lo que sigue."""
    d = _json(request)
    endpoint, llaves = str(d.get('endpoint') or ''), d.get('keys') or {}
    if not endpoint.startswith('https://') or len(endpoint) > 600 or not llaves.get('p256dh') or not llaves.get('auth'):
        return JsonResponse({'error': 'Suscripción inválida.'}, status=400)
    usuario = request.user if request.user.is_authenticated else None
    SuscripcionPush.objects.update_or_create(endpoint=endpoint, defaults={
        'p256dh': str(llaves['p256dh'])[:200], 'auth': str(llaves['auth'])[:100], 'usuario': usuario})
    return JsonResponse({'ok': True})


@require_POST
def seguir(request):
    """Alterna seguir un campeonato o un equipo desde este teléfono."""
    d = _json(request)
    sub = SuscripcionPush.objects.filter(endpoint=str(d.get('endpoint') or '')).first()
    if sub is None:
        return JsonResponse({'error': 'Primero activa los avisos en este teléfono.'}, status=400)
    if d.get('torneo'):
        objetivo = {'torneo': Torneo.objects.filter(id=d['torneo']).first()}
    elif d.get('equipo'):
        objetivo = {'equipo': Equipo.objects.filter(id=d['equipo']).first()}
    else:
        objetivo = {}
    if not objetivo or None in objetivo.values():
        return JsonResponse({'error': 'No existe.'}, status=404)
    with transaction.atomic():
        borrados, _ = Seguimiento.objects.filter(suscripcion=sub, **objetivo).delete()
        if not borrados:
            Seguimiento.objects.get_or_create(suscripcion=sub, **objetivo)
    return JsonResponse({'siguiendo': not borrados})


@require_GET
def estado_seguimiento(request):
    """¿Este teléfono sigue este campeonato? (para pintar el botón)."""
    sub = SuscripcionPush.objects.filter(endpoint=request.GET.get('endpoint', '')).first()
    torneo = request.GET.get('torneo')
    siguiendo = bool(sub and torneo and torneo.isdigit() and Seguimiento.objects.filter(suscripcion=sub, torneo_id=torneo).exists())
    return JsonResponse({'siguiendo': siguiendo})


@csrf_exempt
@require_POST
def tareas_recordatorios(request):
    """La despierta un workflow de GitHub Actions cada 10 minutos."""
    token = settings.TAREAS_TOKEN
    if not token or not hmac.compare_digest(request.headers.get('X-Tarea-Token', ''), token):
        return JsonResponse({'error': 'No autorizado.'}, status=403)
    ahora = timezone.now()
    recordatorios = 0
    candidatos = Partido.objects.filter(estado='PROG', recordatorio_enviado=False,
                                        fecha_hora__gte=ahora + VENTANA_RECORDATORIO[0],
                                        fecha_hora__lte=ahora + VENTANA_RECORDATORIO[1])
    for p in candidatos.select_related('equipo_local', 'equipo_visita'):
        with transaction.atomic():
            # Se marca con un update condicionado: si dos llamadas se cruzan, solo una avisa.
            if Partido.objects.filter(id=p.id, recordatorio_enviado=False).update(recordatorio_enviado=True):
                notificaciones.recordatorio(p)
                recordatorios += 1
    planes = 0
    vence = timezone.localtime(ahora).date() + timedelta(days=DIAS_AVISO_PLAN)
    for c in ComplejoDeportivo.objects.filter(fecha_vencimiento=vence, es_demo=False).exclude(aviso_vencimiento=vence):
        with transaction.atomic():
            if ComplejoDeportivo.objects.filter(id=c.id).exclude(aviso_vencimiento=vence).update(aviso_vencimiento=vence):
                notificaciones.plan_por_vencer(c)
                planes += 1
    from .models import limpiar_trazabilidad_vieja
    limpiar_trazabilidad_vieja()
    return JsonResponse({'recordatorios': recordatorios, 'planes': planes})
