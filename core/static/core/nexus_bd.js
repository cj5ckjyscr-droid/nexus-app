/* Base de datos local de NEXUS (IndexedDB). La usan la página y el service
   worker, así que no depende de nada del navegador más allá de indexedDB.
   Guarda solo: tablas visitadas (título y fecha), las planillas de vocalía de
   este dispositivo y sus cambios por subir. Nunca datos de dinero ni de contacto. */
(function (g) {
    'use strict';
    var NOMBRE = 'nexus', VERSION = 1;
    var promesa = null;

    function abrir() {
        if (promesa) return promesa;
        promesa = new Promise(function (ok, mal) {
            if (!g.indexedDB) { mal(new Error('Sin IndexedDB')); return; }
            var req = g.indexedDB.open(NOMBRE, VERSION);
            req.onupgradeneeded = function () {
                var db = req.result;
                if (!db.objectStoreNames.contains('paginas')) db.createObjectStore('paginas', { keyPath: 'url' });
                if (!db.objectStoreNames.contains('planillas')) db.createObjectStore('planillas', { keyPath: 'partido' });
                if (!db.objectStoreNames.contains('eventos')) {
                    var ev = db.createObjectStore('eventos', { keyPath: 'codigo' });
                    ev.createIndex('partido', 'partido');
                }
                if (!db.objectStoreNames.contains('ajustes')) db.createObjectStore('ajustes', { keyPath: 'clave' });
            };
            req.onsuccess = function () {
                var db = req.result;
                db.onversionchange = function () { db.close(); promesa = null; };
                ok(db);
            };
            req.onerror = function () { promesa = null; mal(req.error); };
        });
        return promesa;
    }

    function tx(almacen, modo, fn) {
        return abrir().then(function (db) {
            return new Promise(function (ok, mal) {
                var t = db.transaction(almacen, modo), resultado;
                var s = t.objectStore(almacen);
                Promise.resolve(fn(s)).then(function (r) { resultado = r; });
                t.oncomplete = function () { ok(resultado); };
                t.onerror = function () { mal(t.error); };
                t.onabort = function () { mal(t.error || new Error('abortada')); };
            });
        });
    }

    function pedir(req) {
        return new Promise(function (ok, mal) { req.onsuccess = function () { ok(req.result); }; req.onerror = function () { mal(req.error); }; });
    }

    g.NexusBD = {
        abrir: abrir,
        poner: function (almacen, valor) { return tx(almacen, 'readwrite', function (s) { return pedir(s.put(valor)); }); },
        leer: function (almacen, clave) { return tx(almacen, 'readonly', function (s) { return pedir(s.get(clave)); }); },
        todos: function (almacen) { return tx(almacen, 'readonly', function (s) { return pedir(s.getAll()); }); },
        borrar: function (almacen, clave) { return tx(almacen, 'readwrite', function (s) { return pedir(s.delete(clave)); }); },
        porIndice: function (almacen, indice, valor) {
            return tx(almacen, 'readonly', function (s) { return pedir(s.index(indice).getAll(valor)); });
        },
        borrarTodo: function () {
            promesa = null;
            return new Promise(function (ok) {
                var req = g.indexedDB.deleteDatabase(NOMBRE);
                req.onsuccess = req.onerror = req.onblocked = function () { ok(); };
            });
        },
    };
})(typeof self !== 'undefined' ? self : window);
