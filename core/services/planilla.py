"""Planilla por dispositivo: un partido se lleva desde un solo dispositivo a la vez.

Se toma con internet al abrir la vocalía; desde ahí ese dispositivo anota con o
sin señal. No vence por tiempo. Otro dispositivo puede «traerla» solo si el que
la tiene avisó hace menos de 60 s que no le queda nada por subir; si no
responde, solo el dueño o el staff de la cancha (o soporte) pueden forzar el
traspaso, y lo que el dispositivo viejo suba después queda en revisión."""
import uuid
from datetime import timedelta

from django.db import transaction
from django.utils import timezone

from ..models import BitacoraPlanilla, PlanillaPartido

LATIDO_RECIENTE = timedelta(seconds=60)


def _registrar(partido, tipo, usuario, dispositivo, **detalle):
    BitacoraPlanilla.objects.create(partido=partido, tipo=tipo, usuario=usuario,
                                    dispositivo=(dispositivo or '')[:80], detalle=detalle)


def _bloquear(partido):
    return PlanillaPartido.objects.select_for_update().filter(partido=partido).first()


def _nueva(partido, dispositivo, etiqueta, usuario):
    return PlanillaPartido.objects.create(
        partido=partido, dispositivo_id=dispositivo, etiqueta=(etiqueta or '')[:80], usuario=usuario,
        turno=uuid.uuid4(), ultimo_latido=timezone.now(), pendientes=0)


@transaction.atomic
def tomar(partido, dispositivo, etiqueta, usuario):
    """Devuelve (planilla vigente, si es de este dispositivo)."""
    pl = _bloquear(partido)
    if pl is None:
        pl = _nueva(partido, dispositivo, etiqueta, usuario)
        _registrar(partido, 'TOMADA', usuario, etiqueta or dispositivo)
        return pl, True
    return pl, pl.dispositivo_id == dispositivo


@transaction.atomic
def latido(partido, dispositivo, turno, pendientes):
    """El dispositivo avisa que sigue ahí y cuántos cambios le faltan subir.
    Devuelve la planilla vigente (puede ser de otro si se la quitaron)."""
    pl = _bloquear(partido)
    if pl and pl.dispositivo_id == dispositivo and str(pl.turno) == str(turno):
        pl.ultimo_latido = timezone.now()
        pl.pendientes = max(0, int(pendientes or 0))
        pl.save(update_fields=['ultimo_latido', 'pendientes'])
    return pl


@transaction.atomic
def soltar(partido, dispositivo, pendientes):
    pl = _bloquear(partido)
    if pl is None or pl.dispositivo_id != dispositivo or int(pendientes or 0) > 0:
        return False
    _registrar(partido, 'SOLTADA', pl.usuario, pl.etiqueta or dispositivo)
    pl.delete()
    return True


@transaction.atomic
def traer(partido, dispositivo, etiqueta, usuario):
    """Pase inmediato: solo si el que la tiene está en línea y al día."""
    pl = _bloquear(partido)
    if pl is None:
        _nueva(partido, dispositivo, etiqueta, usuario)
        _registrar(partido, 'TOMADA', usuario, etiqueta or dispositivo)
        return True
    if pl.dispositivo_id == dispositivo:
        return True
    if pl.pendientes or timezone.now() - pl.ultimo_latido > LATIDO_RECIENTE:
        return False
    anterior = pl.etiqueta or pl.dispositivo_id
    pl.delete()
    _nueva(partido, dispositivo, etiqueta, usuario)
    _registrar(partido, 'TRAIDA', usuario, etiqueta or dispositivo, desde=anterior)
    return True


@transaction.atomic
def forzar(partido, dispositivo, etiqueta, usuario, por):
    """Solo el dueño o el staff (o soporte): quien llama debe comprobarlo."""
    pl = _bloquear(partido)
    anterior = (pl.etiqueta or pl.dispositivo_id) if pl else ''
    pendientes = pl.pendientes if pl else 0
    if pl:
        pl.delete()
    nueva = _nueva(partido, dispositivo, etiqueta, usuario)
    _registrar(partido, 'FORZADA', por, etiqueta or dispositivo, desde=anterior,
               pendientes_reportados=pendientes)
    return nueva


@transaction.atomic
def liberar(partido):
    PlanillaPartido.objects.filter(partido=partido).delete()


def es_vigente(partido, dispositivo, turno):
    pl = PlanillaPartido.objects.filter(partido=partido).first()
    return bool(pl and pl.dispositivo_id == dispositivo and str(pl.turno) == str(turno))
