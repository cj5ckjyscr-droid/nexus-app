/* NEXUS como app instalable: registro del service worker, botón «Instalar app»,
   aviso de copia sin conexión y limpieza de lo guardado al cerrar sesión. */
(function () {
    'use strict';
    var BD = window.NexusBD;
    var ESTADISTICAS = [/^\/$/, /^\/cancha\/[^/]+\/$/, /^\/campeonato\/\d+\/$/, /^\/llaves\/\d+\/$/, /^\/posiciones(_fase2)?\/\d+\/$/,
                        /^\/goleadores\/\d+\/$/, /^\/estadisticas\/\d+\/$/, /^\/proxima-jornada\/\d+\/$/];
    var MAX_PAGINAS = 30;
    var oyentes = [];

    var App = {
        enLinea: function () { return navigator.onLine; },
        alCambiarConexion: function (fn) { oyentes.push(fn); },
        esInstalada: function () {
            return (window.matchMedia && matchMedia('(display-mode: standalone)').matches) || navigator.standalone === true;
        },
        esIOS: function () {
            return /iphone|ipad|ipod/i.test(navigator.userAgent) || (navigator.platform === 'MacIntel' && navigator.maxTouchPoints > 1);
        },
        paginasGuardadas: function () {
            if (!BD) return Promise.resolve([]);
            return BD.todos('paginas').then(function (ps) {
                return ps.sort(function (a, b) { return b.fecha < a.fecha ? -1 : 1; });
            }).catch(function () { return []; });
        },
        planillasGuardadas: function () {
            if (!BD) return Promise.resolve([]);
            return Promise.all([BD.todos('planillas'), BD.todos('eventos')]).then(function (r) {
                return r[0].map(function (p) {
                    return { url: p.url, titulo: p.titulo, pendientes: r[1].filter(function (e) { return e.partido === p.partido; }).length };
                });
            }).catch(function () { return []; });
        },
        pendientesTotales: function () {
            if (!BD) return Promise.resolve(0);
            return BD.todos('eventos').then(function (es) { return es.length; }).catch(function () { return 0; });
        },
    };
    window.NexusApp = App;

    function actualizarConexion() {
        if (document.body) document.body.toggleAttribute('data-sin-red', !navigator.onLine);
        oyentes.forEach(function (fn) { try { fn(navigator.onLine); } catch (e) { /* nada */ } });
    }
    window.addEventListener('online', actualizarConexion);
    window.addEventListener('offline', actualizarConexion);

    /* ---------- Service worker ---------- */
    if ('serviceWorker' in navigator && (location.protocol === 'https:' || location.hostname === 'localhost' || location.hostname === '127.0.0.1')) {
        window.addEventListener('load', function () {
            navigator.serviceWorker.register('/sw.js', { scope: '/' }).catch(function () { /* el sitio sigue funcionando sin app */ });
        });
    }

    /* ---------- Tablas visitadas: quedan disponibles sin señal ---------- */
    function recordarPagina() {
        var copia = document.querySelector('meta[name="nexus-copia"]');
        if (copia || !BD || !ESTADISTICAS.some(function (r) { return r.test(location.pathname); })) return;
        var titulo = (document.title || '').replace(/\s*\|\s*NEXUS SPORTOPS\s*$/i, '').trim() || location.pathname;
        BD.poner('paginas', { url: location.pathname, titulo: titulo, fecha: new Date().toISOString() }).then(function () {
            return BD.todos('paginas');
        }).then(function (ps) {
            ps.sort(function (a, b) { return b.fecha < a.fecha ? -1 : 1; });
            ps.slice(MAX_PAGINAS).forEach(function (p) { BD.borrar('paginas', p.url); });
        }).catch(function () { /* sin almacenamiento: no pasa nada */ });
    }

    /* La página viene de la copia guardada: se avisa desde cuándo es. */
    function avisarCopia() {
        var copia = document.querySelector('meta[name="nexus-copia"]');
        if (!copia) return;
        var f = copia.content ? new Date(copia.content) : null;
        var hora = f && !isNaN(f) ? f.toLocaleString('es-EC', { weekday: 'long', hour: '2-digit', minute: '2-digit', hour12: false }) : '';
        var b = document.createElement('div');
        b.className = 'nx-copia';
        b.setAttribute('role', 'status');
        b.innerHTML = '<i class="bi bi-cloud-slash" aria-hidden="true"></i><span>Sin conexión. Estás viendo lo guardado' + (hora ? ' el ' + hora : '') + '.</span>';
        document.body.prepend(b);
        // Sin red no hay nada que enviar desde una copia: se bloquean los formularios.
        document.querySelectorAll('form').forEach(function (f) { f.setAttribute('data-copia', ''); });
    }

    /* ---------- Botón «Instalar app» ---------- */
    var avisoInstalar = null;
    window.addEventListener('beforeinstallprompt', function (e) {
        e.preventDefault();
        avisoInstalar = e;
        mostrarBotones();
    });
    window.addEventListener('appinstalled', function () { avisoInstalar = null; ocultarBotones(); });

    function mostrarBotones() {
        if (App.esInstalada()) return;
        document.querySelectorAll('[data-instalar]').forEach(function (b) { b.hidden = false; });
    }
    function ocultarBotones() { document.querySelectorAll('[data-instalar]').forEach(function (b) { b.hidden = true; }); }

    function pasosIOS() {
        var m = document.getElementById('nxInstalarIOS');
        if (!m) {
            m = document.createElement('div');
            m.id = 'nxInstalarIOS';
            m.className = 'nx-ios';
            m.setAttribute('role', 'dialog');
            m.setAttribute('aria-modal', 'true');
            m.setAttribute('aria-labelledby', 'nxIOSTitulo');
            m.innerHTML =
                '<div class="nx-ios-hoja">' +
                '<h2 id="nxIOSTitulo">Instala NEXUS en tu iPhone</h2>' +
                '<p>Tres toques en Safari y queda con su ícono, a pantalla completa.</p>' +
                '<ol>' +
                '<li><span class="nx-ios-ico"><i class="bi bi-box-arrow-up"></i></span><span>Toca <b>Compartir</b> en la barra de Safari.</span></li>' +
                '<li><span class="nx-ios-ico"><i class="bi bi-plus-square"></i></span><span>Elige <b>Agregar a pantalla de inicio</b>.</span></li>' +
                '<li><span class="nx-ios-ico"><i class="bi bi-check2"></i></span><span>Toca <b>Agregar</b>. Abre NEXUS desde su ícono.</span></li>' +
                '</ol>' +
                '<p class="nx-ios-nota">Si estás en otra app (WhatsApp, Chrome), abre primero esta página en Safari.</p>' +
                '<button type="button" class="nx-ios-cerrar">Entendido</button>' +
                '</div>';
            document.body.appendChild(m);
            m.addEventListener('click', function (e) {
                if (e.target === m || e.target.closest('.nx-ios-cerrar')) m.classList.remove('abierto');
            });
        }
        m.classList.add('abierto');
        m.querySelector('.nx-ios-cerrar').focus();
    }

    document.addEventListener('click', function (e) {
        var b = e.target.closest('[data-instalar]');
        if (!b) return;
        e.preventDefault();
        if (avisoInstalar) {
            avisoInstalar.prompt();
            avisoInstalar.userChoice.finally(function () { avisoInstalar = null; ocultarBotones(); });
        } else if (App.esIOS()) {
            pasosIOS();
        }
    });

    /* ---------- Cerrar sesión: nada pendiente y nada guardado en el teléfono ---------- */
    window.addEventListener('submit', function (e) {
        var f = e.target;
        if (!f.action || !/\/logout\/?$/.test(new URL(f.action, location.href).pathname)) return;
        e.preventDefault();
        e.stopImmediatePropagation();
        App.pendientesTotales().then(function (n) {
            if (n > 0) {
                alertaPendientes(n);
                return;
            }
            var limpiar = [];
            if (navigator.serviceWorker && navigator.serviceWorker.controller) navigator.serviceWorker.controller.postMessage({ tipo: 'limpiar' });
            if (window.caches) limpiar.push(caches.keys().then(function (ks) {
                return Promise.all(ks.filter(function (k) { return k.indexOf('nexus-') === 0; }).map(function (k) { return caches.delete(k); }));
            }));
            if (BD) limpiar.push(BD.borrarTodo());
            Promise.all(limpiar).finally(function () { HTMLFormElement.prototype.submit.call(f); });
        });
    }, true);

    function alertaPendientes(n) {
        var a = document.createElement('div');
        a.className = 'nx-ios abierto';
        a.setAttribute('role', 'alertdialog');
        a.innerHTML = '<div class="nx-ios-hoja"><h2>Tienes ' + n + (n === 1 ? ' cambio' : ' cambios') + ' de vocalía sin subir</h2>' +
            '<p>Si cierras sesión ahora se perderían. Conéctate a internet y abre la planilla del partido: se suben solos. Después podrás cerrar sesión.</p>' +
            '<button type="button" class="nx-ios-cerrar">Entendido</button></div>';
        document.body.appendChild(a);
        a.addEventListener('click', function (e) { if (e.target === a || e.target.closest('.nx-ios-cerrar')) a.remove(); });
    }

    function iniciar() {
        actualizarConexion();
        avisarCopia();
        recordarPagina();
        if (App.esIOS() && !App.esInstalada()) mostrarBotones();
    }
    if (document.readyState === 'loading') document.addEventListener('DOMContentLoaded', iniciar); else iniciar();
})();
