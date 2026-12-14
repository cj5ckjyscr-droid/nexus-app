"""Reglas de la vocalía en un solo lugar.

Las usan la pantalla nueva (que funciona sin internet y manda eventos por la
API) y las vistas de siempre (edición del administrador en partidos cerrados).
Cada evento llega con un código único: si llega dos veces, la segunda no hace
nada. Siempre se reaplican las reglas reales del servidor, aunque el teléfono
ya las haya aplicado sin señal."""
import uuid

from django.db import IntegrityError, transaction

from ..models import DetallePartido, EnvioProcesado, Jugador, Partido

MAX_FIGURAS = 2
TIPOS = {'ASIS_ENTRA', 'ASIS_SALE', 'GOL', 'TA', 'TR', 'STAR', 'QUITAR', 'ACTA'}
CERRADOS = ('JUG', 'WO')


class Rechazo(Exception):
    """El evento no cumple una regla: no se aplica y se le explica al vocal."""


def marcador(p):
    return f"{p.goles_local}-{p.goles_visita}"


def _expulsado(p, jugador):
    return DetallePartido.objects.filter(partido=p, jugador=jugador, tipo__in=['TR', 'DA']).exists()


def _en_cancha(p, jugador):
    return DetallePartido.objects.filter(partido=p, jugador=jugador, tipo='ASIS').exists()


def _jugador(p, jugador_id):
    j = Jugador.objects.select_related('equipo').filter(
        id=jugador_id, equipo_id__in=[p.equipo_local_id, p.equipo_visita_id]).first()
    if j is None:
        raise Rechazo("Ese jugador no es de ninguno de los dos equipos.")
    return j


# ---------------------------------------------------------------------------
# Acciones (reciben el partido ya bloqueado con select_for_update)
# ---------------------------------------------------------------------------

def incidencia(p, jugador, tipo, minuto=0):
    """GOL, TA, TR o STAR. Devuelve (texto para la bitácora, nivel, mensaje)."""
    if not _en_cancha(p, jugador):
        raise Rechazo(f"{jugador.nombres} no está en cancha. Ingrésalo primero desde la banca.")
    quien = f"{jugador.nombres} ({jugador.equipo.nombre})"
    minuto = max(0, min(int(minuto or 0), 200))
    if tipo in ('GOL', 'TA', 'STAR') and _expulsado(p, jugador):
        raise Rechazo(f"{jugador.nombres} ya fue expulsado en este partido.")
    if tipo == 'TA':
        previa = DetallePartido.objects.filter(partido=p, jugador=jugador, tipo='TA').first()
        if previa:
            previa.delete()
            DetallePartido.objects.create(partido=p, jugador=jugador, tipo='DA', minuto=minuto,
                                          observacion="Roja por Acum.", equipo_incidencia=jugador.equipo)
            resultado = (f"Agregó 2ª amarilla (roja por acumulación) a {quien}", 'error',
                         f'🟥 ¡ROJA POR ACUMULACIÓN para {jugador.nombres}!')
        else:
            DetallePartido.objects.create(partido=p, jugador=jugador, tipo='TA', minuto=minuto, equipo_incidencia=jugador.equipo)
            resultado = (f"Agregó tarjeta amarilla a {quien}", 'warning', f'🟨 Tarjeta Amarilla registrada a {jugador.nombres}.')
    elif tipo == 'TR':
        if _expulsado(p, jugador):
            raise Rechazo(f"{jugador.nombres} ya fue expulsado en este partido.")
        DetallePartido.objects.create(partido=p, jugador=jugador, tipo='TR', minuto=minuto, equipo_incidencia=jugador.equipo)
        resultado = (f"Agregó roja directa a {quien}", 'error', f'🟥 ¡ROJA DIRECTA para {jugador.nombres}!')
    elif tipo == 'GOL':
        antes = marcador(p)
        DetallePartido.objects.create(partido=p, jugador=jugador, tipo='GOL', minuto=minuto, equipo_incidencia=jugador.equipo)
        if jugador.equipo_id == p.equipo_local_id:
            p.goles_local += 1
        else:
            p.goles_visita += 1
        resultado = (f"Agregó gol de {quien}. Marcador {antes} → {marcador(p)}", 'success', f'⚽ ¡Gol de {jugador.nombres}!')
    elif tipo == 'STAR':
        if DetallePartido.objects.filter(partido=p, tipo='STAR').count() >= MAX_FIGURAS:
            raise Rechazo(f'Solo se pueden asignar máximo {MAX_FIGURAS} figuras por partido.')
        if DetallePartido.objects.filter(partido=p, jugador=jugador, tipo='STAR').exists():
            raise Rechazo(f'{jugador.nombres} ya es figura del partido.')
        DetallePartido.objects.create(partido=p, jugador=jugador, tipo='STAR', equipo_incidencia=jugador.equipo)
        resultado = (f"Marcó como figura a {quien}", 'success', f'⭐ ¡{jugador.nombres} fue elegido como Figura del Partido!')
    else:
        raise Rechazo("Tipo de evento desconocido.")
    if p.estado == 'PROG':
        p.estado = 'VIVO'
    p.save()
    return resultado


