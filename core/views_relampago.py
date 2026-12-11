"""Campeonato relámpago: torneo rápido donde solo se inscriben equipos (sin
jugadores ni dirigentes) y la vocalía solo lleva el marcador.

El fixture, las modalidades, la tabla de posiciones, el horario y la imagen
de la programación son los mismos del sistema: aquí solo vive lo propio del
relámpago (inscribir equipos y la hoja de marcador)."""
from decimal import Decimal

from django.contrib import messages
from django.contrib.auth.decorators import login_required, user_passes_test
from django.db import transaction
from django.db.models import Q
from django.shortcuts import get_object_or_404, redirect, render
from django.urls import reverse
from django.views.decorators.http import require_POST

from .forms import EquipoRelampagoForm
from .models import Equipo, Partido, Sancion, Torneo
from .services import campeonato as motor
from .views import (
    _con_registro, _marcador, _url_incorporar, cerrar_partido, es_edicion_post_cierre,
    es_organizador, es_vocal_o_admin, obtener_mi_complejo, partido_bloqueado,
    registrar_anulaciones, registrar_cambio, rol_en_complejo, verificar_acceso_partido,
)

MAX_EQUIPOS_LOTE = 64


def _torneo_relampago(request, torneo_id):
    mi_complejo = obtener_mi_complejo(request.user)
    return get_object_or_404(Torneo, id=torneo_id, complejo=mi_complejo, es_relampago=True)


def _inscribir(torneo, nombre, escudo=None):
    """Crea un equipo del relámpago (y su cobro de inscripción si lo hay)."""
    equipo = Equipo.objects.create(
        torneo=torneo, nombre=nombre, escudo=escudo, dirigente=None,
        # Con el fixture ya armado entra pendiente y se suma desde «Incorporar equipo».
        estado_inscripcion='PENDIENTE' if torneo.campeonato_iniciado else 'APROBADO',
    )
    if torneo.costo_inscripcion and torneo.costo_inscripcion > 0:
        Sancion.objects.create(
            torneo=torneo, equipo=equipo, tipo='ADMIN', monto=torneo.costo_inscripcion,
            monto_pagado=Decimal('0.00'), descripcion=f"Inscripción al relámpago {torneo.nombre}", pagada=False,
        )
    return equipo


def _nombres_del_lote(texto, torneo):
    """Separa los nombres pegados (uno por línea). Devuelve (nuevos, repetidos)."""
    existentes = {n.lower() for n in Equipo.objects.filter(torneo=torneo).values_list('nombre', flat=True)}
    nuevos, repetidos, vistos = [], [], set()
    for linea in (texto or '').splitlines():
        nombre = ' '.join(linea.split())[:100]
        if not nombre:
            continue
        clave = nombre.lower()
        if clave in existentes or clave in vistos:
            repetidos.append(nombre)
            continue
        vistos.add(clave)
        nuevos.append(nombre)
    return nuevos, repetidos


@login_required
@user_passes_test(es_organizador)
def equipos_relampago(request, torneo_id):
    torneo = _torneo_relampago(request, torneo_id)
    editando = None
    if request.GET.get('editar'):
        editando = Equipo.objects.filter(torneo=torneo, id=request.GET['editar']).first()
    form = EquipoRelampagoForm(instance=editando, torneo=torneo)

    if request.method == 'POST':
        if not torneo.activo:
            messages.error(request, "⛔ Este relámpago está finalizado: reábrelo para cambiar sus equipos.")
            return redirect('equipos_relampago', torneo_id=torneo.id)

        if request.POST.get('accion') == 'lote':
            nuevos, repetidos = _nombres_del_lote(request.POST.get('nombres'), torneo)
            if len(nuevos) > MAX_EQUIPOS_LOTE:
                messages.error(request, f"⛔ Pega hasta {MAX_EQUIPOS_LOTE} equipos a la vez.")
                return redirect('equipos_relampago', torneo_id=torneo.id)
            with transaction.atomic():
                for nombre in nuevos:
                    _inscribir(torneo, nombre)
                if nuevos:
                    registrar_cambio(request, torneo.complejo, 'EQUIPO', 'CREAR', torneo.nombre, torneo.id,
                                     detalle=f"Relámpago: {len(nuevos)} equipo(s) inscritos")
            if nuevos:
                messages.success(request, f"⚡ {len(nuevos)} equipo(s) inscritos.")
            if repetidos:
                messages.warning(request, "Ya estaban inscritos y no se repitieron: " + ", ".join(repetidos[:8])
                                 + ("…" if len(repetidos) > 8 else ""))
            if not nuevos and not repetidos:
                messages.error(request, "Escribe al menos un nombre de equipo, uno por línea.")
            return _despues_de_inscribir(torneo, bool(nuevos))

        # Un equipo con escudo, o la edición de uno.
        form = EquipoRelampagoForm(request.POST, request.FILES, instance=editando, torneo=torneo)
        if form.is_valid():
            if editando:
                form.save()
                registrar_cambio(request, torneo.complejo, 'EQUIPO', 'EDITAR', editando.nombre, editando.id,
                                 detalle="Equipo de relámpago")
                messages.success(request, f"Equipo «{editando.nombre}» actualizado.")
                return redirect('equipos_relampago', torneo_id=torneo.id)
            with transaction.atomic():
                equipo = _inscribir(torneo, form.cleaned_data['nombre'], form.cleaned_data.get('escudo'))
                registrar_cambio(request, torneo.complejo, 'EQUIPO', 'CREAR', equipo.nombre, equipo.id,
                                 detalle=f"Relámpago {torneo.nombre}")
            messages.success(request, f"⚡ «{equipo.nombre}» inscrito.")
            return _despues_de_inscribir(torneo, True)

    equipos = list(Equipo.objects.filter(torneo=torneo).exclude(estado_inscripcion='RECHAZADO').order_by('nombre'))
    con_partidos = set(
        Partido.objects.filter(torneo=torneo).exclude(estado='PROG')
        .values_list('equipo_local_id', flat=True)
    ) | set(
        Partido.objects.filter(torneo=torneo).exclude(estado='PROG')
        .values_list('equipo_visita_id', flat=True)
    )
    for e in equipos:
        e.jugo = e.id in con_partidos
    aprobados = sum(1 for e in equipos if e.estado_inscripcion == 'APROBADO')
    return render(request, 'core/equipos_relampago.html', {
        'torneo': torneo, 'equipos': equipos, 'form': form, 'editando': editando,
        'aprobados': aprobados, 'pendientes': len(equipos) - aprobados,
        'url_incorporar': _url_incorporar(torneo) if torneo.campeonato_iniciado else '',
    })


