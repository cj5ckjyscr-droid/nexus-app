"""Asignación equitativa de horarios a un fixture ya generado.

Entrada: los partidos de cada fecha (A vs B) y la plantilla de horarios
disponibles por fecha (p. ej. «Sábado 14:00 · Cancha 1», «Domingo 08:00 ·
Cancha 2»...). Salida: cada partido con su horario, listo para la pantalla
de programación, sin intervención manual.

Reglas:
- Límite fuerte: ningún equipo juega más de X veces en el mismo horario en
  todo el campeonato, con X = techo(partidos del equipo / horarios). Para 17
  fechas y 9 horarios, X = 2. Pasarse de X cuesta muchísimo.
- Distribución total: todos rotan por todos los horarios. Se minimiza la suma
  de cuadrados de las repeticiones, que es mínima cuando el reparto es parejo.
- Lo mismo se aplica a escalas más gruesas (misma hora en distinta cancha, y
  el turno del día: sábado mañana, sábado tarde...) para que nadie juegue
  siempre sábados en la tarde o siempre domingos temprano.
- Búsqueda heurística: cada fecha se reparte de forma óptima (método húngaro)
  con las demás fijas; se repite endureciendo poco a poco el castigo y con
  ruido decreciente para escapar de óptimos locales (tipo recocido).
"""
import math
import random
from collections import Counter, defaultdict
from datetime import datetime, time, timedelta

from django.db import transaction
from django.utils import timezone

from ..models import Partido

DIAS = ['Lunes', 'Martes', 'Miércoles', 'Jueves', 'Viernes', 'Sábado', 'Domingo']
DIAS_CORTOS = ['Lun', 'Mar', 'Mié', 'Jue', 'Vie', 'Sáb', 'Dom']
CASTIGO_EXCESO = 1000.0       # por cada vez que un equipo supera X en un horario
PESOS = (1.0, 0.15, 0.1)       # horario exacto · misma hora · mismo turno del día
MAX_HORARIOS = 30


class HorarioError(Exception):
    pass


# ---------------------------------------------------------------------------
# Plantilla de horarios
# ---------------------------------------------------------------------------

def turno(hora):
    """Mañana (<12h), tarde (12-18h) o noche (>=18h)."""
    return 0 if hora.hour < 12 else (1 if hora.hour < 18 else 2)


def etiqueta_horario(dia, hora, cancha):
    return f"{DIAS_CORTOS[dia]} {hora:%H:%M} · {cancha}"


def normalizar_plantilla(filas):
    """`filas`: iterables (día 0-6, 'HH:MM' o time, cancha). Devuelve la lista
    ordenada y sin repetidos de (día, time, cancha). Lanza HorarioError si un
    dato no es válido."""
    vistos, plantilla = set(), []
    for dia, hora, cancha in filas:
        try:
            dia = int(dia)
            if not 0 <= dia <= 6:
                raise ValueError
            if not isinstance(hora, time):
                hora = datetime.strptime(str(hora).strip(), '%H:%M').time()
        except (TypeError, ValueError):
            raise HorarioError("Revisa los horarios: cada uno necesita un día y una hora válidos.")
        cancha = (str(cancha or '').strip() or 'Cancha Principal')[:100]
        clave = (dia, hora, cancha.lower())
        if clave in vistos:
            continue
        vistos.add(clave)
        plantilla.append((dia, hora, cancha))
    if not plantilla:
        raise HorarioError("Agrega al menos un horario disponible.")
    if len(plantilla) > MAX_HORARIOS:
        raise HorarioError(f"Máximo {MAX_HORARIOS} horarios por fecha.")
    return sorted(plantilla, key=lambda s: (s[0], s[1], s[2].lower()))


def niveles_de(plantilla):
    """Para cada horario, su grupo en cada escala: exacto, misma hora (sin
    importar la cancha) y mismo turno del día."""
    exacto = list(range(len(plantilla)))
    mapas = [{}, {}]
    hora_misma, turno_mismo = [], []
    for dia, hora, _c in plantilla:
        hora_misma.append(mapas[0].setdefault((dia, hora), len(mapas[0])))
        turno_mismo.append(mapas[1].setdefault((dia, turno(hora)), len(mapas[1])))
    return [exacto, hora_misma, turno_mismo]


# ---------------------------------------------------------------------------
# Algoritmo (puro: no toca la base de datos)
# ---------------------------------------------------------------------------