def quitar_evento(p, evento):
    """Borra un evento (si era gol, descuenta del marcador). Devuelve el texto."""
    antes = marcador(p)
    if evento.tipo == 'GOL':
        if evento.equipo_incidencia_id == p.equipo_local_id:
            p.goles_local = max(0, p.goles_local - 1)
        else:
            p.goles_visita = max(0, p.goles_visita - 1)
        p.save(update_fields=['goles_local', 'goles_visita'])
    texto = f"Quitó {evento.get_tipo_display()} de {evento.jugador.nombres}"
    if evento.tipo == 'GOL':
        texto += f". Marcador {antes} → {marcador(p)}"
    evento.delete()
    return texto


def quitar_ultimo(p, jugador, tipo):
    """Corrige el último registro de un tipo. Devuelve (texto, nivel, mensaje) o None."""
    if tipo == 'TA':
        da = DetallePartido.objects.filter(partido=p, jugador=jugador, tipo='DA').last()
        if da:
            da.delete()
            DetallePartido.objects.create(partido=p, jugador=jugador, tipo='TA', equipo_incidencia=jugador.equipo)
            return (f"Anuló la roja por acumulación de {jugador.nombres} (queda con 1 amarilla)", 'success',
                    "Corrección: Roja por Acumulación anulada. Se restauró 1 Amarilla.")
    evento = DetallePartido.objects.filter(partido=p, jugador=jugador, tipo=tipo).last()
    if not evento:
        return None
    nombre_tipo = evento.get_tipo_display()
    return (quitar_evento(p, evento), 'warning',
            f"Corrección: Se eliminó el último registro de {nombre_tipo} para {jugador.nombres}.")


def asistencia(p, jugador, entra):
    """Ingresa o saca de la cancha. Sacar borra sus eventos del partido."""
    esta = _en_cancha(p, jugador)
    if entra:
        if esta:
            return None
        if not jugador.esta_habilitado:
            raise Rechazo(f"{jugador.nombres} no puede jugar: {jugador.motivo_inhabilitacion}.")
        DetallePartido.objects.create(partido=p, jugador=jugador, tipo='ASIS', equipo_incidencia=jugador.equipo)
        return (f"Agregó a la planilla a {jugador.nombres} ({jugador.equipo.nombre})", 'success',
                f'{jugador.nombres} ingresó a la cancha.')
    if not esta:
        return None
    antes = marcador(p)
    goles = DetallePartido.objects.filter(partido=p, jugador=jugador, tipo='GOL').count()
    if goles:
        if jugador.equipo_id == p.equipo_local_id:
            p.goles_local = max(0, p.goles_local - goles)
        else:
            p.goles_visita = max(0, p.goles_visita - goles)
        p.save()
    DetallePartido.objects.filter(partido=p, jugador=jugador).delete()
    texto = f"Sacó de la planilla a {jugador.nombres} ({jugador.equipo.nombre}) y borró sus eventos"
    if goles:
        texto += f". Marcador {antes} → {marcador(p)}"
    return (texto, 'warning', f'Se retiró a {jugador.nombres}. Historial del partido limpiado.')


