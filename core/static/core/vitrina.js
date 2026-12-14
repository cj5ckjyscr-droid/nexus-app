/* Vitrina NEXUS: pestañas de funciones (teclado accesible, sin avance
   automático) y buscador de canchas. */
(function () {
    // ---------- Pestañas ----------
    var tabs = Array.prototype.slice.call(document.querySelectorAll('.vt-tab'));
    function activar(i, enfocar) {
        i = (i + tabs.length) % tabs.length;
        tabs.forEach(function (t, k) {
            var sel = k === i, panel = document.getElementById(t.getAttribute('aria-controls'));
            t.setAttribute('aria-selected', sel);
            t.tabIndex = sel ? 0 : -1;
            panel.hidden = !sel;
            if (sel) { panel.classList.remove('entra'); void panel.offsetWidth; panel.classList.add('entra'); }
        });
        if (enfocar) tabs[i].focus();
        tabs[i].scrollIntoView({ block: 'nearest', inline: 'nearest' });
    }
    tabs.forEach(function (t, i) {
        t.addEventListener('click', function () { activar(i); });
        t.addEventListener('keydown', function (e) {
            var n = { ArrowRight: i + 1, ArrowDown: i + 1, ArrowLeft: i - 1, ArrowUp: i - 1, Home: 0, End: tabs.length - 1 }[e.key];
            if (n === undefined) return;
            e.preventDefault(); activar(n, true);
        });
    });

    // ---------- Buscador de canchas ----------
    var lista = document.getElementById('listaCanchas');
    if (!lista) return;
    var filas = Array.prototype.slice.call(lista.querySelectorAll('.vc-fila'));
    var buscador = document.getElementById('buscadorCanchas');
    var cuenta = document.getElementById('cuentaCanchas');
    var vacio = document.getElementById('sinResultados');
    var botonMas = document.getElementById('verTodasCanchas');
    var limite = parseInt(lista.getAttribute('data-mostrar'), 10) || filas.length;
    var total = filas.length;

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

    function sinTildes(t) { return t.normalize('NFD').replace(/[̀-ͯ]/g, '').toLowerCase(); }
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
})();