def limite_por_horario(partidos_por_equipo, total_horarios):
    """X = techo(partidos del equipo que más juega / horarios disponibles)."""
    mayor = max(partidos_por_equipo.values(), default=0)
    return max(1, math.ceil(mayor / max(1, total_horarios)))


def _costo_total(cuenta, limite, usar=None):
    total = 0.0
    for k, por_equipo in enumerate(cuenta[:usar]):
        for fila in por_equipo:
            for c in fila:
                total += PESOS[k] * c * c
                if k == 0 and c > limite:
                    total += CASTIGO_EXCESO * (c - limite)
    return total


def balancear_horarios(fechas, total_horarios, niveles=None, historial=None, partidos_por_equipo=None,
                       semilla=11, segundos=5.0):
    """Asigna un horario a cada partido.

    fechas: lista de fechas; cada una es una lista de partidos (local, visita).
    total_horarios: cuántos horarios hay por fecha (índices 0..n-1).
    niveles: escalas de agrupación (ver `niveles_de`); por defecto solo exacto.
    historial: {equipo: Counter(horario)} de partidos ya jugados que cuentan
        para la equidad pero no se mueven.
    partidos_por_equipo: total de partidos de cada equipo en el campeonato
        (para X); por defecto se cuenta con fechas + historial.
    segundos: tiempo máximo de búsqueda.

    Devuelve (asignacion, resumen). `asignacion[f][i]` es el índice del horario
    del partido i de la fecha f, o None si en esa fecha no alcanzaron los
    horarios.

    Cómo busca: dentro de una fecha cada equipo juega una sola vez, así que el
    costo se separa por (partido, horario) y la mejor forma de repartir esa
    fecha, con las demás fijas, es un problema de asignación que el método
    húngaro resuelve de forma exacta. Se recorren las fechas una y otra vez
    con un castigo por pasarse de X que empieza suave y se endurece, y con un
    ruido que va bajando (para escapar de óptimos locales). Se guarda siempre
    la mejor solución real encontrada. Primero se atiende solo el horario
    exacto (la regla fuerte) y después se pule el reparto por turnos sin
    permitir excesos nuevos."""
    import time as reloj
    fin = reloj.monotonic() + segundos
    niveles = niveles or [list(range(total_horarios))]
    historial = historial or {}
    if partidos_por_equipo is None:
        partidos_por_equipo = Counter()
        for ronda in fechas:
            for a, b in ronda:
                partidos_por_equipo[a] += 1
                partidos_por_equipo[b] += 1
        for eq, cnt in historial.items():
            partidos_por_equipo[eq] += sum(cnt.values())
    limite = limite_por_horario(partidos_por_equipo, total_horarios)
    rng = random.Random(semilla)

    # Equipos a índices y conteos [nivel][equipo][grupo]
    ids = {}
    for ronda in fechas:
        for a, b in ronda:
            ids.setdefault(a, len(ids)); ids.setdefault(b, len(ids))
    for eq in historial:
        ids.setdefault(eq, len(ids))
    tam = [max(nivel) + 1 for nivel in niveles]
    cuenta = [[[0] * tam[k] for _ in ids] for k in range(len(niveles))]

    def sumar(t, s, signo):
        for k, nivel in enumerate(niveles):
            cuenta[k][t][nivel[s]] += signo

    for eq, cnt in historial.items():
        for s, veces in cnt.items():
            for _ in range(veces):
                sumar(ids[eq], s, +1)

    partidos = [[(ids[a], ids[b]) for a, b in ronda] for ronda in fechas]
    asig = [[None] * len(r) for r in partidos]
    activas = [f for f, r in enumerate(partidos) if r]

    usar = 1   # niveles que cuentan en el costo (primero solo el exacto)

    def costo_lugar(t, s, castigo):
        d = 0.0
        for k, nivel in enumerate(niveles[:usar]):
            c = cuenta[k][t][nivel[s]]
            d += PESOS[k] * (2 * c + 1)
            if k == 0 and c >= limite:
                d += castigo
        return d

    def optimizar(f, castigo, ruido):
        ronda, actual = partidos[f], asig[f]
        for (a, b), s in zip(ronda, actual):
            if s is not None:
                sumar(a, s, -1); sumar(b, s, -1)
        n = min(len(ronda), total_horarios)
        costos = [[costo_lugar(a, s, castigo) + costo_lugar(b, s, castigo) + rng.random() * ruido
                   for s in range(total_horarios)] for a, b in ronda[:n]]
        elegidos = _hungaro(costos)
        for i, (a, b) in enumerate(ronda):
            s = elegidos[i] if i < n else None
            actual[i] = s
            if s is not None:
                sumar(a, s, +1); sumar(b, s, +1)

    def volver_a(solucion):
        for f in activas:
            for (a, b), s in zip(partidos[f], asig[f]):
                if s is not None:
                    sumar(a, s, -1); sumar(b, s, -1)
            asig[f] = solucion[f][:]
            for (a, b), s in zip(partidos[f], asig[f]):
                if s is not None:
                    sumar(a, s, +1); sumar(b, s, +1)

    # Etapa 1 · regla fuerte: solo cuenta el horario exacto (límite X y
    # reparto parejo). Construcción inicial fecha por fecha y luego búsqueda.
    for f in activas:
        optimizar(f, CASTIGO_EXCESO, 1e-6)

    mejor = [x[:] for x in asig]
    mejor_costo = _costo_total(cuenta, limite, usar)
    etapas = [(2.0, 3.0), (4.0, 2.0), (8.0, 1.5), (16.0, 1.0), (40.0, .6), (CASTIGO_EXCESO, .3), (CASTIGO_EXCESO, 1e-6)]
    fin_etapa1 = reloj.monotonic() + segundos * (.8 if len(niveles) > 1 else 1)
    vuelta = 0
    while total_horarios > 1 and len(activas) > 1 and reloj.monotonic() < fin_etapa1:
        for castigo, ruido in etapas:
            for _ in range(3):
                rng.shuffle(activas)
                for f in activas:
                    optimizar(f, castigo, ruido)
            if castigo == CASTIGO_EXCESO:
                costo = _costo_total(cuenta, limite, usar)
                if costo < mejor_costo - 1e-9:
                    mejor_costo, mejor = costo, [x[:] for x in asig]
            if reloj.monotonic() >= fin_etapa1:
                break
        vuelta += 1
        # Sin excesos y ya pulido un par de vueltas: suficiente
        if mejor_costo < CASTIGO_EXCESO and vuelta >= 2:
            break
        if vuelta % 3 == 0:   # cada tanto, empezar de nuevo desde cero al azar
            volver_a([[None] * len(r) for r in partidos])
            rng.shuffle(activas)
            for f in activas:
                optimizar(f, CASTIGO_EXCESO, 5.0)
        else:
            volver_a(mejor)   # seguir desde la mejor solución
    volver_a(mejor)

    # Etapa 2 · pulido: ahora cuentan también la misma hora y el turno del
    # día (que nadie juegue siempre sábado en la tarde). El castigo por pasar
    # de X queda al máximo, así que este pulido nunca agrega excesos.
    if len(niveles) > 1 and total_horarios > 1:
        usar = len(niveles)
        mejor_costo = _costo_total(cuenta, limite, usar)
        for vuelta in range(8):
            for ruido in (.4, 1e-6):
                rng.shuffle(activas)
                for f in activas:
                    optimizar(f, CASTIGO_EXCESO, ruido)
                costo = _costo_total(cuenta, limite, usar)
                if costo < mejor_costo - 1e-9:
                    mejor_costo, mejor = costo, [x[:] for x in asig]
            if reloj.monotonic() >= fin:
                break
        volver_a(mejor)

    return mejor, resumen_equidad(fechas, mejor, total_horarios, historial, limite)


