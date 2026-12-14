/* Vitrina NEXUS: buscador de canchas, el marcador en vivo que reordena la
   tabla y el formulario que arma el mensaje de WhatsApp. Sin este script la
   página se lee completa: la tabla queda como está y el formulario abre
   WhatsApp con un saludo general. */
(function () {
    // ---------- Marcador en vivo y tabla ----------
    var marcador = document.getElementById('marcador');
    var tabla = document.getElementById('tablaVivo');
    if (marcador && tabla) {
        var cuerpo = tabla.tBodies[0];
        var filas = Array.prototype.slice.call(cuerpo.rows);
        var base = filas.map(function (f) {
            return { fila: f, e: f.dataset.e, pj: +f.dataset.pj, gf: +f.dataset.gf, gc: +f.dataset.gc, pts: +f.dataset.pts };
        });
        var equipos = ['Juventud Amaguaña', 'Deportivo Chillos'];
        var corto = { 'Juventud Amaguaña': 'Amaguaña', 'Deportivo Chillos': 'Chillos' };
        var goles = [0, 0];
        var salidas = marcador.querySelectorAll('.mc-goles');
        var cajas = marcador.querySelectorAll('.mc-equipo');
        var estado = document.getElementById('mcEstado');
        var ordenInicial = ordenar(calcular()).map(function (t) { return t.e; });

        function calcular() {
            return base.map(function (b) {
                var t = { fila: b.fila, e: b.e, pj: b.pj, gf: b.gf, gc: b.gc, pts: b.pts };
                var i = equipos.indexOf(b.e);
                if (i !== -1) {
                    var a = goles[i], c = goles[1 - i];
                    t.pj += 1; t.gf += a; t.gc += c;
                    t.pts += a > c ? 3 : a === c ? 1 : 0;
                }
                return t;
            });
        }
        function ordenar(lista) {
            return lista.slice().sort(function (x, y) {
                return (y.pts - x.pts) || ((y.gf - y.gc) - (x.gf - x.gc)) || (y.gf - x.gf) || x.e.localeCompare(y.e);
            });
        }
        function dg(n) { return n > 0 ? '+' + n : n < 0 ? '−' + Math.abs(n) : '0'; }
        function lugar(n) { return n + '.º'; }

        function pintar(quien) {
            var antes = {};
            filas.forEach(function (f) { antes[f.dataset.e] = f.getBoundingClientRect().top; });
            var nueva = ordenar(calcular());
            nueva.forEach(function (t, k) {
                var c = t.fila.cells;
                c[0].textContent = k + 1; c[2].textContent = t.pj; c[3].textContent = dg(t.gf - t.gc); c[4].textContent = t.pts;
                var ini = ordenInicial.indexOf(t.e);
                t.fila.classList.toggle('subio', k < ini);
                t.fila.classList.toggle('bajo', k > ini);
                cuerpo.appendChild(t.fila);
            });
            // Cada fila se desliza de donde estaba a su nuevo lugar
            if (!window.matchMedia('(prefers-reduced-motion: reduce)').matches) {
                filas.forEach(function (f) {
                    var d = antes[f.dataset.e] - f.getBoundingClientRect().top;
                    if (!d) return;
                    f.style.transition = 'none'; f.style.transform = 'translateY(' + d + 'px)';
                    requestAnimationFrame(function () { requestAnimationFrame(function () {
                        f.style.transition = 'transform .55s cubic-bezier(.2,.8,.2,1)'; f.style.transform = '';
                    }); });
                });
            }
            salidas[0].textContent = goles[0]; salidas[1].textContent = goles[1];
            var a = goles[0], b = goles[1];
            if (!a && !b) { estado.textContent = 'Va 0 a 0. Si termina así, los dos suman un punto.'; return; }
            var marca = 'Va ' + a + ' a ' + b + '. ';
            var e = quien === undefined ? (a >= b ? 0 : 1) : quien;
            var nombre = equipos[e], ini = ordenInicial.indexOf(nombre) + 1;
            var fin = nueva.map(function (t) { return t.e; }).indexOf(nombre) + 1;
            var mov = fin < ini ? 'sube del ' + lugar(ini) + ' al ' + lugar(fin) + ' lugar'
                    : fin > ini ? 'baja del ' + lugar(ini) + ' al ' + lugar(fin) + ' lugar'
                    : 'se queda en el ' + lugar(fin) + ' lugar';
            estado.textContent = marca + 'Si termina así, ' + corto[nombre] + ' ' + mov + '.';
        }

        marcador.querySelectorAll('.mc-gol').forEach(function (b) {
            b.addEventListener('click', function () {
                var i = +b.dataset.gol;
                if (goles[i] >= 9) return;
                goles[i] += 1;
                cajas[i].classList.remove('marco'); void cajas[i].offsetWidth; cajas[i].classList.add('marco');
                pintar(i);
            });
        });
        document.getElementById('mcCero').addEventListener('click', function () { goles = [0, 0]; pintar(); });
    }

    // ---------- Pedir la cancha por WhatsApp ----------
    var pedir = document.getElementById('pedirCancha');
    if (pedir) {
        var texto = document.getElementById('pcTexto');
        var nombre = document.getElementById('pcNombre');
        function armar() {
            var n = nombre.value.trim() || 'mi campeonato';
            var modo = pedir.querySelector('input[name="pcModo"]:checked').value;
            texto.value = 'Hola, quiero NEXUS SPORTOPS para el campeonato «' + n + '», con inscripción cobrada ' + modo + '.';
        }
        pedir.addEventListener('input', armar);
        pedir.addEventListener('change', armar);
        pedir.addEventListener('submit', armar);
        armar();
    }

    // ---------- La temporada: una función a la vez ----------
    var temporada = document.querySelector('.vt-temporada');
    if (temporada) {
        var paneles = Array.prototype.slice.call(temporada.querySelectorAll('.tp-panel'));
        var opciones = Array.prototype.slice.call(temporada.querySelectorAll('.tp-op'));
        var nombres = {};
        opciones.forEach(function (o) { nombres[o.dataset.pantalla] = o.querySelector('b').textContent; });
        temporada.classList.add('tp-js');

        paneles.forEach(function (p, i) {
            var pasos = p.querySelector('.tp-pasos');
            pasos.hidden = false;
            var ant = pasos.querySelector('[data-nombre-anterior]');
            var sig = pasos.querySelector('[data-nombre-siguiente]');
            if (ant) ant.textContent = nombres[paneles[i - 1].dataset.pantalla];
            if (sig) sig.textContent = nombres[paneles[i + 1].dataset.pantalla];
        });

        function mostrar(i, animar) {
            paneles.forEach(function (p, j) { p.classList.toggle('activo', j === i); p.classList.remove('entra'); });
            var clave = paneles[i].dataset.pantalla;
            opciones.forEach(function (o) {
                var si = o.dataset.pantalla === clave;
                o.setAttribute('aria-pressed', si ? 'true' : 'false');
                if (si && animar) {
                    var menu = o.closest('.tp-menu');
                    if (menu.scrollWidth > menu.clientWidth) {
                        var grupo = o.closest('.tp-momento');
                        var cabe = o.offsetLeft + o.offsetWidth - grupo.offsetLeft < menu.clientWidth - 32;
                        menu.scrollTo({ left: (cabe ? grupo.offsetLeft : o.offsetLeft) - menu.offsetLeft - 16, behavior: 'smooth' });
                    }
                }
            });
            if (animar) { void paneles[i].offsetWidth; paneles[i].classList.add('entra'); }
        }
        var primero = Math.max(0, paneles.findIndex(function (p) { return p.dataset.pantalla === 'vocalia'; }));
        mostrar(primero, false);

        opciones.forEach(function (o) {
            o.addEventListener('click', function () {
                mostrar(paneles.findIndex(function (p) { return p.dataset.pantalla === o.dataset.pantalla; }), true);
            });
        });
        temporada.addEventListener('click', function (e) {
            var paso = e.target.closest('.tp-paso');
            if (!paso) return;
            var actual = paneles.findIndex(function (p) { return p.classList.contains('activo'); });
            mostrar(actual + (+paso.dataset.ir), true);
            var arriba = temporada.querySelector('.tp-paneles').getBoundingClientRect().top;
            if (arriba < 0) temporada.querySelector('.tp-menu').scrollIntoView({ block: 'start', behavior: 'smooth' });
        });
    }

    // ---------- Buscador de canchas ----------
    var lista = document.getElementById('listaCanchas');
    if (!lista) return;
    var filasC = Array.prototype.slice.call(lista.querySelectorAll('.vc-fila'));
    var buscador = document.getElementById('buscadorCanchas');
    var cuenta = document.getElementById('cuentaCanchas');
    var vacio = document.getElementById('sinResultados');
    var botonMas = document.getElementById('verTodasCanchas');
    var limite = parseInt(lista.getAttribute('data-mostrar'), 10) || filasC.length;
    var total = filasC.length;

    filasC.forEach(function (f, k) {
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

    function sinTildes(t) { return t.normalize('NFD').replace(/[̀-ͯ]/g, '').toLowerCase(); }
    function escapar(t) { return t.replace(/[&<>"]/g, function (c) { return { '&': '&amp;', '<': '&lt;', '>': '&gt;', '"': '&quot;' }[c]; }); }
    function resaltar(b, q) {
        var t = b.getAttribute('data-texto');
        var pos = q ? sinTildes(t).indexOf(q) : -1;
        b.innerHTML = pos < 0 ? escapar(t)
            : escapar(t.slice(0, pos)) + '<mark>' + escapar(t.slice(pos, pos + q.length)) + '</mark>' + escapar(t.slice(pos + q.length));
    }
    function contar(n, q) {
        if (!q) return total + (total === 1 ? ' cancha' : ' canchas') + ' en NEXUS';
        return n === 0 ? 'Ninguna coincide' : n + ' de ' + total + (total === 1 ? ' cancha' : ' canchas');
    }
    if (buscador) buscador.addEventListener('input', function () {
        var q = sinTildes(buscador.value.trim()), n = 0;
        filasC.forEach(function (f) {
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
})();