def _despues_de_inscribir(torneo, hubo_nuevos):
    if hubo_nuevos and torneo.campeonato_iniciado:
        return redirect(_url_incorporar(torneo))
    return redirect('equipos_relampago', torneo_id=torneo.id)


@login_required
@user_passes_test(es_organizador)
@require_POST
def eliminar_equipo_relampago(request, equipo_id):
    mi_complejo = obtener_mi_complejo(request.user)
    equipo = get_object_or_404(Equipo, id=equipo_id, torneo__complejo=mi_complejo, torneo__es_relampago=True)
    torneo = equipo.torneo
    if Partido.objects.filter(Q(equipo_local=equipo) | Q(equipo_visita=equipo)).exists():
        messages.error(request, f"⛔ «{equipo.nombre}» ya está en el fixture: no se puede borrar. "
                                "Si el campeonato aún no empieza en serio, reinícialo desde la página del campeonato.")
        return redirect('equipos_relampago', torneo_id=torneo.id)
    with transaction.atomic():
        registrar_anulaciones(equipo.sanciones.select_related('torneo__complejo', 'equipo'), request.user,
                              f"Equipo eliminado ({equipo.nombre})")
        registrar_cambio(request, mi_complejo, 'EQUIPO', 'ELIMINAR', equipo.nombre, equipo.id,
                         detalle=f"Relámpago {torneo.nombre}")
        equipo.delete()
    messages.success(request, f"Equipo «{equipo.nombre}» eliminado.")
    return redirect('equipos_relampago', torneo_id=torneo.id)


# ---------------------------------------------------------------------------
# Hoja de marcador (vocalía sencilla)
# ---------------------------------------------------------------------------
def _goles(request, campo):
    try:
        return max(0, min(99, int(request.POST.get(campo) or 0)))
    except (TypeError, ValueError):
        return None


def _llave_empatada(partido):
    """True si es el último partido de su llave y el global queda igualado
    (entonces hacen falta penales para que alguien avance)."""
    if not partido.llave_id:
        return False
    otros = [p for p in partido.llave.partidos.all() if p.id != partido.id]
    if not all(p.estado in ('JUG', 'WO') for p in otros):
        return False
    goles = {partido.equipo_local_id: partido.goles_local, partido.equipo_visita_id: partido.goles_visita}
    for p in otros:
        goles[p.equipo_local_id] = goles.get(p.equipo_local_id, 0) + p.goles_local
        goles[p.equipo_visita_id] = goles.get(p.equipo_visita_id, 0) + p.goles_visita
    return len(set(goles.values())) == 1


def _volver(partido):
    return redirect(f"{reverse('programar_partidos')}?torneo={partido.torneo_id}")