def _hungaro(costos):
    """Asignación de costo mínimo (filas <= columnas). Devuelve, para cada
    fila, la columna elegida. Algoritmo húngaro clásico O(n²·m)."""
    n, m = len(costos), len(costos[0])
    inf = float('inf')
    u, v = [0.0] * (n + 1), [0.0] * (m + 1)
    p, camino = [0] * (m + 1), [0] * (m + 1)
    for i in range(1, n + 1):
        p[0], j0 = i, 0
        minv, usado = [inf] * (m + 1), [False] * (m + 1)
        while True:
            usado[j0] = True
            i0, delta, j1 = p[j0], inf, 0
            fila = costos[i0 - 1]
            for j in range(1, m + 1):
                if not usado[j]:
                    cur = fila[j - 1] - u[i0] - v[j]
                    if cur < minv[j]:
                        minv[j], camino[j] = cur, j0
                    if minv[j] < delta:
                        delta, j1 = minv[j], j
            for j in range(m + 1):
                if usado[j]:
                    u[p[j]] += delta
                    v[j] -= delta
                else:
                    minv[j] -= delta
            j0 = j1
            if p[j0] == 0:
                break
        while j0:
            j1 = camino[j0]
            p[j0] = p[j1]
            j0 = j1
    res = [0] * n
    for j in range(1, m + 1):
        if p[j]:
            res[p[j] - 1] = j - 1
    return res


