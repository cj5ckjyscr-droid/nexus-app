"""Planillas de vocalía: lo que el dueño, el staff o soporte necesitan para ver
y resolver problemas (qué dispositivo lleva cada partido, cambios que quedaron
en revisión, rechazos y subidas tras un rato sin señal)."""
from django.contrib import messages
from django.contrib.auth.decorators import login_required
from django.db import transaction
from django.http import Http404
from django.shortcuts import get_object_or_404, redirect, render
from django.views.decorators.http import require_POST

from .models import BitacoraPlanilla, Jugador, Partido, PlanillaPartido
from .services import planilla
from .services import vocalia
from .views import obtener_mi_complejo, rol_en_complejo

NOMBRES = {
    'ASIS_ENTRA': 'Ingresó a la cancha', 'ASIS_SALE': 'Salió de la planilla', 'GOL': 'Gol', 'TA': 'Amarilla',
    'TR': 'Roja directa', 'STAR': 'Figura', 'QUITAR': 'Corrección', 'ACTA': 'Acta',
}


def _complejo(request):
    """Cancha que administra quien entra, o una redirección si no puede."""
    if request.user.is_superuser:
        c = obtener_mi_complejo(request.user)
        return (c, None) if c else (None, redirect('gestionar_canchas_saas'))
    c = obtener_mi_complejo(request.user)
    if c is None or rol_en_complejo(request.user, c) != 'ORG':
        return None, redirect('dashboard')
    return c, None


def _describir(eventos, partido):
    ids = {e.get('jugador') for e in eventos if e.get('jugador')}
    nombres = dict(Jugador.objects.filter(id__in=ids, equipo_id__in=[partido.equipo_local_id, partido.equipo_visita_id])
                   .values_list('id', 'nombres'))
    filas = []
    for e in eventos:
        tipo = e.get('tipo')
        texto = NOMBRES.get(tipo, tipo or '')
        if tipo == 'QUITAR':
            texto = 'Quitar ' + NOMBRES.get((e.get('datos') or {}).get('tipo'), '').lower()
        if tipo == 'ACTA':
            texto = 'Cerrar el acta' if (e.get('datos') or {}).get('finalizar') else 'Guardar el acta'
        filas.append({'codigo': e.get('codigo'), 'texto': texto, 'jugador': nombres.get(e.get('jugador'), '')})
    return filas


@login_required
def planillas_cancha(request):
    c, salida = _complejo(request)
    if salida:
        return salida
    revisiones = list(BitacoraPlanilla.objects.filter(partido__torneo__complejo=c, tipo='EN_REVISION', resuelto=False)
                      .select_related('partido__equipo_local', 'partido__equipo_visita', 'usuario').order_by('fecha'))
    for r in revisiones:
        r.filas = _describir(r.detalle.get('eventos', []), r.partido)
    abiertas = (PlanillaPartido.objects.filter(partido__torneo__complejo=c)
                .exclude(partido__estado__in=['JUG', 'WO'])
                .select_related('partido__equipo_local', 'partido__equipo_visita', 'usuario').order_by('-ultimo_latido'))
    historial = (BitacoraPlanilla.objects.filter(partido__torneo__complejo=c).exclude(tipo='EN_REVISION')
                 .select_related('partido__equipo_local', 'partido__equipo_visita', 'usuario')[:60])
    return render(request, 'core/planillas_soporte.html', {
        'cancha': c, 'revisiones': revisiones, 'abiertas': abiertas, 'historial': historial,
    })


def _revision_de_mi_cancha(request, bitacora_id):
    c, salida = _complejo(request)
    if salida:
        raise Http404
    return get_object_or_404(BitacoraPlanilla.objects.select_for_update(), id=bitacora_id, tipo='EN_REVISION',
                             partido__torneo__complejo=c)


@login_required
@require_POST
def resolver_revision(request, bitacora_id):
    """Aplica (una sola vez, por código) los cambios elegidos o los descarta."""
    with transaction.atomic():
        rev = _revision_de_mi_cancha(request, bitacora_id)
        if rev.resuelto:
            messages.info(request, "Esa revisión ya estaba resuelta.")
            return redirect('planillas_cancha')
        eventos = rev.detalle.get('eventos', [])
        elegidos = set(request.POST.getlist('codigos'))
        aplicados = rechazados = 0
        motivos = []
        if request.POST.get('accion') == 'aplicar':
            for e in eventos:
                if request.POST.get('todo') or e.get('codigo') in elegidos:
                    r = vocalia.aplicar_evento(rev.partido, e, request.user)
                    if r['resultado'] == 'aplicado':
                        aplicados += 1
                    elif r['resultado'] == 'rechazado' or r.get('rechazado'):
                        rechazados += 1
                        motivos.append(r.get('motivo', ''))
        descartados = len(eventos) - aplicados - rechazados
        rev.resuelto = True
        rev.save(update_fields=['resuelto'])
        BitacoraPlanilla.objects.create(partido=rev.partido, tipo='RESUELTO', usuario=request.user,
                                        detalle={'revision': rev.id, 'aplicados': aplicados,
                                                 'rechazados': rechazados, 'descartados': descartados})
    if aplicados:
        messages.success(request, f"Se aplicaron {aplicados} cambios al partido {rev.partido}.")
    if rechazados:
        messages.warning(request, f"{rechazados} no se pudieron aplicar: {motivos[0]}")
    if not aplicados and not rechazados:
        messages.info(request, "Revisión cerrada sin aplicar cambios.")
    return redirect('planillas_cancha')


@login_required
@require_POST
def liberar_planilla(request, partido_id):
    """Deja la planilla libre para que cualquier vocal la tome."""
    c, salida = _complejo(request)
    if salida:
        raise Http404
    p = get_object_or_404(Partido, id=partido_id, torneo__complejo=c)
    pl = PlanillaPartido.objects.filter(partido=p).first()
    if pl:
        BitacoraPlanilla.objects.create(partido=p, tipo='SOLTADA', usuario=request.user, dispositivo=pl.etiqueta[:80],
                                        detalle={'liberada_por': request.user.get_username(), 'pendientes': pl.pendientes})
        planilla.liberar(p)
        messages.success(request, f"La planilla de {p} quedó libre.")
    return redirect('planillas_cancha')