@login_required
@user_passes_test(es_vocal_o_admin)
def vocalia_relampago(request, partido_id):
    partido = get_object_or_404(
        Partido.objects.select_related('torneo', 'torneo__complejo', 'equipo_local', 'equipo_visita', 'llave'),
        id=partido_id, torneo__es_relampago=True)
    if not verificar_acceso_partido(request.user, partido):
        return redirect('dashboard')
    cerrado = es_edicion_post_cierre(partido)
    eliminatoria = partido.etapa in Partido.ETAPAS_ELIMINATORIAS

    if request.method == 'POST':
        if partido_bloqueado(request, partido):
            return redirect('vocalia_relampago', partido_id=partido.id)
        accion = request.POST.get('accion')

        if accion == 'wo':
            if cerrado:
                messages.error(request, "⛔ El partido ya está finalizado. Para convertirlo en W.O. primero reinícialo desde el calendario.")
                return redirect('vocalia_relampago', partido_id=partido.id)
            tipo = request.POST.get('tipo_wo')
            if tipo not in ('LOCAL', 'VISITA', 'DOBLE'):
                messages.error(request, "⛔ Elige qué equipo se presentó.")
                return redirect('vocalia_relampago', partido_id=partido.id)
            if tipo == 'DOBLE' and partido.llave_id:
                messages.error(request, "⛔ En una llave alguien debe avanzar: no puede haber doble W.O.")
                return redirect('vocalia_relampago', partido_id=partido.id)
            with transaction.atomic():
                partido.estado = 'WO'
                partido.goles_local, partido.goles_visita, partido.ganador_wo = {
                    'LOCAL': (3, 0, partido.equipo_local),
                    'VISITA': (0, 3, partido.equipo_visita),
                    'DOBLE': (0, 0, None),
                }[tipo]
                partido.hubo_penales, partido.penales_local, partido.penales_visita = False, 0, 0
                partido.validado_local = partido.validado_visita = True
                partido.sanciones_aplicadas = True
                partido.save()
                motor.procesar_partido_cerrado(partido)
            messages.success(request, "Partido cerrado por W.O.")
            return _volver(partido)

        gl, gv = _goles(request, 'goles_local'), _goles(request, 'goles_visita')
        pl, pv = _goles(request, 'penales_local'), _goles(request, 'penales_visita')
        if gl is None or gv is None:
            messages.error(request, "⛔ Marcador inválido.")
            return redirect('vocalia_relampago', partido_id=partido.id)
        hubo_penales = eliminatoria and bool(pl or pv)

        if cerrado:
            # Corrección del administrador: queda registrada y la llave se recalcula.
            def corregir():
                antes = _marcador(partido)
                if (gl, gv, hubo_penales, pl or 0, pv or 0) == (
                        partido.goles_local, partido.goles_visita, partido.hubo_penales,
                        partido.penales_local or 0, partido.penales_visita or 0):
                    return None
                if partido.estado == 'WO':
                    return None
                partido.goles_local, partido.goles_visita = gl, gv
                partido.hubo_penales = hubo_penales
                partido.penales_local, partido.penales_visita = (pl, pv) if hubo_penales else (0, 0)
                if partido.llave_id and _llave_empatada(partido) and (
                        not hubo_penales or partido.penales_local == partido.penales_visita):
                    raise motor.CampeonatoError("la llave queda empatada: anota los penales.")
                partido.save(update_fields=['goles_local', 'goles_visita', 'hubo_penales', 'penales_local', 'penales_visita'])
                extra = f" (penales {pl}-{pv})" if hubo_penales else ""
                return f"Cambió el marcador {antes} → {gl}-{gv}{extra}"
            _con_registro(request, partido, corregir)
            return redirect('vocalia_relampago', partido_id=partido.id)

        partido.goles_local, partido.goles_visita = gl, gv
        partido.hubo_penales = hubo_penales
        partido.penales_local, partido.penales_visita = (pl, pv) if hubo_penales else (0, 0)

        if accion != 'finalizar':
            partido.estado = 'VIVO'
            partido.save()
            messages.info(request, f"Marcador guardado: {gl}-{gv}. El partido sigue en juego.")
            return redirect('vocalia_relampago', partido_id=partido.id)

        if _llave_empatada(partido) and (not hubo_penales or partido.penales_local == partido.penales_visita):
            partido.estado = 'VIVO'
            partido.save()
            messages.error(request, "⚖️ La llave quedó empatada: anota los penales para saber quién avanza.")
            return redirect(f"{reverse('vocalia_relampago', args=[partido.id])}#penales")

        with transaction.atomic():
            partido.estado = 'JUG'
            partido.validado_local = partido.validado_visita = True
            partido.save()
            cerrar_partido(partido)
        messages.success(request, f"✅ Final: {partido.equipo_local} {gl} - {gv} {partido.equipo_visita}.")
        return _volver(partido)

    return render(request, 'core/vocalia_relampago.html', {
        'partido': partido, 'torneo': partido.torneo, 'cerrado': cerrado,
        'eliminatoria': eliminatoria, 'puede_doble_wo': not partido.llave_id,
        'es_admin': rol_en_complejo(request.user, partido.torneo.complejo) == 'ORG',
        'historial': partido.ediciones.select_related('usuario').order_by('-fecha')[:10] if cerrado else [],
    })