def resumen_equidad(fechas, asignacion, total_horarios, historial=None, limite=None):
    """Cuántas veces juega cada equipo en cada horario y si se respeta X."""
    cuenta = defaultdict(Counter)
    for eq, cnt in (historial or {}).items():
        cuenta[eq].update(cnt)
    for ronda, slots in zip(fechas, asignacion):
        for (a, b), s in zip(ronda, slots):
            if s is not None:
                cuenta[a][s] += 1
                cuenta[b][s] += 1
    if limite is None:
        limite = limite_por_horario({e: sum(c.values()) for e, c in cuenta.items()}, total_horarios)
    maximo = max((v for c in cuenta.values() for v in c.values()), default=0)
    excedidos = sorted(e for e, c in cuenta.items() if any(v > limite for v in c.values()))
    return {
        'limite': limite,
        'maximo': maximo,
        'excedidos': excedidos,
        'cuenta': cuenta,
        'sin_horario': sum(1 for slots in asignacion for s in slots if s is None),
    }


# ---------------------------------------------------------------------------
# Conexión con el campeonato
# ---------------------------------------------------------------------------

def _clave_de(partido, plantilla_idx):
    """Índice de la plantilla que corresponde al horario real del partido."""
    if not partido.fecha_hora:
        return None
    local = timezone.localtime(partido.fecha_hora)
    return plantilla_idx.get((local.weekday(), local.time().replace(second=0, microsecond=0),
                              (partido.cancha or '').strip().lower()))


def _bloqueado(p, con_detalles):
    return p.estado != 'PROG' or p.id in con_detalles


def fechas_del_campeonato(torneo):
    """Partidos de la fase regular agrupados por número de fecha, y cuáles
    de esas fechas ya empezaron (algún partido jugado, en vivo o con acta)."""
    from .campeonato import etapa_regular
    etapa = etapa_regular(torneo)
    partidos = list(Partido.objects.filter(torneo=torneo, etapa=etapa)
                    .select_related('equipo_local', 'equipo_visita').order_by('numero_fecha', 'id'))
    con_detalles = set(Partido.objects.filter(torneo=torneo, etapa=etapa, detalles__isnull=False)
                       .values_list('id', flat=True))
    por_fecha = defaultdict(list)
    for p in partidos:
        por_fecha[p.numero_fecha].append(p)
    empezadas = {n for n, ps in por_fecha.items() if any(_bloqueado(p, con_detalles) for p in ps)}
    return dict(sorted(por_fecha.items())), empezadas


def plantilla_sugerida(torneo):
    """Los horarios que el organizador ya viene usando (día, hora, cancha)."""
    from .campeonato import etapa_regular
    vistos = Counter()
    for fh, cancha in Partido.objects.filter(torneo=torneo, etapa=etapa_regular(torneo), fecha_hora__isnull=False) \
            .values_list('fecha_hora', 'cancha'):
        local = timezone.localtime(fh)
        vistos[(local.weekday(), local.strftime('%H:%M'), (cancha or 'Cancha Principal').strip())] += 1
    return sorted(vistos)[:MAX_HORARIOS]


def inicio_sugerido(torneo):
    """Primer día de la primera fecha que se programaría automáticamente."""
    por_fecha, empezadas = fechas_del_campeonato(torneo)
    pendientes = [n for n in por_fecha if n not in empezadas]
    if not pendientes:
        return None
    primera = pendientes[0]
    fechas_con_hora = {n: min(timezone.localtime(p.fecha_hora).date() for p in ps if p.fecha_hora)
                       for n, ps in por_fecha.items() if any(p.fecha_hora for p in ps)}
    if primera in fechas_con_hora:
        return fechas_con_hora[primera]
    anteriores = [n for n in fechas_con_hora if n < primera]
    if anteriores:
        n = max(anteriores)
        return fechas_con_hora[n] + timedelta(days=7 * (primera - n))
    return timezone.localdate()


