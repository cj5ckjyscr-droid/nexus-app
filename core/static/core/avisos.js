/* NEXUS · avisos flotantes
   Un solo sistema para todas las pantallas: los mensajes del servidor
   (guardado, error, etc.) y los que muestra cada página desde JavaScript.
   - Duran según lo largo del texto (los errores un poco más), nunca más de 9 s.
   - Se pausan con el mouse encima, al tocarlos o si la pestaña no está visible.
   - Se cierran con la X, deslizándolos hacia un lado o con Esc.
   - Como mucho 3 a la vez; un mismo aviso repetido no se apila.

   Uso: NexusAvisos.mostrar('Partido guardado', { tipo: 'exito' })
        tipos: exito | error | aviso | info   (opcional: titulo, duracion en ms) */
(function () {
    'use strict';
    var MAX_VISIBLES = 3;
    var ICONOS = { exito: 'bi-check-lg', error: 'bi-x-lg', aviso: 'bi-exclamation-lg', info: 'bi-info-lg' };
    var TIPOS_DJANGO = { success: 'exito', error: 'error', warning: 'aviso', info: 'info', debug: 'info' };
    var reducido = window.matchMedia && matchMedia('(prefers-reduced-motion: reduce)').matches;
    var caja = null;

    function contenedor() {
        if (caja && document.body.contains(caja)) return caja;
        caja = document.getElementById('nxAvisos');
        if (!caja) {
            caja = document.createElement('div');
            caja.id = 'nxAvisos';
            caja.className = 'nx-avisos';
            document.body.appendChild(caja);
        }
        caja.setAttribute('aria-live', 'polite');
        return caja;
    }

    // Los mensajes traen su emoji al inicio (✅ ⛔ ⚠️): el ícono ya lo dice.
    var EMOJI_INICIAL = null;
    try { EMOJI_INICIAL = new RegExp('^(?:[\\p{Extended_Pictographic}\\u{FE0F}\\u{200D}\\u{20E3}]|\\s)+', 'u'); } catch (e) { /* navegador viejo */ }
    function limpiarTexto(t) {
        t = String(t == null ? '' : t).trim();
        return EMOJI_INICIAL ? t.replace(EMOJI_INICIAL, '') : t;
    }

    function duracionPara(texto, tipo) {
        var largo = texto.replace(/<[^>]*>/g, '').length;
        var ms = 2400 + largo * 45;
        if (tipo === 'error' || tipo === 'aviso') return Math.min(Math.max(ms + 1500, 5000), 9000);
        return Math.min(Math.max(ms, 3000), 6500);
    }

    function esc(s) {
        return String(s).replace(/[&<>"']/g, function (c) { return { '&': '&amp;', '<': '&lt;', '>': '&gt;', '"': '&quot;', "'": '&#39;' }[c]; });
    }

    function armar(el, tipo, titulo, html) {
        el.className = 'nx-noti nx-noti-' + tipo;
        el.setAttribute('role', tipo === 'error' ? 'alert' : 'status');
        el.innerHTML =
            '<span class="nx-noti-ico" aria-hidden="true"><i class="bi ' + ICONOS[tipo] + '"></i></span>' +
            '<div class="nx-noti-txt">' + (titulo ? '<b>' + esc(titulo) + '</b>' : '') + '<span>' + html + '</span></div>' +
            '<button type="button" class="nx-noti-x" aria-label="Cerrar aviso"><i class="bi bi-x"></i></button>' +
            '<span class="nx-noti-barra" aria-hidden="true"></span>';
    }

    function activar(el, duracion) {
        var restante = duracion, inicio = 0, reloj = null, cerrado = false;
        var barra = el.querySelector('.nx-noti-barra');
        el.style.setProperty('--nx-dur', duracion + 'ms');

        function cerrar() {
            if (cerrado) return;
            cerrado = true;
            clearTimeout(reloj);
            el.classList.add('saliendo');
            setTimeout(function () { el.remove(); }, reducido ? 0 : 260);
        }
        function correr() {
            if (cerrado || reloj) return;
            inicio = Date.now();
            el.classList.remove('pausa');
            reloj = setTimeout(cerrar, restante);
        }
        function pausar() {
            if (!reloj) return;
            clearTimeout(reloj); reloj = null;
            restante = Math.max(800, restante - (Date.now() - inicio));
            el.classList.add('pausa');
        }
        function reiniciar() {
            clearTimeout(reloj); reloj = null; restante = duracion;
            if (barra) { barra.style.animation = 'none'; void barra.offsetWidth; barra.style.animation = ''; }
            correr();
        }

        el.querySelector('.nx-noti-x').addEventListener('click', cerrar);
        el.addEventListener('mouseenter', pausar);
        el.addEventListener('mouseleave', correr);
        el.addEventListener('focusin', pausar);
        el.addEventListener('focusout', correr);

        // Deslizar hacia un lado para descartarlo (celular)
        var x0 = null, dx = 0;
        el.addEventListener('pointerdown', function (e) {
            if (e.target.closest('a, button')) return;
            x0 = e.clientX; dx = 0; pausar();
            try { el.setPointerCapture(e.pointerId); } catch (err) { /* nada */ }
        });
        el.addEventListener('pointermove', function (e) {
            if (x0 === null) return;
            dx = e.clientX - x0;
            if (Math.abs(dx) > 6) { el.style.transform = 'translateX(' + dx + 'px)'; el.style.opacity = String(Math.max(0, 1 - Math.abs(dx) / 220)); }
        });
        function soltar() {
            if (x0 === null) return;
            x0 = null;
            if (Math.abs(dx) > 70) { cerrar(); return; }
            el.style.transform = ''; el.style.opacity = '';
            correr();
        }
        el.addEventListener('pointerup', soltar);
        el.addEventListener('pointercancel', soltar);

        el._nx = { cerrar: cerrar, pausar: pausar, correr: correr, reiniciar: reiniciar };
        if (document.hidden) el.classList.add('pausa'); else correr();
    }

    function recortar() {
        var vivos = contenedor().querySelectorAll('.nx-noti:not(.saliendo)');
        for (var i = 0; i < vivos.length - MAX_VISIBLES; i++) vivos[i]._nx && vivos[i]._nx.cerrar();
    }

    function mostrar(texto, opciones) {
        opciones = opciones || {};
        var tipo = ICONOS[opciones.tipo] ? opciones.tipo : 'info';
        var limpio = limpiarTexto(texto);
        if (!limpio) return null;
        var html = opciones.html ? limpio : esc(limpio);
        var c = contenedor();

        // El mismo aviso ya está en pantalla: se renueva en vez de repetirse.
        var iguales = c.querySelectorAll('.nx-noti:not(.saliendo)');
        for (var i = 0; i < iguales.length; i++) {
            if (iguales[i].dataset.clave === tipo + '|' + limpio && iguales[i]._nx) {
                iguales[i]._nx.reiniciar();
                iguales[i].classList.remove('latido'); void iguales[i].offsetWidth; iguales[i].classList.add('latido');
                return iguales[i];
            }
        }

        var el = document.createElement('div');
        armar(el, tipo, opciones.titulo, html);
        el.dataset.clave = tipo + '|' + limpio;
        c.appendChild(el);
        activar(el, opciones.duracion || duracionPara(limpio, tipo));
        recortar();
        return el;
    }

    // Mensajes que mandó el servidor (vienen escritos en la página)
    function tomarMensajesDelServidor() {
        var c = contenedor();
        c.querySelectorAll('.nx-noti[data-nivel]').forEach(function (el) {
            var tipo = TIPOS_DJANGO[el.dataset.nivel] || 'info';
            var cuerpo = el.querySelector('.nx-noti-txt span');
            var html = limpiarTexto(cuerpo ? cuerpo.innerHTML : el.textContent);
            el.removeAttribute('data-nivel');
            if (!html) { el.remove(); return; }
            armar(el, tipo, '', html);
            el.dataset.clave = tipo + '|' + html;
            activar(el, duracionPara(html, tipo));
        });
        recortar();
    }

    document.addEventListener('visibilitychange', function () {
        contenedor().querySelectorAll('.nx-noti').forEach(function (el) {
            if (!el._nx) return;
            if (document.hidden) el._nx.pausar(); else el._nx.correr();
        });
    });
    document.addEventListener('keydown', function (e) {
        if (e.key !== 'Escape') return;
        var vivos = contenedor().querySelectorAll('.nx-noti:not(.saliendo)');
        if (vivos.length && vivos[vivos.length - 1]._nx) vivos[vivos.length - 1]._nx.cerrar();
    });

    window.NexusAvisos = {
        mostrar: mostrar,
        exito: function (t, o) { return mostrar(t, Object.assign({}, o, { tipo: 'exito' })); },
        error: function (t, o) { return mostrar(t, Object.assign({}, o, { tipo: 'error' })); },
        aviso: function (t, o) { return mostrar(t, Object.assign({}, o, { tipo: 'aviso' })); },
        info: function (t, o) { return mostrar(t, Object.assign({}, o, { tipo: 'info' })); },
        cerrarTodos: function () { contenedor().querySelectorAll('.nx-noti').forEach(function (el) { el._nx ? el._nx.cerrar() : el.remove(); }); },
    };

    if (document.readyState === 'loading') document.addEventListener('DOMContentLoaded', tomarMensajesDelServidor);
    else tomarMensajesDelServidor();
})();
