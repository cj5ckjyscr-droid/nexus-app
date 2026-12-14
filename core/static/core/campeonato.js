/* Vista pública del campeonato: pestañas con guía deslizante y fixture por fechas. */
(function () {
    'use strict';
    var reducir = window.matchMedia('(prefers-reduced-motion: reduce)');

    /* ---- Pestañas: la píldora verde se desliza hasta la pestaña elegida ---- */
    var tabs = document.querySelector('.cp-tabs');
    if (tabs) {
        var guia = tabs.querySelector('.cp-tabs-guia');
        var mover = function () {
            var activa = tabs.querySelector('.cp-tab.active');
            if (!activa || !guia) return;
            guia.style.width = activa.offsetWidth + 'px';
            guia.style.transform = 'translateX(' + activa.offsetLeft + 'px)';
        };
        mover();
        tabs.addEventListener('shown.bs.tab', mover);
        window.addEventListener('resize', mover);
        if (document.fonts && document.fonts.ready) document.fonts.ready.then(mover);
        requestAnimationFrame(function () { tabs.classList.add('lista'); });
    }

    /* ---- Fixture: una fecha a la vez ---- */
    var fx = document.querySelector('.fx');
    if (!fx) return;
    var botones = Array.prototype.slice.call(fx.querySelectorAll('.fx-f'));
    var paneles = Array.prototype.slice.call(fx.querySelectorAll('.fx-panel'));
    var tira = fx.querySelector('.fx-fechas');
    var flechas = fx.querySelectorAll('.fx-flecha');
    if (!paneles.length) return;
    var actual = -1;
    fx.classList.add('una-fecha');

    function centrar(animar) {
        var b = botones[actual];
        if (!b || !tira.clientWidth) return;
        tira.scrollTo({ left: b.offsetLeft - (tira.clientWidth - b.offsetWidth) / 2, behavior: animar && !reducir.matches ? 'smooth' : 'auto' });
    }

    function ir(i, animar) {
        i = Math.max(0, Math.min(paneles.length - 1, i));
        if (i === actual) return;
        var dir = i > actual ? 1 : -1;
        paneles.forEach(function (p, k) { p.hidden = k !== i; p.classList.remove('entra'); });
        var p = paneles[i];
        if (animar && !reducir.matches) {
            p.style.setProperty('--dir', dir);
            void p.offsetWidth;
            p.classList.add('entra');
        }
        botones.forEach(function (b, k) { b.setAttribute('aria-pressed', k === i ? 'true' : 'false'); });
        actual = i;
        flechas[0].disabled = i === 0;
        flechas[1].disabled = i === paneles.length - 1;
        centrar(animar);
    }

    var inicial = paneles.findIndex(function (p) { return p.dataset.fecha === fx.dataset.actual; });
    ir(inicial < 0 ? paneles.length - 1 : inicial, false);

    botones.forEach(function (b, k) { b.addEventListener('click', function () { ir(k, true); }); });
    Array.prototype.forEach.call(flechas, function (f) {
        f.addEventListener('click', function () { ir(actual + Number(f.dataset.paso), true); });
    });
    tira.addEventListener('keydown', function (e) {
        if (e.key !== 'ArrowLeft' && e.key !== 'ArrowRight') return;
        e.preventDefault();
        ir(actual + (e.key === 'ArrowRight' ? 1 : -1), true);
        botones[actual].focus();
    });

    // Al abrir la pestaña Fixture la tira recién tiene tamaño: se centra la fecha elegida.
    var pestana = document.querySelector('[data-bs-target="#tab-fixture"]');
    if (pestana) pestana.addEventListener('shown.bs.tab', function () { centrar(false); });

    // Deslizar con el dedo sobre los partidos cambia de fecha.
    var zona = fx.querySelector('.fx-paneles'), x0 = null, y0 = 0;
    zona.addEventListener('touchstart', function (e) { x0 = e.touches[0].clientX; y0 = e.touches[0].clientY; }, { passive: true });
    zona.addEventListener('touchend', function (e) {
        if (x0 === null) return;
        var dx = e.changedTouches[0].clientX - x0, dy = e.changedTouches[0].clientY - y0;
        x0 = null;
        if (Math.abs(dx) > 60 && Math.abs(dx) > Math.abs(dy) * 1.5) ir(actual + (dx < 0 ? 1 : -1), true);
    }, { passive: true });
})();