def reparto_actual(torneo):
    """Tabla equipo × horario de los partidos ya programados (para mostrar la
    equidad en pantalla). Devuelve None si no hay nada programado."""
    from .campeonato import etapa_regular
    partidos = Partido.objects.filter(torneo=torneo, etapa=etapa_regular(torneo), fecha_hora__isnull=False) \
        .select_related('equipo_local', 'equipo_visita')
    cuenta, columnas, partidos_eq = defaultdict(Counter), Counter(), Counter()
    for p in partidos:
        local = timezone.localtime(p.fecha_hora)
        col = (local.weekday(), local.strftime('%H:%M'), (p.cancha or '').strip())
        columnas[col] += 1
        for e in (p.equipo_local, p.equipo_visita):
            cuenta[e.nombre][col] += 1
            partidos_eq[e.nombre] += 1
    if not columnas:
        return None
    cols = sorted(columnas)
    limite = limite_por_horario(partidos_eq, len(cols))
    filas = [{'equipo': eq, 'valores': [cuenta[eq][c] for c in cols],
              'excede': any(cuenta[eq][c] > limite for c in cols),
              'sin_pasar': sum(1 for c in cols if not cuenta[eq][c])}
             for eq in sorted(cuenta, key=str.lower)]
    return {'columnas': [f"{DIAS_CORTOS[d]} {h} · {c}" for d, h, c in cols], 'filas': filas, 'limite': limite,
            'excedidos': sum(1 for f in filas if f['excede'])}


@transaction.atomic
def asignar_horarios(torneo, plantilla, inicio, respetar_programadas=False, semilla=11):
    """Programa día, hora y cancha de todas las fechas que aún no empiezan.

    - Las fechas con algún partido jugado/en vivo/con acta no se tocan, pero
      sus horarios cuentan para la equidad.
    - La primera fecha que aún no empieza cae en la semana de `inicio`; cada
      fecha siguiente, una semana después (según su número).
    - respetar_programadas=True deja intactas las fechas donde todos los
      partidos ya tienen día y hora.
    Devuelve un resumen para el mensaje al organizador."""
    plantilla = normalizar_plantilla(plantilla)
    idx = {(d, h, c.lower()): i for i, (d, h, c) in enumerate(plantilla)}
    por_fecha, empezadas = fechas_del_campeonato(torneo)
    if not por_fecha:
        raise HorarioError("Este campeonato todavía no tiene fixture.")

    historial, por_programar = defaultdict(Counter), []
    for n, ps in por_fecha.items():
        completa = all(p.fecha_hora for p in ps)
        if n in empezadas or (respetar_programadas and completa):
            for p in ps:
                s = _clave_de(p, idx)
                if s is not None:
                    historial[p.equipo_local_id][s] += 1
                    historial[p.equipo_visita_id][s] += 1
        else:
            por_programar.append(n)
    if not por_programar:
        raise HorarioError("No quedan fechas por programar: todas ya empezaron o ya tienen horario.")

    partidos_eq = Counter()
    for ps in por_fecha.values():
        for p in ps:
            partidos_eq[p.equipo_local_id] += 1
            partidos_eq[p.equipo_visita_id] += 1
    fechas = [[(p.equipo_local_id, p.equipo_visita_id) for p in por_fecha[n]] for n in por_programar]
    asignacion, resumen = balancear_horarios(fechas, len(plantilla), niveles_de(plantilla), historial,
                                             partidos_eq, semilla=semilla)

    # `inicio` es la semana de la primera fecha que todavía no empieza (la que
    # muestra la pantalla), aunque esa fecha se respete y no se reprograme.
    primera = min(n for n in por_fecha if n not in empezadas)
    cambiados = []
    for n, slots in zip(por_programar, asignacion):
        base = inicio + timedelta(days=7 * (n - primera))
        for p, s in zip(por_fecha[n], slots):
            if s is None:
                p.fecha_hora = None
            else:
                dia, hora, cancha = plantilla[s]
                fecha = base + timedelta(days=(dia - base.weekday()) % 7)
                p.fecha_hora = timezone.make_aware(datetime.combine(fecha, hora))
                p.cancha = cancha
            cambiados.append(p)
    Partido.objects.bulk_update(cambiados, ['fecha_hora', 'cancha'])
    resumen.update({
        'fechas': len(por_programar),
        'partidos': len(cambiados),
        'desde': por_programar[0],
        'hasta': por_programar[-1],
        'horarios': len(plantilla),
        'max_por_fecha': max(len(f) for f in fechas),
    })
    return resumen
