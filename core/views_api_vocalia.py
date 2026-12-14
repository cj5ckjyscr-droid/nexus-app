"""API de la vocalía que funciona sin internet: estado del partido, planilla
por dispositivo y subida de eventos."""
import json
from datetime import datetime

from django.contrib.auth.decorators import login_required
from django.http import JsonResponse
from django.shortcuts import get_object_or_404
from django.utils import timezone
from django.views.decorators.http import require_GET, require_POST

from .models import BitacoraPlanilla, Partido, PlanillaPartido
from .services import planilla, vocalia
from .views import rol_en_complejo, verificar_acceso_partido

MAX_LOTE = 100
SIN_SENAL_PARA_REGISTRAR = 60   # segundos


def _partido(request, partido_id):
    p = get_object_or_404(Partido.objects.select_related('torneo__complejo', 'equipo_local', 'equipo_visita'), id=partido_id)
    return p if verificar_acceso_partido(request.user, p) else None


def _json(request):
    try:
        datos = json.loads(request.body or b'{}')
        return datos if isinstance(datos, dict) else {}
    except (ValueError, UnicodeDecodeError):
        return {}


def _texto(v, largo):
    return str(v or '')[:largo]


def _info_planilla(p, dispositivo):
    pl = PlanillaPartido.objects.filter(partido=p).select_related('usuario').first()
    if pl is None:
        return None
    mia = pl.dispositivo_id == dispositivo
    datos = {
        'es_mia': mia,
        'etiqueta': pl.etiqueta,
        'quien': (pl.usuario.get_full_name() or pl.usuario.username) if pl.usuario else '',
        'ultimo_latido': pl.ultimo_latido.isoformat(),
        'pendientes': pl.pendientes,
    }
    if mia:
        datos['turno'] = str(pl.turno)
    return datos


def _sin_permiso():
    return JsonResponse({'error': 'No tienes acceso a esta vocalía.'}, status=403)


@login_required
@require_GET
def estado(request, partido_id):
    p = _partido(request, partido_id)
    if p is None:
        return _sin_permiso()
    dispositivo = _texto(request.GET.get('dispositivo'), 36)
    return JsonResponse({'estado': vocalia.estado_partido(p), 'planilla': _info_planilla(p, dispositivo),
                         'puede_forzar': rol_en_complejo(request.user, p.torneo.complejo) == 'ORG'})


@login_required
@require_POST
def accion_planilla(request, partido_id):
    p = _partido(request, partido_id)
    if p is None:
        return _sin_permiso()
    d = _json(request)
    accion = d.get('accion')
    dispositivo = _texto(d.get('dispositivo'), 36)
    etiqueta = _texto(d.get('etiqueta'), 80)
    if not dispositivo:
        return JsonResponse({'error': 'Falta el dispositivo.'}, status=400)
    if p.estado in vocalia.CERRADOS and accion in ('tomar', 'traer', 'forzar'):
        return JsonResponse({'ok': False, 'error': 'El partido ya está finalizado.', 'planilla': None})
    ok = True
    if accion == 'tomar':
        _, ok = planilla.tomar(p, dispositivo, etiqueta, request.user)
    elif accion == 'latido':
        planilla.latido(p, dispositivo, d.get('turno'), d.get('pendientes'))
    elif accion == 'soltar':
        ok = planilla.soltar(p, dispositivo, d.get('pendientes'))
    elif accion == 'traer':
        ok = planilla.traer(p, dispositivo, etiqueta, request.user)
    elif accion == 'forzar':
        if rol_en_complejo(request.user, p.torneo.complejo) != 'ORG':
            return JsonResponse({'error': 'Solo el dueño o el staff de la cancha pueden pasar la planilla.'}, status=403)
        previa = PlanillaPartido.objects.filter(partido=p).select_related('usuario').first()
        planilla.forzar(p, dispositivo, etiqueta, request.user, por=request.user)
        if previa and previa.dispositivo_id != dispositivo:
            from .notificaciones import avisar_planilla_forzada
            avisar_planilla_forzada(p, request.user, previa.usuario)
    else:
        return JsonResponse({'error': 'Acción desconocida.'}, status=400)
    return JsonResponse({'ok': ok, 'planilla': _info_planilla(p, dispositivo)})


def _a_revision(p, request, dispositivo, eventos):
    """Eventos de un dispositivo que ya no tiene la planilla: no se aplican,
    quedan para que el dueño, el staff o soporte decidan."""
    ya = set()
    for b in BitacoraPlanilla.objects.filter(partido=p, tipo='EN_REVISION', resuelto=False):
        ya.update(e.get('codigo') for e in b.detalle.get('eventos', []))
    nuevos = [e for e in eventos if e.get('codigo') not in ya]
    if nuevos:
        BitacoraPlanilla.objects.create(partido=p, tipo='EN_REVISION', usuario=request.user, dispositivo=dispositivo,
                                        resuelto=False, detalle={'eventos': nuevos})
        from .notificaciones import avisar_revision
        avisar_revision(p)
    return [{'codigo': e.get('codigo'), 'resultado': 'en_revision',
             'motivo': 'Este teléfono ya no tenía la planilla. El dueño de la cancha revisará este cambio.'} for e in eventos]


@login_required
@require_POST
def subir_eventos(request, partido_id):
    p = _partido(request, partido_id)
    if p is None:
        return _sin_permiso()
    d = _json(request)
    eventos = [e for e in (d.get('eventos') or [])[:MAX_LOTE] if isinstance(e, dict)]
    dispositivo = _texto(d.get('dispositivo'), 36)
    etiqueta = _texto(d.get('etiqueta'), 80) or dispositivo
    if eventos and not planilla.es_vigente(p, dispositivo, d.get('turno')):
        resultados = _a_revision(p, request, etiqueta, eventos)
    else:
        resultados = [vocalia.aplicar_evento(p, e, request.user) for e in eventos]
        rechazados = [r for r in resultados if r['resultado'] == 'rechazado']
        for r in rechazados:
            BitacoraPlanilla.objects.create(partido=p, tipo='RECHAZADO', usuario=request.user, dispositivo=etiqueta,
                                            detalle={'codigo': r['codigo'], 'motivo': r.get('motivo', '')})
        _registrar_sin_senal(p, request, etiqueta, d.get('desconectado_desde'), resultados)
    p.refresh_from_db()
    return JsonResponse({'resultados': resultados, 'estado': vocalia.estado_partido(p),
                         'planilla': _info_planilla(p, dispositivo)})


def _registrar_sin_senal(p, request, etiqueta, desde, resultados):
    """Solo se anota la subida si venía de más de un minuto sin señal."""
    if not desde or not resultados:
        return
    try:
        inicio = datetime.fromisoformat(str(desde).replace('Z', '+00:00'))
    except ValueError:
        return
    segundos = (timezone.now() - inicio).total_seconds()
    if segundos < SIN_SENAL_PARA_REGISTRAR:
        return
    BitacoraPlanilla.objects.create(partido=p, tipo='SINCRONIZADO', usuario=request.user, dispositivo=etiqueta, detalle={
        'eventos': len(resultados),
        'minutos_sin_senal': round(segundos / 60),
        'repetidos': sum(1 for r in resultados if r['resultado'] == 'ya_estaba'),
        'rechazados': sum(1 for r in resultados if r['resultado'] == 'rechazado'),
    })
