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
    window.addEventListener('appinstalled', function () {
        avisoInstalar = null; ocultarBotones();
        document.dispatchEvent(new CustomEvent('nexus:instalada'));
    });

    // «Instalar app» se ve siempre que NEXUS no esté instalada: si el navegador
    // permite instalar con un toque lo hace; si no, el enlace lleva a la guía /instalar/.
    function mostrarBotones() {
        if (App.esInstalada()) return;
        document.querySelectorAll('[data-instalar]').forEach(function (b) { b.hidden = false; });
        document.dispatchEvent(new CustomEvent('nexus:puede-instalar'));
    }
    function ocultarBotones() { document.querySelectorAll('[data-instalar]').forEach(function (b) { b.hidden = true; }); }
    if (document.readyState === 'loading') document.addEventListener('DOMContentLoaded', mostrarBotones); else mostrarBotones();

    window.NexusInstalar = {
        directo: function () { return !!avisoInstalar; },
        instalada: function () { return App.esInstalada(); },
        instalar: function () {
            if (!avisoInstalar) return Promise.resolve(false);
            var aviso = avisoInstalar;
            aviso.prompt();
            return aviso.userChoice.then(function (r) { avisoInstalar = null; return r.outcome === 'accepted'; });
        }
    };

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
        if (!b || !avisoInstalar) return;  // sin instalación directa, el enlace abre la guía
        e.preventDefault();
        window.NexusInstalar.instalar().then(function (ok) { if (ok) ocultarBotones(); });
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

    /* ---------- Avisos push ---------- */
    function csrf() { var m = document.querySelector('meta[name="csrf-token"]'); return m ? m.content : ''; }
    function enviarJSON(url, datos) {
        return fetch(url, {
            method: 'POST', credentials: 'same-origin',
            headers: { 'Content-Type': 'application/json', 'X-CSRFToken': csrf(), 'X-Requested-With': 'fetch' },
            body: JSON.stringify(datos),
        }).then(function (r) { return r.json().then(function (d) { if (!r.ok) throw new Error(d.error || 'Error'); return d; }); });
    }
    function claveBinaria(b64) {
        var relleno = '='.repeat((4 - b64.length % 4) % 4), crudo = atob((b64 + relleno).replace(/-/g, '+').replace(/_/g, '/'));
        var arr = new Uint8Array(crudo.length);
        for (var i = 0; i < crudo.length; i++) arr[i] = crudo.charCodeAt(i);
        return arr;
    }
    var Avisos = {
        soportados: function () { return 'serviceWorker' in navigator && 'PushManager' in window && 'Notification' in window; },
        // En iPhone los avisos solo funcionan con la app instalada en la pantalla de inicio.
        requiereInstalar: function () { return App.esIOS() && !App.esInstalada(); },
        suscripcion: function () {
            if (!Avisos.soportados()) return Promise.resolve(null);
            return navigator.serviceWorker.ready.then(function (reg) { return reg.pushManager.getSubscription(); });
        },
        activar: function () {
            if (Avisos.requiereInstalar()) { pasosIOS(); return Promise.reject(new Error('instalar')); }
            if (!Avisos.soportados()) return Promise.reject(new Error('Este navegador no permite avisos.'));
            return Notification.requestPermission().then(function (permiso) {
                if (permiso !== 'granted') throw new Error('Los avisos están bloqueados. Actívalos en los permisos del navegador.');
                return Promise.all([navigator.serviceWorker.ready, fetch('/push/clave').then(function (r) { return r.json(); })]);
            }).then(function (r) {
                if (!r[1].clave) throw new Error('Los avisos aún no están activos en NEXUS.');
                return r[0].pushManager.getSubscription().then(function (sub) {
                    return sub || r[0].pushManager.subscribe({ userVisibleOnly: true, applicationServerKey: claveBinaria(r[1].clave) });
                });
            }).then(function (sub) {
                return enviarJSON('/push/suscribir', sub.toJSON()).then(function () {
                    localStorage.setItem('nexus-push-usuario', usuarioActual());
                    marcarBotonAvisos();
                    return sub;
                });
            });
        },
    };
    App.avisos = Avisos;
    function usuarioActual() { var m = document.querySelector('meta[name="nexus-usuario"]'); return (m && m.content) || ''; }

    /* Si cambió la sesión en este teléfono (otro usuario o nadie), el servidor
       lo sabe enseguida: los avisos privados no le llegan a quien no es. */
    function sincronizarAvisos() {
        if (!Avisos.soportados() || Notification.permission !== 'granted' || !navigator.onLine) return;
        if (localStorage.getItem('nexus-push-usuario') === usuarioActual()) return;
        Avisos.suscripcion().then(function (sub) {
            if (!sub) return;
            return enviarJSON('/push/suscribir', sub.toJSON()).then(function () { localStorage.setItem('nexus-push-usuario', usuarioActual()); });
        }).catch(function () { /* se reintenta en la próxima página */ });
    }

    function marcarBotonAvisos() {
        var items = document.querySelectorAll('[data-avisos]');
        if (!items.length) return;
        if (!Avisos.soportados() && !Avisos.requiereInstalar()) return;
        if (Avisos.soportados() && Notification.permission === 'denied') return;
        Avisos.suscripcion().then(function (sub) {
            items.forEach(function (b) { b.hidden = !!sub; });
        });
    }

    function pintarSeguir(b, siguiendo) {
        b.setAttribute('aria-pressed', siguiendo ? 'true' : 'false');
        b.classList.toggle('siguiendo', siguiendo);
        var i = b.querySelector('.bi');
        if (i) { i.classList.toggle('bi-bell-fill', siguiendo); i.classList.toggle('bi-bell', !siguiendo); }
        var t = b.querySelector('[data-texto]');
        if (t) t.textContent = siguiendo ? 'Siguiendo' : 'Seguir';
    }
    function prepararSeguir() {
        document.querySelectorAll('[data-seguir-torneo]').forEach(function (b) {
            if (!Avisos.soportados() && !Avisos.requiereInstalar()) return;
            b.hidden = false;
            Avisos.suscripcion().then(function (sub) {
                if (!sub) return;
                return fetch('/push/siguiendo?torneo=' + b.dataset.seguirTorneo + '&endpoint=' + encodeURIComponent(sub.endpoint))
                    .then(function (r) { return r.json(); }).then(function (d) { pintarSeguir(b, d.siguiendo); });
            }).catch(function () { /* sin red */ });
        });
    }

    var avisoT = null;
    function avisar(texto) {
        var t = document.getElementById('nxAviso');
        if (!t) { t = document.createElement('div'); t.id = 'nxAviso'; t.className = 'nx-aviso'; t.setAttribute('role', 'status'); document.body.appendChild(t); }
        t.textContent = texto;
        t.classList.add('ver');
        clearTimeout(avisoT);
        avisoT = setTimeout(function () { t.classList.remove('ver'); }, 3200);
    }
    App.avisar = avisar;

    document.addEventListener('click', function (e) {
        var b = e.target.closest('[data-avisos]');
        if (b) {
            e.preventDefault();
            Avisos.activar().then(function () { avisar('Listo: este teléfono recibirá los avisos de NEXUS.'); })
                .catch(function (err) { if (err.message !== 'instalar') avisar(err.message); });
            return;
        }
        var s = e.target.closest('[data-seguir-torneo]');
        if (s) {
            e.preventDefault();
            if (!navigator.onLine) { avisar('Necesitas internet para seguir un campeonato.'); return; }
            s.disabled = true;
            Avisos.suscripcion().then(function (sub) { return sub || Avisos.activar(); }).then(function (sub) {
                return enviarJSON('/push/seguir', { endpoint: sub.endpoint, torneo: Number(s.dataset.seguirTorneo) });
            }).then(function (d) {
                pintarSeguir(s, d.siguiendo);
                avisar(d.siguiendo ? 'Te avisaremos cuando empiecen y terminen sus partidos, y 1 hora antes de cada uno.' : 'Ya no sigues este campeonato.');
            }).catch(function (err) { if (err.message !== 'instalar') avisar(err.message); })
                .finally(function () { s.disabled = false; });
        }
        var c = e.target.closest('[data-compartir]');
        if (c) {
            e.preventDefault();
            var datos = { title: c.dataset.titulo || document.title, text: c.dataset.texto || '', url: c.dataset.url || location.href };
            if (navigator.share) {
                navigator.share(datos).catch(function () { /* el usuario canceló */ });
            } else if (navigator.clipboard) {
                navigator.clipboard.writeText(datos.url).then(function () { avisar('Enlace copiado. Pégalo en WhatsApp o donde quieras.'); });
            } else {
                window.prompt('Copia este enlace:', datos.url);
            }
        }
    });

    function iniciar() {
        actualizarConexion();
        avisarCopia();
        recordarPagina();
        if (App.esIOS() && !App.esInstalada()) mostrarBotones();
        sincronizarAvisos();
        marcarBotonAvisos();
        prepararSeguir();
    }
    if (document.readyState === 'loading') document.addEventListener('DOMContentLoaded', iniciar); else iniciar();
})();
