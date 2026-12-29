"""Cobro de las mensualidades que cada cancha le paga a NEXUS.

Reglas:
- La fecha de corte (`fecha_vencimiento`) es el último día cubierto.
- Un pago de N meses suma N meses de calendario: si la cancha está al día,
  desde su fecha de corte; si ya venció, desde el día en que pagó (los días
  sin servicio no se cobran).
- Cada pago guarda el período que cubre y la fecha de corte anterior, así
  que anularlo deja la cancha exactamente como estaba. Solo se anula el
  último pago vigente de cada cancha: anular uno del medio dejaría huecos.
- Los pagos no se borran: se anulan con motivo, quién y cuándo.
- Una cancha suspendida por falta de pago se reactiva sola al pagar. Una que
  el superusuario suspendió a mano no, salvo que lo pida al registrar.
"""
from datetime import timedelta
from decimal import Decimal

from dateutil.relativedelta import relativedelta
from django.db import transaction
from django.utils import timezone

DIAS_AVISO = 7  # "por vencer" cuando faltan estos días o menos


class CobroInvalido(Exception):
    """El pago o la anulación no se puede hacer; el texto explica por qué."""


def sumar_meses(fecha, meses):
    return fecha + relativedelta(months=meses)


def calcular_periodo(vencimiento, fecha_pago, meses):
    """(desde, hasta) que cubre un pago. `hasta` es la nueva fecha de corte."""
    if vencimiento and vencimiento >= fecha_pago:
        return vencimiento + timedelta(days=1), sumar_meses(vencimiento, meses)
    return fecha_pago, sumar_meses(fecha_pago, meses) - timedelta(days=1)


def estado_cobro(cancha, hoy=None):
    """Cómo está la cancha para cobrarle: clave para el estilo, texto y días."""
    hoy = hoy or timezone.localdate()
    venc = cancha.fecha_vencimiento
    if cancha.suspendida_desde:
        return {'clave': 'suspendida', 'texto': 'Suspendida a mano', 'orden': 1}
    if not cancha.plan_id:
        return {'clave': 'sin-plan', 'texto': 'Sin plan asignado', 'orden': 4}
    if not venc:
        return {'clave': 'sin-fecha', 'texto': 'Nunca ha pagado', 'orden': 2}
    dias = (venc - hoy).days
    if dias < 0:
        return {'clave': 'vencida', 'texto': f'Vencida hace {-dias} día{"s" if dias != -1 else ""}', 'orden': 0, 'dias': dias}
    if dias <= DIAS_AVISO:
        texto = 'Vence hoy' if dias == 0 else f'Vence en {dias} día{"s" if dias != 1 else ""}'
        return {'clave': 'por-vencer', 'texto': texto, 'orden': 1, 'dias': dias}
    return {'clave': 'al-dia', 'texto': 'Al día', 'orden': 3, 'dias': dias}


def registrar_pago(*, cancha, meses, monto, fecha_pago, metodo, referencia='', observacion='',
                   usuario=None, reactivar=False):
    """Guarda el pago y extiende la fecha de corte. Devuelve el pago."""
    from .models import ComplejoDeportivo, PagoSuscripcionSaaS
    hoy = timezone.localdate()
    if meses < 1 or meses > 24:
        raise CobroInvalido('Los meses van de 1 a 24.')
    if monto is None or monto <= 0:
        raise CobroInvalido('El monto tiene que ser mayor a cero.')
    if fecha_pago > hoy:
        raise CobroInvalido('La fecha del pago no puede ser futura.')
    with transaction.atomic():
        cancha = ComplejoDeportivo.objects.select_for_update().select_related('plan').get(pk=cancha.pk)
        if cancha.es_demo:
            raise CobroInvalido('Las canchas demo no pagan mensualidad.')
        if not cancha.plan:
            raise CobroInvalido(f'{cancha.nombre} no tiene plan. Asígnale uno antes de cobrarle.')
        desde, hasta = calcular_periodo(cancha.fecha_vencimiento, fecha_pago, meses)
        pago = PagoSuscripcionSaaS.objects.create(
            complejo=cancha, monto=monto, fecha_pago=fecha_pago, meses_pagados=meses,
            observacion=observacion.strip(), referencia=referencia.strip(), metodo=metodo,
            plan=cancha.plan, precio_mensual=cancha.plan.precio_mensual,
            periodo_desde=desde, periodo_hasta=hasta, vencimiento_anterior=cancha.fecha_vencimiento,
            registrado_por=usuario if usuario is not None and usuario.is_authenticated else None,
            registrado_en=timezone.now(),
        )
        cancha.fecha_vencimiento = hasta
        campos = ['fecha_vencimiento']
        if cancha.suspendida_desde and reactivar:
            cancha.suspendida_desde = None
            campos.append('suspendida_desde')
        if not cancha.suspendida_desde:
            cancha.activo = hasta >= hoy
            campos.append('activo')
        cancha.save(update_fields=campos)
    pago.complejo = cancha
    return pago


def puede_anularse(pago):
    """Solo el último pago vigente de la cancha."""
    if pago.anulado:
        return False
    ultimo = pago.complejo.pagos_saas.filter(anulado=False).order_by('-id').values_list('id', flat=True).first()
    return ultimo == pago.id


def anular_pago(pago, *, usuario=None, motivo=''):
    """Anula el pago y devuelve la cancha a la fecha de corte que tenía."""
    from .models import ComplejoDeportivo, PagoSuscripcionSaaS
    motivo = (motivo or '').strip()
    if not motivo:
        raise CobroInvalido('Escribe por qué anulas el pago.')
    hoy = timezone.localdate()
    with transaction.atomic():
        cancha = ComplejoDeportivo.objects.select_for_update().get(pk=pago.complejo_id)
        pago = PagoSuscripcionSaaS.objects.select_for_update().get(pk=pago.pk)
        pago.complejo = cancha
        if not puede_anularse(pago):
            raise CobroInvalido('Solo se puede anular el último pago de cada cancha. Anula primero los posteriores.')
        if pago.periodo_hasta:
            cancha.fecha_vencimiento = pago.vencimiento_anterior
        elif cancha.fecha_vencimiento:
            # Pagos guardados antes de este cambio sumaban 30 días por mes.
            cancha.fecha_vencimiento -= timedelta(days=30 * pago.meses_pagados)
        campos = ['fecha_vencimiento']
        if not cancha.suspendida_desde and (not cancha.fecha_vencimiento or cancha.fecha_vencimiento < hoy):
            cancha.activo = False
            campos.append('activo')
        cancha.save(update_fields=campos)
        pago.anulado = True
        pago.anulado_en = timezone.now()
        pago.anulado_por = usuario if usuario is not None and usuario.is_authenticated else None
        pago.motivo_anulacion = motivo[:200]
        pago.save(update_fields=['anulado', 'anulado_en', 'anulado_por', 'motivo_anulacion'])
    return pago


def a_decimal(texto):
    try:
        return Decimal(str(texto).replace(',', '.')).quantize(Decimal('0.01'))
    except Exception:
        return None
