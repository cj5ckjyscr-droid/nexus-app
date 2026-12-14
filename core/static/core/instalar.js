/* Guía para instalar: elige la pestaña según el aparato y ofrece la
   instalación directa cuando el navegador la permite (ver NexusInstalar en app.js). */
(function () {
    var ua = navigator.userAgent || '';
    var esIOS = /iPhone|iPad|iPod/.test(ua) || (/Macintosh/.test(ua) && navigator.maxTouchPoints > 1);
    var esAndroid = /Android/.test(ua);
    var tabs = Array.prototype.slice.call(document.querySelectorAll('.ins-tab'));

    function activar(tab, enfocar) {
        tabs.forEach(function (t) {
            var sel = t === tab;
            t.setAttribute('aria-selected', sel);
            t.tabIndex = sel ? 0 : -1;
            document.getElementById(t.getAttribute('aria-controls')).hidden = !sel;
        });
        if (enfocar) tab.focus();
    }
    tabs.forEach(function (t, i) {
        t.addEventListener('click', function () { activar(t); });
        t.addEventListener('keydown', function (e) {
            var n = { ArrowRight: i + 1, ArrowLeft: i - 1, Home: 0, End: tabs.length - 1 }[e.key];
            if (n === undefined) return;
            e.preventDefault();
            activar(tabs[(n + tabs.length) % tabs.length], true);
        });
    });

    var detectado = document.getElementById('insDetectado');
    var cual = esIOS ? 'iphone' : esAndroid ? 'android' : 'pc';
    activar(document.getElementById('tab-' + cual));
    detectado.textContent = esIOS ? 'Elegimos iPhone porque entraste desde uno.'
        : esAndroid ? 'Elegimos Android porque entraste desde uno.'
        : 'Elegimos computadora porque entraste desde una. Para el celular, toca Android o iPhone.';
    detectado.hidden = false;

    // Instalación con un toque (Chrome, Edge, Samsung Internet)
    var caja = document.getElementById('insDirecto');
    var boton = document.getElementById('insInstalar');
    var ya = document.getElementById('insYa');
    function revisar() {
        var I = window.NexusInstalar;
        if (!I) return;
        if (I.instalada()) { ya.hidden = false; caja.hidden = true; return; }
        caja.hidden = !I.directo();
    }
    document.addEventListener('nexus:puede-instalar', revisar);
    document.addEventListener('nexus:instalada', function () { caja.hidden = true; ya.hidden = false; });
    boton.addEventListener('click', function () {
        window.NexusInstalar.instalar().then(function (ok) { if (ok) { caja.hidden = true; ya.hidden = false; } });
    });
    revisar();
})();