def _entero(v):
    try:
        return max(0, int(v or 0))
    except (TypeError, ValueError):
        return 0


def guardar_acta(p, datos):
    """Informe, firmas, penales y (si se pide y hay ambas firmas) finalizar.
    Devuelve (nivel, mensaje). Deja el partido en ACTA o JUG."""
    from ..imagenes import comprimir_firma
    p.informe_vocal = (datos.get('informe_vocal') or '')[:4000]
    p.informe_arbitro = (datos.get('informe_arbitro') or '')[:4000]
    for campo, clave in (('firma_local_base64', 'firma_local'), ('firma_visita_base64', 'firma_visita')):
        valor = datos.get(clave)
        if valor and valor != getattr(p, campo):
            setattr(p, campo, comprimir_firma(valor))
    p.validado_local = bool(p.firma_local_base64) and bool(datos.get('validado_local'))
    p.validado_visita = bool(p.firma_visita_base64) and bool(datos.get('validado_visita'))

    if p.etapa in Partido.ETAPAS_ELIMINATORIAS:
        pl, pv = _entero(datos.get('penales_local')), _entero(datos.get('penales_visita'))
        p.hubo_penales = bool(pl or pv)
        p.penales_local, p.penales_visita = (pl, pv) if p.hubo_penales else (0, 0)

    quiere = bool(datos.get('finalizar'))
    finalizar = quiere and p.validado_local and p.validado_visita
    if quiere and not finalizar:
        p.estado = 'ACTA'
        p.save()
        return 'warning', '⚠️ Faltan las firmas de ambos capitanes para finalizar el partido. El acta quedó guardada.'
    if finalizar and p.llave_id:
        # Una llave no puede quedar empatada: si es el último partido de la
        # llave y hay empate global, se exigen penales.
        otros = [x for x in p.llave.partidos.all() if x.id != p.id]
        if all(x.estado in CERRADOS for x in otros):
            goles = {p.equipo_local_id: p.goles_local, p.equipo_visita_id: p.goles_visita}
            for x in otros:
                goles[x.equipo_local_id] += x.goles_local
                goles[x.equipo_visita_id] += x.goles_visita
            if len(set(goles.values())) == 1 and (not p.hubo_penales or p.penales_local == p.penales_visita):
                p.estado = 'ACTA'
                p.save()
                return 'error', "⚖️ La llave está empatada en el global: registra el resultado de los penales para poder finalizar."
    p.estado = 'JUG' if finalizar else 'ACTA'
    p.save()
    if p.estado == 'JUG':
        from ..views import cerrar_partido
        from . import planilla
        cerrar_partido(p)
        planilla.liberar(p)
        return 'success', '✅ Acta firmada por ambos equipos. Partido Finalizado y Sanciones aplicadas.'
    return 'info', '📋 Partido guardado en Actas. (Aún no se ha finalizado).'


# ---------------------------------------------------------------------------
# Eventos que llegan de la pantalla nueva (con o sin internet)
# ---------------------------------------------------------------------------

def _ejecutar(p, e):
    tipo = e.get('tipo')
    if tipo not in TIPOS:
        raise Rechazo("Tipo de evento desconocido.")
    if p.estado in CERRADOS:
        raise Rechazo("El partido ya está finalizado: solo el administrador puede corregirlo.")
    if tipo == 'ACTA':
        nivel, mensaje = guardar_acta(p, e.get('datos') or {})
        return {'nivel': nivel, 'mensaje': mensaje}
    jugador = _jugador(p, e.get('jugador'))
    if tipo in ('ASIS_ENTRA', 'ASIS_SALE'):
        r = asistencia(p, jugador, tipo == 'ASIS_ENTRA')
    elif tipo == 'QUITAR':
        sub = (e.get('datos') or {}).get('tipo')
        if sub not in ('GOL', 'TA', 'TR', 'STAR'):
            raise Rechazo("No se indicó qué corregir.")
        r = quitar_ultimo(p, jugador, sub)
    else:
        r = incidencia(p, jugador, tipo, (e.get('datos') or {}).get('minuto'))
    return {'nivel': r[1], 'mensaje': r[2]} if r else {}


