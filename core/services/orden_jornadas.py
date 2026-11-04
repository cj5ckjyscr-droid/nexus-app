"""Orden equitativo de los partidos dentro de cada jornada.

El método del círculo deja siempre al mismo equipo en el primer partido de
cada jornada (y a los demás casi siempre en el mismo lugar). Aquí se
reordenan los partidos de cada jornada para que todos los equipos pasen por
todos los lugares: primer partido, segundo, ..., último.

Reglas:
- Límite fuerte: ningún equipo ocupa el mismo lugar más de X veces, con
  X = techo(partidos del equipo / partidos por jornada).
- Reparto parejo: se minimiza la suma de cuadrados de las repeticiones, y lo
  mismo por tercios (inicio, medio y final de la jornada), para que nadie
  abra o cierre siempre.
- Búsqueda: cada jornada se ordena de forma óptima (método húngaro) con las
  demás fijas; se repite endureciendo el castigo y con ruido decreciente.

Solo cambia el orden: los cruces de cada jornada, la localía, el día y la
hora (que el organizador pone a mano) quedan igual.
"""
import math
import random
from collections import Counter, defaultdict

from django.db import transaction

from ..models import DetallePartido, EdicionPartido, Partido, Sancion

CASTIGO_EXCESO = 1000.0       # por cada vez que un equipo supera X en un lugar
PESOS = (1.0, 0.15)            # lugar exacto · tercio de la jornada


class OrdenError(Exception):
    pass


