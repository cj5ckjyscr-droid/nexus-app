/* Cola de la vocalía: sube al servidor los cambios guardados en el teléfono.
   La usan la pantalla de vocalía y el service worker (para subir con la app
   cerrada en Android). Cada cambio lleva su código único: si una subida se
   corta y se repite, el servidor no lo aplica dos veces. */
(function (g) {
    'use strict';
    var LOTE = 50;
    var subiendo = {};

    function BD() { return g.NexusBD; }

    function pendientes(partido) {
        return BD().porIndice('eventos', 'partido', partido).then(function (es) {
            return es.sort(function (a, b) { return a.orden - b.orden; });
        });
    }

    function csrf() {
        return BD().leer('ajustes', 'csrf').then(function (r) { return r ? r.valor : ''; });
    }

    /* Sube todo lo pendiente de un partido, por lotes y en orden. Devuelve la
       última respuesta del servidor (o null si no había nada o no hay red). */
    function subirPartido(partido, alResultado) {
        if (subiendo[partido]) return subiendo[partido];
        var ultima = null;
        var tarea = Promise.all([BD().leer('planillas', partido), csrf()]).then(function (r) {
            var pl = r[0], token = r[1];
            if (!pl) return null;
            function vuelta() {
                return pendientes(partido).then(function (lista) {
                    if (!lista.length) return ultima;
                    var lote = lista.slice(0, LOTE);
                    return fetch('/api/vocalia/' + partido + '/eventos', {
                        method: 'POST', credentials: 'same-origin',
                        headers: { 'Content-Type': 'application/json', 'X-CSRFToken': token, 'X-Requested-With': 'fetch' },
                        body: JSON.stringify({
                            dispositivo: pl.dispositivo, etiqueta: pl.etiqueta, turno: pl.turno,
                            desconectado_desde: pl.desconectado_desde || null,
                            eventos: lote.map(function (e) { return { codigo: e.codigo, tipo: e.tipo, jugador: e.jugador, datos: e.datos }; }),
                        }),
                    }).then(function (resp) {
                        if (!resp.ok) throw new Error('HTTP ' + resp.status);
                        return resp.json();
                    }).then(function (datos) {
                        ultima = datos;
                        // Toda respuesta es final (aplicado, ya estaba, rechazado o en revisión): sale de la cola.
                        return Promise.all(datos.resultados.map(function (res) {
                            if (alResultado) alResultado(res);
                            return BD().borrar('eventos', res.codigo);
                        })).then(function () {
                            // Se relee: la pantalla pudo guardar algo (faltas, borrador del acta) mientras tanto.
                            return BD().leer('planillas', partido);
                        }).then(function (actual) {
                            pl = actual || pl;
                            pl.servidor = datos.estado;
                            pl.desconectado_desde = null;
                            if (!datos.planilla || !datos.planilla.es_mia) pl.turno = null;
                            return BD().poner('planillas', pl);
                        }).then(function () {
                            return vuelta();
                        });
                    });
                });
            }
            return vuelta();
        });
        subiendo[partido] = tarea;
        var limpiar = function () { delete subiendo[partido]; };
        tarea.then(limpiar, limpiar);
        return tarea;
    }

    function subirTodo() {
        return BD().todos('planillas').then(function (ps) {
            return ps.reduce(function (cadena, p) {
                return cadena.then(function () { return subirPartido(p.partido).catch(function () { /* se reintenta luego */ }); });
            }, Promise.resolve());
        });
    }

    g.NexusCola = { pendientes: pendientes, subirPartido: subirPartido, subirTodo: subirTodo };
})(typeof self !== 'undefined' ? self : window);