def aplicar_evento(partido, evento, usuario):
    """Aplica un evento una sola vez. Devuelve
    {codigo, resultado: aplicado | ya_estaba | rechazado, motivo?}."""
    try:
        codigo = uuid.UUID(str(evento.get('codigo')))
    except (TypeError, ValueError):
        return {'codigo': evento.get('codigo'), 'resultado': 'rechazado', 'motivo': 'Evento sin código válido.'}
    ruta = f"vocalia:{partido.id}"
    with transaction.atomic():
        try:
            with transaction.atomic():
                envio = EnvioProcesado.objects.create(codigo=codigo, usuario=usuario, ruta=ruta)
        except IntegrityError:
            previo = EnvioProcesado.objects.filter(codigo=codigo).first()
            r = dict(previo.respuesta) if previo and previo.ruta == ruta else {}
            r.update({'codigo': str(codigo), 'resultado': 'ya_estaba'})
            return r
        p = Partido.objects.select_for_update().select_related('equipo_local', 'equipo_visita').get(id=partido.id)
        try:
            with transaction.atomic():
                extra = _ejecutar(p, evento)
            resultado = {'codigo': str(codigo), 'resultado': 'aplicado', **extra}
        except Rechazo as ex:
            resultado = {'codigo': str(codigo), 'resultado': 'rechazado', 'motivo': str(ex)}
        envio.respuesta = {k: v for k, v in resultado.items() if k in ('motivo', 'mensaje', 'nivel')}
        if resultado['resultado'] == 'rechazado':
            envio.respuesta['rechazado'] = True
        envio.save(update_fields=['respuesta'])
    return resultado


def estado_partido(p):
    """Todo lo que la vocalía necesita para trabajar sin internet. Sin cédulas,
    teléfonos ni dinero."""
    p = Partido.objects.select_related('torneo', 'equipo_local', 'equipo_visita').get(id=p.id)
    jugadores = []
    for equipo, lado in ((p.equipo_local, 'L'), (p.equipo_visita, 'V')):
        for j in Jugador.objects.filter(equipo=equipo).order_by('dorsal', 'nombres'):
            habil = j.esta_habilitado
            jugadores.append({'id': j.id, 'nombres': j.nombres, 'dorsal': j.dorsal, 'lado': lado,
                              'habilitado': habil, 'motivo': '' if habil else j.motivo_inhabilitacion})
    eventos = [{'id': d.id, 'jugador': d.jugador_id, 'tipo': d.tipo}
               for d in DetallePartido.objects.filter(partido=p).order_by('id')]
    return {
        'partido': p.id,
        'torneo': p.torneo.nombre,
        'etapa': p.get_etapa_display(),
        'eliminatoria': p.etapa in Partido.ETAPAS_ELIMINATORIAS,
        'estado': p.estado,
        'local': {'id': p.equipo_local_id, 'nombre': p.equipo_local.nombre},
        'visita': {'id': p.equipo_visita_id, 'nombre': p.equipo_visita.nombre},
        'marcador': [p.goles_local, p.goles_visita],
        'penales': [p.penales_local or 0, p.penales_visita or 0],
        'informe_vocal': p.informe_vocal or '',
        'informe_arbitro': p.informe_arbitro or '',
        'firmas': [bool(p.firma_local_base64), bool(p.firma_visita_base64)],
        'jugadores': jugadores,
        'eventos': eventos,
        'max_figuras': MAX_FIGURAS,
    }
