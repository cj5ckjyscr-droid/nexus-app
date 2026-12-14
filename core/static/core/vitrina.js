/* Vitrina NEXUS: pestañas con avance automático, avisos en vivo, inclinación
   de los dispositivos, aparición al hacer scroll y buscador de canchas. */
(function () {
    var reducir = window.matchMedia && window.matchMedia('(prefers-reduced-motion: reduce)').matches;
    document.documentElement.classList.add('vt-anima');

    // ---------- Pestañas (teclado accesible + avance automático) ----------
    var tabs = Array.prototype.slice.call(document.querySelectorAll('.vt-tab'));
    var DURACION = 6500, temporizador = null, automatico = !reducir, visible = false, actual = 0;

    function activar(i, opciones) {
        opciones = opciones || {};
        actual = (i + tabs.length) % tabs.length;
        tabs.forEach(function (t, k) {
            var sel = k === actual, panel = document.getElementById(t.getAttribute('aria-controls'));
            t.setAttribute('aria-selected', sel);
            t.tabIndex = sel ? 0 : -1;
            panel.hidden = !sel;
            var barra = t.querySelector('.progreso');
            if (barra) { barra.classList.remove('corre'); }
            if (sel) {
                panel.classList.remove('entra'); void panel.offsetWidth; panel.classList.add('entra');
                if (barra && automatico && visible) { void barra.offsetWidth; barra.classList.add('corre'); }
            }
        });
        if (opciones.enfocar) tabs[actual].focus();
        programar();
    }
    function programar() {
        clearTimeout(temporizador);
        if (automatico && visible) temporizador = setTimeout(function () { activar(actual + 1); }, DURACION);
    }
    function detenerAutomatico() {
        automatico = false; clearTimeout(temporizador);
        tabs.forEach(function (t) { var b = t.querySelector('.progreso'); if (b) b.classList.remove('corre'); });
    }
    tabs.forEach(function (t, i) {
        var b = t.querySelector('.progreso'); if (b) b.style.setProperty('--dur', DURACION + 'ms');
        t.addEventListener('click', function () { detenerAutomatico(); activar(i); });
        t.addEventListener('keydown', function (e) {
            var n = { ArrowRight: i + 1, ArrowLeft: i - 1, Home: 0, End: tabs.length - 1 }[e.key];
            if (n === undefined) return;
            e.preventDefault(); detenerAutomatico(); activar(n, { enfocar: true });
        });
    });
    var recorrido = document.getElementById('recorrido');
    if (recorrido && tabs.length && 'IntersectionObserver' in window) {
        new IntersectionObserver(function (en) {
            visible = en[0].isIntersecting;
            if (visible) activar(actual); else { clearTimeout(temporizador); }
        }, { threshold: .35 }).observe(recorrido);
        // Si la persona pasa el mouse por el contenido, se espera a que termine de mirar
        recorrido.addEventListener('pointerenter', function (e) { if (e.pointerType === 'mouse') clearTimeout(temporizador); });
        recorrido.addEventListener('pointerleave', function (e) { if (e.pointerType === 'mouse') programar(); });
    }

    // ---------- Avisos "en vivo" sobre los dispositivos ----------
    var avisos = Array.prototype.slice.call(document.querySelectorAll('.vt-aviso'));
    if (avisos.length) {
        if (reducir) { avisos[0].classList.add('ver'); }
        else {
            var paso = 0;
            var mostrar = function () {
                avisos.forEach(function (a, k) { a.classList.toggle('ver', k === paso % avisos.length || k === (paso + 1) % avisos.length); });
                paso++;
            };
            setTimeout(function () { mostrar(); setInterval(mostrar, 3200); }, 1300);
        }
    }

    // ---------- Inclinación suave de la escena con el mouse ----------
    var escena = document.querySelector('.vt-escena');
    if (escena && !reducir && window.matchMedia('(hover: hover) and (pointer: fine)').matches) {
        var combo = escena.querySelector('.combo'), marco = null;
        escena.addEventListener('pointermove', function (e) {
            var r = escena.getBoundingClientRect();
            var x = (e.clientX - r.left) / r.width - .5, y = (e.clientY - r.top) / r.height - .5;
            cancelAnimationFrame(marco);
            marco = requestAnimationFrame(function () { combo.style.transform = 'rotateY(' + (x * 7) + 'deg) rotateX(' + (-y * 5) + 'deg)'; });
        });
        escena.addEventListener('pointerleave', function () { cancelAnimationFrame(marco); combo.style.transform = ''; });
    }

    // ---------- Aparición al hacer scroll (con cascada) ----------
    var els = document.querySelectorAll('.revela');
    if (!('IntersectionObserver' in window)) { els.forEach(function (el) { el.classList.add('visto'); }); }
    else {
        var io = new IntersectionObserver(function (entradas) {
            entradas.forEach(function (en) { if (en.isIntersecting) { en.target.classList.add('visto'); io.unobserve(en.target); } });
        }, { rootMargin: '0px 0px -8% 0px' });
        els.forEach(function (el) { io.observe(el); });
    }

    // ---------- Planilla de canchas ----------
    var lista = document.getElementById('listaCanchas');
    if (lista) {
        var filas = Array.prototype.slice.call(lista.querySelectorAll('.vc-fila'));
        var buscador = document.getElementById('buscadorCanchas');
        var cuenta = document.getElementById('cuentaCanchas');
        var vacio = document.getElementById('sinResultados');
        var botonMas = document.getElementById('verTodasCanchas');
        var limite = parseInt(lista.getAttribute('data-mostrar'), 10) || filas.length;
        var total = filas.length;

        // Entrada única al aparecer: las canchas llegan una tras otra
        if (!('IntersectionObserver' in window) || reducir) lista.classList.add('visto');
        else {
            var obs = new IntersectionObserver(function (en) {
                if (en[0].isIntersecting) { lista.classList.add('visto'); obs.disconnect(); }
            }, { threshold: .15 });
            obs.observe(lista);
        }

        // Las que pasan del límite esperan a «Ver las N canchas»
        filas.forEach(function (f, k) {
            if (k >= limite) f.classList.add('extra');
            var b = f.querySelector('.vc-nombre');
            b.setAttribute('data-texto', b.textContent);
            f.querySelector('.vc-enlace').addEventListener('focus', function () {
                if (f.classList.contains('extra') && !lista.classList.contains('todas')) expandir(true);
            });
        });
        function expandir(si) {
            lista.classList.toggle('todas', si);
            if (botonMas) {
                botonMas.setAttribute('aria-expanded', si);
                botonMas.firstChild.nodeValue = si ? 'Ver menos canchas' : 'Ver las ' + total + ' canchas';
            }
        }
        if (botonMas) botonMas.addEventListener('click', function () { expandir(!lista.classList.contains('todas')); });

        function sinTildes(t) { return t.normalize('NFD').replace(/[\u0300-\u036f]/g, '').toLowerCase(); }
        function escapar(t) { return t.replace(/[&<>"]/g, function (c) { return { '&': '&amp;', '<': '&lt;', '>': '&gt;', '"': '&quot;' }[c]; }); }
        function resaltar(b, q) {
            var texto = b.getAttribute('data-texto');
            var pos = q ? sinTildes(texto).indexOf(q) : -1;
            b.innerHTML = pos < 0 ? escapar(texto)
                : escapar(texto.slice(0, pos)) + '<mark>' + escapar(texto.slice(pos, pos + q.length)) + '</mark>' + escapar(texto.slice(pos + q.length));
        }
        function contar(n, q) {
            if (!q) return total + (total === 1 ? ' cancha' : ' canchas') + ' en NEXUS';
            return n === 0 ? 'Ninguna coincide' : n + ' de ' + total + (total === 1 ? ' cancha' : ' canchas');
        }

        if (buscador) buscador.addEventListener('input', function () {
            var q = sinTildes(buscador.value.trim()), n = 0;
            filas.forEach(function (f) {
                var ok = !q || sinTildes(f.querySelector('.vc-nombre').getAttribute('data-texto')).indexOf(q) !== -1;
                f.classList.toggle('fuera', !ok);
                f.classList.toggle('buscando', !!q);
                f.querySelector('.vc-enlace').tabIndex = ok ? 0 : -1;
                resaltar(f.querySelector('.vc-nombre'), ok ? q : '');
                if (ok) n++;
            });
            cuenta.textContent = contar(n, q);
            if (botonMas) botonMas.hidden = !!q;
            vacio.hidden = n > 0;
            lista.classList.toggle('vacia', n === 0);
            if (n === 0) vacio.textContent = 'Ninguna cancha se llama «' + buscador.value.trim() + '». Revisa cómo se escribe o pregúntale el nombre al organizador.';
        });
    }
})();