def niveles_de_puestos(n):
    """Escalas: el lugar exacto y el tercio de la jornada (inicio/medio/final)."""
    exacto = list(range(n))
    if n < 3:
        return [exacto]
    return [exacto, [i * 3 // n for i in range(n)]]


def limite_por_lugar(partidos_por_equipo, total_lugares):
    """X = techo(partidos del equipo que más juega / lugares por jornada)."""
    mayor = max(partidos_por_equipo.values(), default=0)
    return max(1, math.ceil(mayor / max(1, total_lugares)))


def _costo_total(cuenta, limite, usar=None):
    total = 0.0
    for k, por_equipo in enumerate(cuenta[:usar]):
        for fila in por_equipo:
            for c in fila:
                total += PESOS[k] * c * c
                if k == 0 and c > limite:
                    total += CASTIGO_EXCESO * (c - limite)
    return total


def balancear_puestos(fechas, total_lugares, niveles=None, historial=None, partidos_por_equipo=None,
                       semilla=11, segundos=5.0):
    """Asigna un lugar (1.º, 2.º...) a cada partido.

    fechas: lista de fechas; cada una es una lista de partidos (local, visita).
    total_lugares: cuántos lugares (partidos) hay por jornada (índices 0..n-1).
    niveles: escalas de agrupación (ver `niveles_de_puestos`); por defecto solo exacto.
    historial: {equipo: Counter(lugar)} de partidos ya jugados que cuentan
        para la equidad pero no se mueven.
    partidos_por_equipo: total de partidos de cada equipo en el campeonato
        (para X); por defecto se cuenta con fechas + historial.
    segundos: tiempo máximo de búsqueda.

    Devuelve (asignacion, resumen). `asignacion[f][i]` es el lugar
    del partido i de la fecha f, o None si en esa fecha no alcanzaron los
    lugares.

    Cómo busca: dentro de una fecha cada equipo juega una sola vez, así que el
    costo se separa por (partido, lugar) y la mejor forma de repartir esa
    fecha, con las demás fijas, es un problema de asignación que el método
    húngaro resuelve de forma exacta. Se recorren las fechas una y otra vez
    con un castigo por pasarse de X que empieza suave y se endurece, y con un
    ruido que va bajando (para escapar de óptimos locales). Se guarda siempre
    la mejor solución real encontrada. Primero se atiende solo el lugar
    exacto (la regla fuerte) y después se pule el reparto por tercios sin
    permitir excesos nuevos."""
    import time as reloj
    fin = reloj.monotonic() + segundos
    niveles = niveles or [list(range(total_lugares))]
    historial = historial or {}
    if partidos_por_equipo is None:
        partidos_por_equipo = Counter()
        for ronda in fechas:
            for a, b in ronda:
                partidos_por_equipo[a] += 1
                partidos_por_equipo[b] += 1
        for eq, cnt in historial.items():
            partidos_por_equipo[eq] += sum(cnt.values())
    limite = limite_por_lugar(partidos_por_equipo, total_lugares)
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
        n = min(len(ronda), total_lugares)
        costos = [[costo_lugar(a, s, castigo) + costo_lugar(b, s, castigo) + rng.random() * ruido
                   for s in range(total_lugares)] for a, b in ronda[:n]]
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

    # Etapa 1 · regla fuerte: solo cuenta el lugar exacto (límite X y
    # reparto parejo). Construcción inicial fecha por fecha y luego búsqueda.
    for f in activas:
        optimizar(f, CASTIGO_EXCESO, 1e-6)

    mejor = [x[:] for x in asig]
    mejor_costo = _costo_total(cuenta, limite, usar)
    etapas = [(2.0, 3.0), (4.0, 2.0), (8.0, 1.5), (16.0, 1.0), (40.0, .6), (CASTIGO_EXCESO, .3), (CASTIGO_EXCESO, 1e-6)]
    fin_etapa1 = reloj.monotonic() + segundos * (.8 if len(niveles) > 1 else 1)
    vuelta = 0
    while total_lugares > 1 and len(activas) > 1 and reloj.monotonic() < fin_etapa1:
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

    # Etapa 2 · pulido: ahora cuenta también el tercio de la jornada (que
    # nadie abra ni cierre siempre). El castigo por pasar
    # de X queda al máximo, así que este pulido nunca agrega excesos.
    if len(niveles) > 1 and total_lugares > 1:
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

    return mejor, resumen_equidad(fechas, mejor, total_lugares, historial, limite)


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


def resumen_equidad(fechas, asignacion, total_lugares, historial=None, limite=None):
    """Cuántas veces juega cada equipo en cada lugar y si se respeta X."""
    cuenta = defaultdict(Counter)
    for eq, cnt in (historial or {}).items():
        cuenta[eq].update(cnt)
    for ronda, slots in zip(fechas, asignacion):
        for (a, b), s in zip(ronda, slots):
            if s is not None:
                cuenta[a][s] += 1
                cuenta[b][s] += 1
    if limite is None:
        limite = limite_por_lugar({e: sum(c.values()) for e, c in cuenta.items()}, total_lugares)
    maximo = max((v for c in cuenta.values() for v in c.values()), default=0)
    excedidos = [e for e, c in cuenta.items() if any(v > limite for v in c.values())]
    return {
        'limite': limite,
        'maximo': maximo,
        'excedidos': excedidos,
        'cuenta': cuenta,
        'sin_lugar': sum(1 for slots in asignacion for s in slots if s is None),
    }



# ---------------------------------------------------------------------------
# Uso desde el fixture
# ---------------------------------------------------------------------------

def ordenar_jornadas(jornadas, historial=None, semilla=11, segundos=3.0):
    """Reordena los partidos de cada jornada. `jornadas`: lista de listas de
    (local, visita) con cualquier valor que identifique al equipo. Devuelve
    las mismas jornadas con los mismos partidos, en otro orden."""
    jornadas = [list(j) for j in jornadas]
    n = max((len(j) for j in jornadas), default=0)
    if n < 2 or len(jornadas) < 2 and not historial:
        return jornadas
    asignacion, _ = balancear_puestos(jornadas, n, niveles_de_puestos(n), historial,
                                      semilla=semilla, segundos=segundos)
    return [[par for _, par in sorted(zip(lugares, j), key=lambda t: t[0])]
            for j, lugares in zip(jornadas, asignacion)]


def _orden_en_pantalla(p):
    """Mismo orden con el que se listan los partidos de una jornada."""
    return (p.fecha_hora is None, p.fecha_hora.timestamp() if p.fecha_hora else 0, p.id)


def _por_grupo_y_jornada(torneo):
    from .campeonato import etapa_regular
    partidos = list(Partido.objects.filter(torneo=torneo, etapa=etapa_regular(torneo))
                    .select_related('equipo_local'))
    tocados = set(DetallePartido.objects.filter(partido__in=partidos).values_list('partido_id', flat=True))
    tocados |= set(EdicionPartido.objects.filter(partido__in=partidos).values_list('partido_id', flat=True))
    tocados |= set(Sancion.objects.filter(partido__in=partidos).values_list('partido_id', flat=True))
    grupos = defaultdict(lambda: defaultdict(list))
    for p in partidos:
        grupos[p.equipo_local.grupo or ''][p.numero_fecha].append(p)
    for jornadas in grupos.values():
        for ps in jornadas.values():
            ps.sort(key=_orden_en_pantalla)
    return grupos, tocados


def _libre(ps, tocados):
    """Una jornada se puede reordenar si nadie la jugó ni la programó."""
    return all(p.estado == 'PROG' and not p.fecha_hora and p.id not in tocados for p in ps)


def jornadas_reordenables(torneo):
    grupos, tocados = _por_grupo_y_jornada(torneo)
    return sorted({n for jornadas in grupos.values() for n, ps in jornadas.items() if _libre(ps, tocados)})


@transaction.atomic
def reordenar_jornadas_pendientes(torneo, semilla=11):
    """Reordena las jornadas que nadie jugó ni programó todavía. Las demás no
    se tocan, pero el lugar que cada equipo ya ocupó en ellas cuenta para el
    reparto. Devuelve un resumen."""
    grupos, tocados = _por_grupo_y_jornada(torneo)
    if not grupos:
        raise OrdenError("Este campeonato todavía no tiene fixture.")
    cambiados, reordenadas, limite, excedidos, abre = [], set(), 1, 0, Counter()
    for jornadas in grupos.values():
        historial, libres = defaultdict(Counter), []
        for n in sorted(jornadas):
            ps = jornadas[n]
            if _libre(ps, tocados):
                libres.append(n)
            else:
                for i, p in enumerate(ps):
                    historial[p.equipo_local_id][i] += 1
                    historial[p.equipo_visita_id][i] += 1
        if not libres:
            continue
        pares = [[(p.equipo_local_id, p.equipo_visita_id) for p in jornadas[n]] for n in libres]
        lugares = max(len(ps) for ps in jornadas.values())
        if lugares < 2:
            continue
        asignacion, resumen = balancear_puestos(pares, lugares, niveles_de_puestos(lugares), historial,
                                                semilla=semilla, segundos=4.0 / len(grupos))
        limite = max(limite, resumen['limite'])
        excedidos += len(resumen['excedidos'])
        for eq, cnt in resumen['cuenta'].items():
            abre[eq] = cnt.get(0, 0)
        for n, ps_pares, slots in zip(libres, pares, asignacion):
            nuevo = [par for _, par in sorted(zip(slots, ps_pares), key=lambda t: t[0])]
            filas = sorted(jornadas[n], key=lambda p: p.id)
            for p, (local, visita) in zip(filas, nuevo):
                if (p.equipo_local_id, p.equipo_visita_id) != (local, visita):
                    p.equipo_local_id, p.equipo_visita_id = local, visita
                    cambiados.append(p)
            reordenadas.add(n)
    if not reordenadas:
        raise OrdenError("No hay jornadas para ordenar: todas ya se jugaron o ya tienen día y hora.")
    Partido.objects.bulk_update(cambiados, ['equipo_local', 'equipo_visita'])
    return {'jornadas': sorted(reordenadas), 'limite': limite, 'excedidos': excedidos,
            'max_abre': max(abre.values(), default=0)}
