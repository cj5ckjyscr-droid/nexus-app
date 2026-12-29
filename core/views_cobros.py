"""Panel SaaS: cobro de las mensualidades de las canchas. La lógica de fechas
y de activación está en core/cobros.py."""
from django.contrib import messages
from django.db.models import Count, Max, Q, Sum
from django.shortcuts import get_object_or_404, redirect, render
from django.utils import timezone
from django.views.decorators.http import require_POST

from .cobros import CobroInvalido, anular_pago, estado_cobro, registrar_pago
from .forms import CobroMensualidadForm
from .models import ComplejoDeportivo, PagoSuscripcionSaaS
from .views import numero_whatsapp, paginar_lista, superadmin_requerido


def _mensaje_pago(pago):
    c = pago.complejo
    cubre = f"cubierta del {pago.periodo_desde:%d/%m/%Y} al {pago.periodo_hasta:%d/%m/%Y}"
    if c.suspendida_desde:
        return messages.WARNING, (f"Pago N.º {pago.id:04d} guardado: {c.nombre} queda {cubre}, pero sigue suspendida "
                                  "porque la suspendiste a mano.")
    if not c.activo:
        return messages.WARNING, (f"Pago N.º {pago.id:04d} guardado: {c.nombre} queda {cubre}. Ese período ya pasó, "
                                  "así que sigue suspendida hasta que pague el mes actual.")
    return messages.SUCCESS, f"Pago N.º {pago.id:04d} guardado: {c.nombre} queda {cubre} y activa."


@superadmin_requerido
def cobros_saas(request):
    hoy = timezone.localdate()
    if request.method == 'POST':
        form = CobroMensualidadForm(request.POST)
        if form.is_valid():
            d = form.cleaned_data
            try:
                pago = registrar_pago(
                    cancha=d['complejo'], meses=d['meses'], monto=d['monto'], fecha_pago=d['fecha_pago'],
                    metodo=d['metodo'], referencia=d['referencia'], observacion=d['observacion'],
                    usuario=request.user, reactivar=d['reactivar'],
                )
            except CobroInvalido as e:
                form.add_error(None, str(e))
            else:
                nivel, texto = _mensaje_pago(pago)
                messages.add_message(request, nivel, texto)
                return redirect(f"{request.path}?ver={pago.complejo_id}")
    else:
        inicial = {}
        if (request.GET.get('cancha') or '').isdigit():
            inicial['complejo'] = request.GET['cancha']
        form = CobroMensualidadForm(initial=inicial)

    # Canchas ordenadas por lo urgente: vencidas, por vencer, sin pagar nunca…
    canchas = list(ComplejoDeportivo.objects.filter(es_demo=False).select_related('plan', 'organizador').order_by('nombre'))
    from urllib.parse import quote
    for c in canchas:
        c.cobro = estado_cobro(c, hoy)
        numero = numero_whatsapp(c.telefono_contacto)
        if numero and c.plan and c.cobro['clave'] in ('vencida', 'por-vencer', 'sin-fecha'):
            nombre = c.organizador.first_name or c.nombre
            if c.fecha_vencimiento:
                cuando = ('venció el ' if c.fecha_vencimiento < hoy else 'vence el ') + c.fecha_vencimiento.strftime('%d/%m/%Y')
            else:
                cuando = 'está pendiente'
            texto = (f"Hola {nombre}, te saluda NEXUS SPORTOPS. La mensualidad de {c.nombre} "
                     f"({c.plan.nombre}, ${c.plan.precio_mensual}) {cuando}. ¿Nos confirmas el pago? Gracias.")
            c.wsp = f"https://wa.me/{numero}?text={quote(texto)}"

    canchas.sort(key=lambda c: (c.cobro['orden'], c.fecha_vencimiento or hoy))
    pendientes = [c for c in canchas if c.cobro['clave'] in ('vencida', 'por-vencer', 'sin-fecha') and c.plan]

    validos = PagoSuscripcionSaaS.objects.filter(complejo__es_demo=False, anulado=False)
    inicio_mes = hoy.replace(day=1)
    del_mes = validos.filter(fecha_pago__gte=inicio_mes).aggregate(total=Sum('monto'), n=Count('id'))

    pagos = (PagoSuscripcionSaaS.objects.filter(complejo__es_demo=False)
             .select_related('complejo', 'plan', 'registrado_por', 'anulado_por').order_by('-fecha_pago', '-id'))
    ver = request.GET.get('ver', '')
    if ver.isdigit():
        pagos = pagos.filter(complejo_id=ver)
    estado = request.GET.get('estado', '')
    if estado == 'anulados':
        pagos = pagos.filter(anulado=True)
    elif estado != 'todos':
        pagos = pagos.filter(anulado=False)
    total_lista = pagos.filter(anulado=False).aggregate(t=Sum('monto'))['t'] or 0
    ultimos = set(PagoSuscripcionSaaS.objects.values('complejo')
                  .annotate(u=Max('id', filter=Q(anulado=False))).values_list('u', flat=True))

    datos_canchas = {
        str(c.id): {
            'nombre': c.nombre, 'plan': c.plan.nombre if c.plan else '',
            'precio': str(c.plan.precio_mensual) if c.plan else '',
            'vence': c.fecha_vencimiento.isoformat() if c.fecha_vencimiento else '',
            'suspendidaMano': bool(c.suspendida_desde), 'estado': c.cobro['texto'], 'clave': c.cobro['clave'],
        } for c in canchas
    }
    return render(request, 'core/saas_cobros.html', {
        'seccion_saas': 'pagos', 'form': form, 'hoy': hoy,
        'canchas': canchas, 'pendientes': pendientes, 'al_dia': sum(1 for c in canchas if c.cobro['clave'] == 'al-dia'),
        'por_cobrar': sum((c.plan.precio_mensual for c in pendientes), 0),
        'cobrado_mes': del_mes['total'] or 0, 'pagos_mes': del_mes['n'],
        'pagos': paginar_lista(request, pagos), 'total_lista': total_lista,
        'ver': ver, 'estado': estado, 'ultimos': ultimos,
        'datos_canchas': datos_canchas,
    })


@superadmin_requerido
@require_POST
def anular_pago_saas(request, pago_id):
    pago = get_object_or_404(PagoSuscripcionSaaS.objects.select_related('complejo'), id=pago_id)
    try:
        anular_pago(pago, usuario=request.user, motivo=request.POST.get('motivo', ''))
    except CobroInvalido as e:
        messages.error(request, str(e))
    else:
        c = ComplejoDeportivo.objects.get(pk=pago.complejo_id)
        vence = f"{c.fecha_vencimiento:%d/%m/%Y}" if c.fecha_vencimiento else "sin fecha de corte"
        estado = "activa" if c.activo else "suspendida"
        messages.success(request, f"Pago N.º {pago.id:04d} anulado. {c.nombre} vuelve a vencer el {vence} y queda {estado}.")
    destino = request.POST.get('next', '')
    return redirect(destino if destino.startswith('/nexus-admin/') else 'registrar_pago_saas')
