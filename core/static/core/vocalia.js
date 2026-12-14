/* Planilla de vocalía que funciona con o sin internet.

   - Cada toque se guarda primero en el teléfono (IndexedDB) con un código
     único y se refleja al instante; después se sube al servidor, que vuelve a
     aplicar las reglas reales. Si una subida se repite, el servidor no duplica.
   - Un partido se lleva desde un solo dispositivo: este toma la planilla al
     abrirla con internet; si la tiene otro, aquí solo se mira.
   - Cerrar la app no pierde nada: al volver se ve todo tal como estaba. */
(function () {
    'use strict';
    var raiz = document.getElementById('vocalia');
    if (!raiz) return;
    var BD = window.NexusBD, Cola = window.NexusCola;
    var $app = document.getElementById('vzApp'), $estado = document.getElementById('vzEstado'), $soltar = document.getElementById('vzSoltar');
    var CASTIGO = 6;

    var m = location.pathname.match(/^\/vocalia\/(\d+)\/?$/);
    var partido = Number(raiz.dataset.partido || (m && m[1]) || 0);

    var S = {
        modo: 'cargando',        // cargando | mia | mirar | sin_planilla | cerrado | error
        servidor: null,          // estado oficial del partido (último conocido)
        pendientes: [],          // cambios guardados en el teléfono aún sin subir
        planilla: null,          // registro local de la planilla
        info: null,              // quién tiene la planilla (si es de otro)
        puedeForzar: false,
        lado: 'L',
        desconectadoDesde: null,
    };
    var orden = 0, ultimoGolTotal = null;

    function csrf() { var mt = document.querySelector('meta[name="csrf-token"]'); return mt ? mt.content : ''; }
    function enLinea() { return navigator.onLine; }
    function nuevoCodigo() { return window.NexusEnvio ? window.NexusEnvio.codigo() : String(Date.now()) + Math.random(); }

    /* ---------- Dispositivo ---------- */
    function etiquetaDispositivo() {
        var ua = navigator.userAgent, que = /iphone/i.test(ua) ? 'iPhone' : /ipad/i.test(ua) ? 'iPad' : /android/i.test(ua) ? 'Celular Android' : 'Computadora';
        var nav = /edg\//i.test(ua) ? 'Edge' : /crios|chrome/i.test(ua) ? 'Chrome' : /firefox|fxios/i.test(ua) ? 'Firefox' : /safari/i.test(ua) ? 'Safari' : 'navegador';
        return que + ' (' + nav + ')';
    }
    function dispositivo() {
        return BD.leer('ajustes', 'dispositivo').then(function (r) {
            if (r) return r.valor;
            var id = nuevoCodigo();
            return BD.poner('ajustes', { clave: 'dispositivo', valor: id }).then(function () { return id; });
        });
    }

    /* ---------- Servidor ---------- */
    function api(ruta, datos) {
        var opciones = { credentials: 'same-origin', headers: { 'X-Requested-With': 'fetch' } };
        if (datos) {
            opciones.method = 'POST';
            opciones.headers['Content-Type'] = 'application/json';
            opciones.headers['X-CSRFToken'] = csrf();
            opciones.body = JSON.stringify(datos);
        }
        return fetch('/api/vocalia/' + partido + '/' + ruta, opciones).then(function (r) {
            if (r.status === 403) { var e = new Error('sin permiso'); e.permiso = true; throw e; }
            if (!r.ok) throw new Error('HTTP ' + r.status);
            return r.json();
        });
    }

    /* ---------- Reglas en el teléfono (las mismas del servidor) ---------- */
    function vista() {
        var base = S.servidor;
        var v = {
            marcador: base.marcador.slice(), estado: base.estado,
            eventos: base.eventos.map(function (e) { return { jugador: e.jugador, tipo: e.tipo }; }),
            acta: null,
        };
        S.pendientes.forEach(function (p) { aplicarLocal(v, p, false); });
        return v;
    }
    function jugador(id) {
        for (var i = 0; i < S.servidor.jugadores.length; i++) if (S.servidor.jugadores[i].id === id) return S.servidor.jugadores[i];
        return null;
    }
    function cuenta(v, jid, tipo) { return v.eventos.filter(function (e) { return e.jugador === jid && e.tipo === tipo; }).length; }
    function enCancha(v, jid) { return cuenta(v, jid, 'ASIS') > 0; }
    function expulsado(v, jid) { return cuenta(v, jid, 'TR') + cuenta(v, jid, 'DA') > 0; }
    function quitarUltimo(v, jid, tipo) {
        for (var i = v.eventos.length - 1; i >= 0; i--) {
            if (v.eventos[i].jugador === jid && v.eventos[i].tipo === tipo) { v.eventos.splice(i, 1); return true; }
        }
        return false;
    }
    function lado(jid) { var j = jugador(jid); return j ? (j.lado === 'L' ? 0 : 1) : 0; }

    /* Aplica un cambio a la vista. Si `validar`, devuelve el motivo si no se puede. */
    function aplicarLocal(v, ev, validar) {
        var jid = ev.jugador, j = jid ? jugador(jid) : null;
        function no(motivo) { if (validar) return motivo; return null; }
        switch (ev.tipo) {
            case 'ASIS_ENTRA':
                if (!j) return no('Jugador desconocido.');
                if (!j.habilitado) return no(j.nombres + ' no puede jugar: ' + j.motivo + '.');
                if (!enCancha(v, jid)) v.eventos.push({ jugador: jid, tipo: 'ASIS' });
                return null;
            case 'ASIS_SALE':
                var goles = cuenta(v, jid, 'GOL');
                v.marcador[lado(jid)] = Math.max(0, v.marcador[lado(jid)] - goles);
                v.eventos = v.eventos.filter(function (e) { return e.jugador !== jid; });
                return null;
            case 'GOL': case 'TA': case 'TR': case 'STAR':
                if (!enCancha(v, jid)) return no(j.nombres + ' no está en cancha.');
                if (expulsado(v, jid)) return no(j.nombres + ' ya fue expulsado.');
                if (ev.tipo === 'STAR') {
                    if (cuenta(v, jid, 'STAR')) return no(j.nombres + ' ya es figura.');
                    if (v.eventos.filter(function (e) { return e.tipo === 'STAR'; }).length >= S.servidor.max_figuras) {
                        return no('Solo puede haber ' + S.servidor.max_figuras + ' figuras por partido.');
                    }
                }
                if (ev.tipo === 'TA' && cuenta(v, jid, 'TA')) {
                    quitarUltimo(v, jid, 'TA');
                    v.eventos.push({ jugador: jid, tipo: 'DA' });
                } else {
                    v.eventos.push({ jugador: jid, tipo: ev.tipo });
                }
                if (ev.tipo === 'GOL') v.marcador[lado(jid)] += 1;
                if (v.estado === 'PROG') v.estado = 'VIVO';
                return null;
            case 'QUITAR':
                var t = ev.datos.tipo;
                if (t === 'TA' && cuenta(v, jid, 'DA')) { quitarUltimo(v, jid, 'DA'); v.eventos.push({ jugador: jid, tipo: 'TA' }); return null; }
                if (quitarUltimo(v, jid, t) && t === 'GOL') v.marcador[lado(jid)] = Math.max(0, v.marcador[lado(jid)] - 1);
                return null;
            case 'ACTA':
                v.acta = ev.datos;
                var firmas = (ev.datos.firma_local || S.servidor.firmas[0]) && (ev.datos.firma_visita || S.servidor.firmas[1]);
                v.estado = ev.datos.finalizar && firmas ? 'JUG' : 'ACTA';
                return null;
        }
        return null;
    }

    /* ---------- Registrar un cambio ---------- */
    function registrar(tipo, jid, datos) {
        if (S.modo !== 'mia') return Promise.resolve();
        var ev = { codigo: nuevoCodigo(), partido: partido, tipo: tipo, jugador: jid || null, datos: datos || {}, orden: Date.now() * 1000 + (orden++ % 1000) };
        var motivo = aplicarLocal(vista(), ev, true);
        if (motivo) { aviso(motivo, true); return Promise.resolve(); }
        S.pendientes.push(ev);
        if (tipo === 'GOL' || tipo === 'TA' || tipo === 'TR') vibrar();
        dibujar();
        return BD.poner('eventos', ev).then(function () {
            programarSubida(0);
        }).catch(function () {
            aviso('No se pudo guardar en el teléfono. Revisa el espacio libre.', true);
        });
    }

    /* ---------- Subida ---------- */
    var temporizador = null;
    function programarSubida(ms) {
        clearTimeout(temporizador);
        temporizador = setTimeout(subir, ms);
    }
    function subir() {
        if (!S.pendientes.length || !enLinea() || !S.planilla) { pedirSyncFondo(); return Promise.resolve(); }
        estadoBarra();
        var tipos = {};
        S.pendientes.forEach(function (p) { tipos[p.codigo] = p.tipo; });
        return Cola.subirPartido(partido, function (r) {
            if (r.resultado === 'rechazado' || (r.resultado === 'ya_estaba' && r.rechazado)) aviso('No se guardó: ' + (r.motivo || 'regla del partido.'), true);
            else if (r.resultado === 'en_revision') aviso(r.motivo, true);
            else if (tipos[r.codigo] === 'ACTA' && r.mensaje) aviso(r.mensaje.replace(/^\W+\s*/, ''), r.nivel === 'error' || r.nivel === 'warning');
        }).then(function (datos) {
            return recargarLocal().then(function () {
                if (datos) {
                    if (datos.planilla && !datos.planilla.es_mia) { S.modo = 'mirar'; S.info = datos.planilla; }
                    if (datos.estado && (datos.estado.estado === 'JUG' || datos.estado.estado === 'WO')) return terminado();
                }
                dibujar();
            });
        }).catch(function () {
            estadoBarra();
            programarSubida(5000);
        });
    }
    function pedirSyncFondo() {
        if (!S.pendientes.length || !('serviceWorker' in navigator)) return;
        navigator.serviceWorker.ready.then(function (reg) {
            if (reg.sync) reg.sync.register('nexus-vocalia').catch(function () { /* no disponible */ });
        });
    }

    function recargarLocal() {
        return Promise.all([BD.leer('planillas', partido), Cola.pendientes(partido)]).then(function (r) {
            S.planilla = r[0] || null;
            S.pendientes = r[1];
            if (S.planilla && S.planilla.servidor) S.servidor = S.planilla.servidor;
        });
    }

    function guardarPlanilla(cambios) {
        return BD.leer('planillas', partido).then(function (pl) {
            pl = pl || { partido: partido };
            Object.keys(cambios).forEach(function (k) { pl[k] = cambios[k]; });
            S.planilla = pl;
            return BD.poner('planillas', pl);
        });
    }

    /* ---------- Planilla por dispositivo ---------- */
    function latir() {
        if (S.modo !== 'mia' || !enLinea() || !S.planilla || !S.planilla.turno) return;
        api('planilla', { accion: 'latido', dispositivo: S.planilla.dispositivo, turno: S.planilla.turno, pendientes: S.pendientes.length })
            .then(function (d) {
                if (d.planilla && !d.planilla.es_mia) { S.modo = 'mirar'; S.info = d.planilla; subir(); dibujar(); }
            }).catch(function () { /* sin red */ });
    }
    function mirar() {
        if (S.modo !== 'mirar' || !enLinea()) return;
        dispositivo().then(function (disp) {
            return api('estado?dispositivo=' + encodeURIComponent(disp)).then(function (d) {
                S.servidor = d.estado; S.info = d.planilla; S.puedeForzar = d.puede_forzar;
                if (d.estado.estado === 'JUG' || d.estado.estado === 'WO') return terminado();
                if (!d.planilla) return tomar('tomar');
                if (d.planilla.es_mia) return iniciarEnLinea();
                dibujar();
            });
        }).catch(function () { /* sin red */ });
    }
    function tomar(accion) {
        return dispositivo().then(function (disp) {
            return api('planilla', { accion: accion, dispositivo: disp, etiqueta: etiquetaDispositivo() });
        }).then(function (d) {
            if (accion === 'traer' && !d.ok) {
                aviso('El otro dispositivo no respondió hace poco o tiene cambios sin subir. Pídele al dueño de la cancha que te pase la planilla.', true);
            }
            return iniciarEnLinea();
        }).catch(function (e) { aviso(e.permiso ? 'Solo el dueño o el staff de la cancha pueden pasar la planilla.' : 'Necesitas internet para esto.', true); });
    }
    function soltar() {
        if (S.pendientes.length) { aviso('Primero deben subirse los cambios pendientes.', true); return; }
        api('planilla', { accion: 'soltar', dispositivo: S.planilla.dispositivo, pendientes: 0 }).then(function (d) {
            if (!d.ok) { aviso('No se pudo soltar la planilla.', true); return; }
            return BD.borrar('planillas', partido).then(function () {
                S.planilla = null; S.modo = 'mirar'; S.info = null;
                aviso('Soltaste la planilla. Otro dispositivo ya puede tomarla.');
                mirar();
            });
        }).catch(function () { aviso('Necesitas internet para soltar la planilla.', true); });
    }

    function terminado() {
        S.modo = 'cerrado';
        return BD.borrar('planillas', partido).then(dibujar, dibujar);
    }

    /* ---------- Arranque ---------- */
    function iniciarEnLinea() {
        return dispositivo().then(function (disp) {
            return api('estado?dispositivo=' + encodeURIComponent(disp)).then(function (d) {
                S.puedeForzar = d.puede_forzar;
                if (d.estado.estado === 'JUG' || d.estado.estado === 'WO') { S.servidor = d.estado; return terminado(); }
                if (!d.planilla) {
                    return api('planilla', { accion: 'tomar', dispositivo: disp, etiqueta: etiquetaDispositivo() }).then(function () {
                        return iniciarEnLinea();
                    });
                }
                S.servidor = d.estado;
                if (!d.planilla.es_mia) {
                    S.info = d.planilla;
                    S.modo = 'mirar';
                    // Si este teléfono tenía cambios guardados de antes, se suben: el servidor los dejará en revisión.
                    return recargarLocal().then(function () { S.servidor = d.estado; dibujar(); if (S.pendientes.length && S.planilla) subir(); });
                }
                return guardarPlanilla({
                    partido: partido, dispositivo: disp, etiqueta: etiquetaDispositivo(), turno: d.planilla.turno,
                    servidor: d.estado, url: location.pathname, titulo: raiz.dataset.titulo || (d.estado.local.nombre + ' vs ' + d.estado.visita.nombre),
                }).then(function () {
                    return BD.poner('ajustes', { clave: 'csrf', valor: csrf() });
                }).then(recargarLocal).then(function () {
                    S.servidor = S.pendientes.length ? S.planilla.servidor : d.estado;
                    S.modo = 'mia';
                    dibujar();
                    guardarArmazon();
                    mantenerPantalla();
                    if (navigator.storage && navigator.storage.persist) navigator.storage.persist();
                    if (S.pendientes.length) subir();
                });
            });
        });
    }

    function iniciarSinRed() {
        return recargarLocal().then(function () {
            if (S.planilla && S.planilla.turno && S.servidor) {
                S.modo = 'mia';
                if (!S.planilla.desconectado_desde) guardarPlanilla({ desconectado_desde: new Date().toISOString() });
                mantenerPantalla();
            } else {
                S.modo = 'sin_planilla';
            }
            dibujar();
        });
    }

    function iniciar() {
        if (!BD || !Cola) { $app.innerHTML = '<div class="vz-aviso"><h2>Tu navegador no permite trabajar sin internet</h2><p>Actualízalo o usa Chrome o Safari.</p></div>'; return; }
        if (!partido) {
            var guardado = location.pathname.match(/^\/vocalia\/(\d+)\/?$/);
            partido = guardado ? Number(guardado[1]) : 0;
        }
        if (!partido) { S.modo = 'error'; dibujar(); return; }
        (enLinea() ? iniciarEnLinea().catch(function (e) {
            if (e && e.permiso) { S.modo = 'error'; dibujar(); return; }
            return iniciarSinRed();
        }) : iniciarSinRed());
    }

    /* ---------- Conexión ---------- */
    // Abierta sin señal se dibujó sobre el armazón (sin cobros ni multas): al
    // volver la red, se suben los cambios y se recarga la página completa.
    var esArmazon = !raiz.dataset.partido;
    window.addEventListener('online', function () {
        if (esArmazon && /^\/vocalia\/\d+\/?$/.test(location.pathname)) {
            (S.modo === 'mia' ? subir() : Promise.resolve()).then(function () {
                if (!S.pendientes.length) location.reload();
            });
            return;
        }
        if (S.modo === 'sin_planilla' || S.modo === 'cargando') { iniciar(); return; }
        if (S.modo === 'mia') subir().then(latir);
        if (S.modo === 'mirar') mirar();
        estadoBarra();
    });
    window.addEventListener('offline', function () {
        if (S.modo === 'mia') guardarPlanilla({ desconectado_desde: (S.planilla && S.planilla.desconectado_desde) || new Date().toISOString() });
        estadoBarra();
    });
    document.addEventListener('visibilitychange', function () {
        if (document.visibilityState !== 'visible') return;
        if (S.modo === 'mia') { subir(); mantenerPantalla(); }
        if (S.modo === 'mirar') mirar();
    });
    setInterval(latir, 20000);
    setInterval(mirar, 10000);
    setInterval(function () { if (S.pendientes.length) subir(); }, 15000);
    if (navigator.serviceWorker) navigator.serviceWorker.addEventListener('message', function (e) {
        if (e.data && e.data.tipo === 'sincronizar' && S.modo === 'mia') subir();
    });
    window.NexusVocalia = { pendientes: function () { return S.pendientes.length; }, sincronizar: subir };

    /* ---------- Funciones del teléfono ---------- */
    var candado = null;
    function mantenerPantalla() {
        if (!('wakeLock' in navigator) || document.visibilityState !== 'visible' || candado) return;
        navigator.wakeLock.request('screen').then(function (c) {
            candado = c;
            c.addEventListener('release', function () { candado = null; });
        }).catch(function () { /* batería baja o no permitido */ });
    }
    function vibrar() { if (navigator.vibrate) try { navigator.vibrate(30); } catch (e) { /* nada */ } }
    function guardarArmazon() {
        if (navigator.serviceWorker && navigator.serviceWorker.controller) navigator.serviceWorker.controller.postMessage({ tipo: 'guardar-vocalia' });
    }

    var toastT = null;
    function aviso(texto, error) {
        var t = document.getElementById('vzToast');
        t.textContent = texto;
        t.classList.toggle('error', !!error);
        t.classList.add('ver');
        clearTimeout(toastT);
        toastT = setTimeout(function () { t.classList.remove('ver'); }, error ? 5200 : 2600);
    }

    /* ---------- Dibujo ---------- */
    function esc(s) { return String(s == null ? '' : s).replace(/[&<>"']/g, function (c) { return { '&': '&amp;', '<': '&lt;', '>': '&gt;', '"': '&quot;', "'": '&#39;' }[c]; }); }

    function estadoBarra() {
        var n = S.pendientes.length, clase = '', texto;
        if (!enLinea()) { clase = 'sinred'; texto = n ? 'Sin conexión, ' + n + (n === 1 ? ' cambio' : ' cambios') + ' por subir' : 'Sin conexión, todo guardado aquí'; }
        else if (n) { clase = 'pend'; texto = n + (n === 1 ? ' cambio' : ' cambios') + ' por subir'; }
        else if (S.modo === 'mirar') { texto = 'Solo mirando'; }
        else { texto = 'Todo guardado'; }
        $estado.className = 'vz-estado' + (clase ? ' ' + clase : '');
        $estado.innerHTML = '<span class="pt" aria-hidden="true"></span><span>' + esc(texto) + '</span>';
        $soltar.hidden = !(S.modo === 'mia' && enLinea() && !n);
    }

    function hace(iso) {
        if (!iso) return '';
        var s = Math.round((Date.now() - new Date(iso).getTime()) / 1000);
        if (s < 60) return 'hace ' + Math.max(s, 1) + ' s';
        if (s < 3600) return 'hace ' + Math.round(s / 60) + ' min';
        return 'hace ' + Math.round(s / 3600) + ' h';
    }

    function dibujar() {
        estadoBarra();
        raiz.classList.toggle('mirando', S.modo === 'mirar');
        if (S.modo === 'cargando') return;
        if (S.modo === 'error') {
            $app.innerHTML = '<div class="vz-aviso"><h2>No puedes abrir esta planilla</h2><p>Tu usuario no es vocal ni staff de esta cancha.</p></div>';
            return;
        }
        if (S.modo === 'sin_planilla') {
            $app.innerHTML = '<div class="vz-aviso"><h2>Necesitas internet para abrir esta planilla</h2>' +
                '<p>Sin señal solo se puede seguir con un partido que este teléfono ya había abierto. Conéctate y vuelve a entrar.</p>' +
                '<div class="vz-acciones"><a class="vz-secundario" style="display:inline-flex;align-items:center;padding:0 16px;text-decoration:none" href="/sin-internet/">Ver lo disponible sin señal</a></div></div>';
            return;
        }
        if (S.modo === 'cerrado') {
            var mk = S.servidor ? S.servidor.marcador : [0, 0];
            $app.innerHTML = '<div class="vz-aviso"><h2>Partido finalizado</h2><p>Quedó ' + mk[0] + '-' + mk[1] + '. El acta ya está en el sistema.</p>' +
                '<div class="vz-acciones"><a class="vz-primario" style="display:inline-flex;align-items:center;padding:0 20px;text-decoration:none" href="' + esc(raiz.dataset.volver) + '">Volver a los partidos</a>' +
                '<a class="vz-secundario" style="display:inline-flex;align-items:center;padding:0 16px;text-decoration:none" href="/vocalia/acta/' + partido + '/pdf/">Ver acta</a></div></div>';
            return;
        }
        var v = vista(), s = S.servidor, html = '';
        if (S.modo === 'mirar') html += bloqueMirar();
        html += marcador(v, s);
        html += faltas();
        html += '<div class="vz-tabs" role="tablist">' +
            '<button type="button" class="vz-tab" role="tab" data-lado="L" aria-selected="' + (S.lado === 'L') + '">' + esc(s.local.nombre) + '</button>' +
            '<button type="button" class="vz-tab" role="tab" data-lado="V" aria-selected="' + (S.lado === 'V') + '">' + esc(s.visita.nombre) + '</button></div>';
        html += '<div class="vz-lados" style="display:' + (window.innerWidth >= 768 ? 'grid' : 'block') + '">' + equipo(v, 'L', s.local.nombre) + equipo(v, 'V', s.visita.nombre) + '</div>';
        html += acta(v, s);
        var activo = document.activeElement && document.activeElement.id;
        var cursor = activo && document.activeElement.selectionStart;
        $app.innerHTML = html;
        if (activo && document.getElementById(activo)) {
            var el = document.getElementById(activo);
            el.focus();
            if (cursor != null && el.setSelectionRange) try { el.setSelectionRange(cursor, cursor); } catch (e) { /* nada */ }
        }
        var total = v.marcador[0] + v.marcador[1];
        if (ultimoGolTotal !== null && total > ultimoGolTotal) {
            var g = $app.querySelector('.vz-goles');
            if (g) g.classList.add('vz-gol-anim');
        }
        ultimoGolTotal = total;
    }

    function bloqueMirar() {
        var i = S.info || {};
        var quien = i.quien ? esc(i.quien) + ' desde ' : '';
        var html = '<div class="vz-mirar"><b>Esta planilla la lleva ' + quien + esc(i.etiqueta || 'otro dispositivo') + '</b>' +
            'Aquí solo puedes mirar; se actualiza sola. Ese dispositivo dio señal ' + hace(i.ultimo_latido) +
            (i.pendientes ? ', con ' + i.pendientes + ' cambios sin subir' : '') + '.';
        if (enLinea()) {
            html += '<div class="vz-acciones"><button type="button" class="vz-secundario" data-accion="traer" style="padding:0 14px">Traer la planilla aquí</button>';
            if (S.puedeForzar) html += '<button type="button" class="vz-secundario" data-accion="forzar" style="padding:0 14px;color:#991B1B">Forzar el cambio a este dispositivo</button>';
            html += '</div>';
        }
        return html + '</div>';
    }

    function marcador(v, s) {
        var fase = { PROG: 'Por empezar', VIVO: 'En juego', ACTA: 'En acta', JUG: 'Final por subir' }[v.estado] || '';
        return '<div class="vz-marcador">' +
            '<div class="vz-eq"><b>' + esc(s.local.nombre) + '</b><small>Local</small></div>' +
            '<div class="vz-centro"><div class="vz-goles"><span>' + v.marcador[0] + '</span><i>-</i><span>' + v.marcador[1] + '</span></div>' +
            '<span class="vz-fase">' + esc(fase) + (s.etapa ? ', ' + esc(s.etapa) : '') + '</span></div>' +
            '<div class="vz-eq"><b>' + esc(s.visita.nombre) + '</b><small>Visita</small></div></div>';
    }

    function faltas() {
        var f = (S.planilla && S.planilla.faltas) || [0, 0];
        function caja(i, nombre) {
            return '<div class="vz-falta' + (f[i] >= CASTIGO ? ' castigo' : '') + '">' +
                '<button type="button" class="vz-mini" data-falta="' + i + '" data-paso="-1" aria-label="Quitar falta de ' + esc(nombre) + '">−</button>' +
                '<span>Faltas<br>' + (f[i] >= CASTIGO ? 'castigo' : (i ? 'visita' : 'local')) + '</span><b>' + f[i] + '</b>' +
                '<button type="button" class="vz-mini" data-falta="' + i + '" data-paso="1" aria-label="Sumar falta a ' + esc(nombre) + '">+</button></div>';
        }
        return '<div class="vz-faltas">' + caja(0, S.servidor.local.nombre) + caja(1, S.servidor.visita.nombre) + '</div>';
    }

    function equipo(v, ld, nombre) {
        var js = S.servidor.jugadores.filter(function (j) { return j.lado === ld; });
        var cancha = js.filter(function (j) { return enCancha(v, j.id); }), banca = js.filter(function (j) { return !enCancha(v, j.id); });
        var html = '<section class="vz-equipo" data-equipo="' + ld + '"' + (S.lado !== ld && window.innerWidth < 768 ? ' hidden' : '') + '>' +
            '<h3>' + esc(nombre) + '<small>' + cancha.length + ' en cancha</small></h3>';
        if (!cancha.length) html += '<p class="vz-vacio">Toca un jugador de la banca para ingresarlo a la cancha.</p>';
        cancha.forEach(function (j) { html += filaJugador(v, j); });
        html += '<div class="vz-sub">Banca</div><ul class="vz-banca">';
        if (!banca.length) html += '<li class="vz-vacio">Todos están en cancha.</li>';
        banca.forEach(function (j) {
            if (j.habilitado) {
                html += '<li><button type="button" data-entra="' + j.id + '"><span class="vz-dorsal">' + esc(j.dorsal) + '</span><span class="vz-nom">' + esc(j.nombres) + '</span><span class="ent">Ingresar</span></button></li>';
            } else {
                html += '<li><button type="button" class="inh" disabled><span class="vz-dorsal">' + esc(j.dorsal) + '</span><span class="vz-nom">' + esc(j.nombres) + '</span><span class="ent">' + esc(j.motivo) + '</span></button></li>';
            }
        });
        return html + '</ul></section>';
    }

    function filaJugador(v, j) {
        var g = cuenta(v, j.id, 'GOL'), ta = cuenta(v, j.id, 'TA'), tr = cuenta(v, j.id, 'TR'), da = cuenta(v, j.id, 'DA'), st = cuenta(v, j.id, 'STAR');
        var html = '<div class="vz-jug"><div class="vz-jug-cab"><span class="vz-dorsal">' + esc(j.dorsal) + '</span><span class="vz-nom">' + esc(j.nombres) + '</span>' +
            '<button type="button" class="vz-sacar" data-sale="' + j.id + '">Sacar</button></div>';
        if (tr || da) {
            html += '<div class="vz-expulsado"><span><span class="vz-tarjeta r" aria-hidden="true"></span> ' + (tr ? 'Roja directa' : 'Roja por doble amarilla') + '</span>' +
                '<button type="button" data-quitar="' + (tr ? 'TR' : 'TA') + '" data-j="' + j.id + '">Deshacer</button></div>';
        } else {
            html += '<div class="vz-acc">' +
                '<div class="vz-btn vz-gol">' +
                '<button type="button" class="menos" data-quitar="GOL" data-j="' + j.id + '" aria-label="Quitar gol de ' + esc(j.nombres) + '"' + (g ? '' : ' disabled') + '>−</button>' +
                '<button type="button" class="mas" data-inc="GOL" data-j="' + j.id + '" aria-label="Gol de ' + esc(j.nombres) + '">Gol <b>' + g + '</b></button></div>' +
                '<button type="button" class="vz-btn" data-inc="TA" data-j="' + j.id + '" aria-label="Amarilla a ' + esc(j.nombres) + '"><span class="vz-tarjeta a" aria-hidden="true"></span>' +
                (ta ? '<span class="n">' + ta + '</span>' : '') + '</button>' +
                '<button type="button" class="vz-btn" data-inc="TR" data-j="' + j.id + '" aria-label="Roja directa a ' + esc(j.nombres) + '"><span class="vz-tarjeta r" aria-hidden="true"></span></button>' +
                '<button type="button" class="vz-btn vz-figura' + (st ? ' activa' : '') + '" data-figura="' + j.id + '" aria-pressed="' + (!!st) + '" aria-label="Figura del partido">' + (st ? '★' : '☆') + '</button>' +
                '</div>';
            if (ta) html += '<button type="button" class="vz-sacar" data-quitar="TA" data-j="' + j.id + '">Quitar amarilla</button>';
        }
        return html + '</div>';
    }

    function acta(v, s) {
        var b = (S.planilla && S.planilla.borrador) || {};
        var inf = b.informe_vocal != null ? b.informe_vocal : s.informe_vocal;
        var arb = b.informe_arbitro != null ? b.informe_arbitro : s.informe_arbitro;
        var fl = b.firma_local, fv = b.firma_visita;
        var tieneL = !!fl || s.firmas[0], tieneV = !!fv || s.firmas[1];
        var html = '<section class="vz-acta"><h3>Acta del partido</h3>';
        if (s.eliminatoria) {
            var pen = b.penales || s.penales;
            html += '<label>Penales, si hubo empate</label><div class="vz-penales">' +
                '<input id="vzPenL" type="number" inputmode="numeric" min="0" max="99" value="' + (pen[0] || 0) + '" aria-label="Penales local">' +
                '<b>vs</b><input id="vzPenV" type="number" inputmode="numeric" min="0" max="99" value="' + (pen[1] || 0) + '" aria-label="Penales visita"></div>';
        }
        html += '<label for="vzInfV">Informe del vocal</label><textarea id="vzInfV" maxlength="4000" placeholder="Novedades de la mesa, balones, comportamiento…">' + esc(inf) + '</textarea>' +
            '<label for="vzInfA">Informe del árbitro</label><textarea id="vzInfA" maxlength="4000" placeholder="Motivos de expulsiones, reclamos…">' + esc(arb) + '</textarea>' +
            '<div class="vz-firmas">' + cajaFirma('local', s.local.nombre, fl, tieneL) + cajaFirma('visita', s.visita.nombre, fv, tieneV) + '</div>' +
            '<div class="vz-botones"><button type="button" class="vz-primario" data-acta="finalizar">Finalizar partido</button>' +
            '<button type="button" class="vz-secundario" data-acta="borrador">Guardar acta sin cerrar</button></div>' +
            '<p class="vz-nota">Para finalizar se necesitan las firmas de ambos capitanes.' + (enLinea() ? '' : ' Sin señal el acta queda cerrada en este teléfono y se sube sola.') + '</p></section>';
        return html;
    }
    function cajaFirma(lado, nombre, data, tiene) {
        return '<div class="vz-firma' + (tiene ? ' ok' : '') + '"><small>Capitán ' + esc(nombre) + '</small>' +
            (data ? '<img src="' + esc(data) + '" alt="Firma">' : '<span class="sin">' + (tiene ? 'Firmó' : 'Sin firma') + '</span>') +
            '<button type="button" data-firmar="' + lado + '">' + (tiene ? 'Volver a firmar' : 'Firmar') + '</button></div>';
    }

    /* ---------- Toques ---------- */
    $app.addEventListener('click', function (e) {
        var b = e.target.closest('button');
        if (!b || b.disabled) return;
        var d = b.dataset, jid = d.j ? Number(d.j) : null;
        if (d.lado) { S.lado = d.lado; dibujar(); return; }
        if (d.accion === 'traer') { tomar('traer'); return; }
        if (d.accion === 'forzar') {
            if (confirm('¿Pasar la planilla a este dispositivo? Si el otro tenía cambios sin subir, quedarán para revisar.')) tomar('forzar');
            return;
        }
        if (S.modo !== 'mia') return;
        if (d.falta) { cambiarFalta(Number(d.falta), Number(d.paso)); return; }
        if (d.entra) { registrar('ASIS_ENTRA', Number(d.entra)); return; }
        if (d.sale) {
            var j = jugador(Number(d.sale));
            if (confirm('¿Sacar a ' + j.nombres + ' de la planilla? Se borran sus goles y tarjetas de este partido.')) registrar('ASIS_SALE', j.id);
            return;
        }
        if (d.inc) {
            if (d.inc === 'TR' && !confirm('¿Roja directa a ' + jugador(jid).nombres + '?')) return;
            registrar(d.inc, jid);
            return;
        }
        if (d.quitar) { registrar('QUITAR', jid, { tipo: d.quitar }); return; }
        if (d.figura) {
            var v = vista(), fid = Number(d.figura);
            registrar(cuenta(v, fid, 'STAR') ? 'QUITAR' : 'STAR', fid, cuenta(v, fid, 'STAR') ? { tipo: 'STAR' } : null);
            return;
        }
        if (d.firmar) { abrirFirma(d.firmar); return; }
        if (d.acta) { enviarActa(d.acta === 'finalizar'); }
    });

    function cambiarFalta(i, paso) {
        var f = ((S.planilla && S.planilla.faltas) || [0, 0]).slice();
        f[i] = Math.max(0, f[i] + paso);
        guardarPlanilla({ faltas: f }).then(dibujar);
    }

    var tBorrador = null;
    $app.addEventListener('input', function (e) {
        if (!/^vz(InfV|InfA|PenL|PenV)$/.test(e.target.id)) return;
        clearTimeout(tBorrador);
        tBorrador = setTimeout(function () {
            var b = Object.assign({}, (S.planilla && S.planilla.borrador) || {});
            var el = function (id) { return document.getElementById(id); };
            if (!el('vzInfV')) return;
            b.informe_vocal = el('vzInfV').value;
            b.informe_arbitro = el('vzInfA').value;
            if (el('vzPenL')) b.penales = [Number(el('vzPenL').value) || 0, Number(el('vzPenV').value) || 0];
            guardarPlanilla({ borrador: b });
        }, 400);
    });

    function enviarActa(finalizar) {
        if (S.modo !== 'mia') return;
        var b = Object.assign({}, (S.planilla && S.planilla.borrador) || {});
        b.informe_vocal = document.getElementById('vzInfV').value;
        b.informe_arbitro = document.getElementById('vzInfA').value;
        var pl = document.getElementById('vzPenL');
        if (pl) b.penales = [Number(pl.value) || 0, Number(document.getElementById('vzPenV').value) || 0];
        var firmaL = !!b.firma_local || S.servidor.firmas[0], firmaV = !!b.firma_visita || S.servidor.firmas[1];
        if (finalizar && !(firmaL && firmaV)) { aviso('Faltan las firmas de ambos capitanes para finalizar.', true); return; }
        if (finalizar && !confirm('¿Finalizar el partido ' + vista().marcador.join('-') + '? Se aplicarán las sanciones.')) return;
        var datos = {
            informe_vocal: b.informe_vocal, informe_arbitro: b.informe_arbitro,
            firma_local: b.firma_local || null, firma_visita: b.firma_visita || null,
            validado_local: firmaL, validado_visita: firmaV, finalizar: finalizar,
        };
        if (b.penales) { datos.penales_local = b.penales[0]; datos.penales_visita = b.penales[1]; }
        registrar('ACTA', null, datos).then(function () {
            aviso(finalizar ? (enLinea() ? 'Cerrando el acta…' : 'Acta cerrada en este teléfono. Se subirá al volver la señal.') : 'Acta guardada.');
        });
    }

    /* ---------- Firma ---------- */
    var pad = document.getElementById('vzPad'), lienzo = document.getElementById('vzLienzo'), ctx = lienzo.getContext('2d');
    var firmando = null, trazando = false, hayTrazo = false;
    function abrirFirma(lado) {
        if (S.modo !== 'mia') return;
        firmando = lado;
        document.getElementById('vzPadTitulo').textContent = 'Firma de ' + (lado === 'local' ? S.servidor.local.nombre : S.servidor.visita.nombre);
        pad.classList.add('abierto');
        var r = lienzo.getBoundingClientRect(), k = window.devicePixelRatio || 1;
        lienzo.width = r.width * k; lienzo.height = r.height * k;
        ctx.setTransform(k, 0, 0, k, 0, 0);
        ctx.lineWidth = 2.6; ctx.lineCap = 'round'; ctx.lineJoin = 'round'; ctx.strokeStyle = '#12261B';
        ctx.clearRect(0, 0, r.width, r.height);
        hayTrazo = false;
    }
    function punto(e) { var r = lienzo.getBoundingClientRect(); return [e.clientX - r.left, e.clientY - r.top]; }
    lienzo.addEventListener('pointerdown', function (e) { trazando = true; hayTrazo = true; var p = punto(e); ctx.beginPath(); ctx.moveTo(p[0], p[1]); lienzo.setPointerCapture(e.pointerId); });
    lienzo.addEventListener('pointermove', function (e) { if (!trazando) return; var p = punto(e); ctx.lineTo(p[0], p[1]); ctx.stroke(); });
    ['pointerup', 'pointercancel'].forEach(function (t) { lienzo.addEventListener(t, function () { trazando = false; }); });
    pad.addEventListener('click', function (e) {
        var a = e.target.closest('[data-pad]');
        if (!a) return;
        if (a.dataset.pad === 'limpiar') { ctx.clearRect(0, 0, lienzo.width, lienzo.height); hayTrazo = false; return; }
        if (a.dataset.pad === 'guardar') {
            if (!hayTrazo) { aviso('Firma en el recuadro antes de guardar.', true); return; }
            var b = Object.assign({}, (S.planilla && S.planilla.borrador) || {});
            b['firma_' + firmando] = recortarFirma();
            guardarPlanilla({ borrador: b }).then(dibujar);
        }
        pad.classList.remove('abierto');
    });
    /* La firma se guarda en blanco y negro y reducida: pesa poco para subir con mala señal. */
    function recortarFirma() {
        var c = document.createElement('canvas'), ancho = 480, alto = Math.round(ancho * lienzo.height / lienzo.width);
        c.width = ancho; c.height = alto;
        var x = c.getContext('2d');
        x.fillStyle = '#fff'; x.fillRect(0, 0, ancho, alto);
        x.drawImage(lienzo, 0, 0, ancho, alto);
        return c.toDataURL('image/png');
    }

    window.addEventListener('resize', function () { if (S.servidor && S.modo !== 'cargando') dibujar(); });
    iniciar();
})();
