/* NEXUS · modo navideño: guirnalda de luces bajo la barra y nieve que cae
   detrás del contenido (nunca encima de botones ni textos). Liviano: pocos
   copos, ~30 cuadros por segundo, se detiene con la pestaña oculta y no se
   activa si la persona pidió menos movimiento. */
(function () {
    'use strict';
    if (!document.documentElement.classList.contains('navidad')) return;
    var reducido = window.matchMedia && matchMedia('(prefers-reduced-motion: reduce)').matches;
    var COLORES = ['#E0313A', '#F2B705', '#22A35A', '#2F7DE1', '#F28C28'];

    /* ---------- Guirnalda ---------- */
    function guirnalda() {
        var nav = document.querySelector('.nx-nav');
        if (!nav) return;
        var caja = document.createElement('div');
        caja.className = 'nv-luces';
        caja.setAttribute('aria-hidden', 'true');
        nav.appendChild(caja);

        function dibujar() {
            var ancho = nav.clientWidth;
            var paso = ancho < 576 ? 38 : 48;
            var n = Math.max(6, Math.round(ancho / paso));
            paso = ancho / n;
            var d = 'M0 1', html = '';
            for (var i = 0; i < n; i++) {
                var x0 = i * paso, x1 = x0 + paso, xm = x0 + paso / 2;
                d += ' Q' + xm.toFixed(1) + ' 13 ' + x1.toFixed(1) + ' 1';
                html += '<span class="nv-foco" style="left:' + xm.toFixed(1) + 'px;top:8px;--c:' + COLORES[i % COLORES.length] +
                        ';--d:' + (-(i * 0.37) % 2.4).toFixed(2) + 's"></span>';
            }
            caja.innerHTML = '<svg viewBox="0 0 ' + ancho + ' 14" preserveAspectRatio="none"><path d="' + d + '"/></svg>' + html;
        }
        dibujar();
        var t = null;
        window.addEventListener('resize', function () { clearTimeout(t); t = setTimeout(dibujar, 150); });
    }

    /* ---------- Nieve ---------- */
    function nieve() {
        if (reducido || document.body.hasAttribute('data-sin-nieve') || !window.requestAnimationFrame) return;
        var lienzo = document.createElement('canvas');
        lienzo.className = 'nv-nieve';
        lienzo.setAttribute('aria-hidden', 'true');
        document.body.appendChild(lienzo);
        var ctx = lienzo.getContext('2d');
        if (!ctx) return;
        var copos = [], w = 0, h = 0, dpr = 1, ultimo = 0, corriendo = false;

        function nuevoCopo(arriba) {
            var r = 1.2 + Math.random() * 2.6;
            return {
                x: Math.random() * w, y: arriba ? -10 - Math.random() * h * 0.3 : Math.random() * h,
                r: r, vy: 0.25 + r * 0.16 + Math.random() * 0.2, fase: Math.random() * Math.PI * 2,
                amp: 0.3 + Math.random() * 0.6, estrella: r > 3, giro: Math.random() * Math.PI,
                a: 0.35 + Math.random() * 0.4,
            };
        }
        function medir() {
            dpr = Math.min(window.devicePixelRatio || 1, 2);
            w = window.innerWidth; h = window.innerHeight;
            lienzo.width = Math.round(w * dpr); lienzo.height = Math.round(h * dpr);
            ctx.setTransform(dpr, 0, 0, dpr, 0, 0);
            var total = Math.min(70, Math.round((w * h) / 17000));
            while (copos.length < total) copos.push(nuevoCopo(false));
            copos.length = total;
        }
        function estrella(c) {
            ctx.save();
            ctx.translate(c.x, c.y); ctx.rotate(c.giro);
            ctx.beginPath();
            for (var k = 0; k < 3; k++) {
                ctx.moveTo(-c.r * 1.6, 0); ctx.lineTo(c.r * 1.6, 0);
                ctx.rotate(Math.PI / 3);
            }
            ctx.stroke();
            ctx.restore();
        }
        function cuadro(t) {
            if (!corriendo) return;
            requestAnimationFrame(cuadro);
            if (t - ultimo < 33) return;   // ~30 cuadros por segundo alcanzan
            var dt = Math.min(3, (t - ultimo) / 16.7 || 1);
            ultimo = t;
            ctx.clearRect(0, 0, w, h);
            ctx.lineWidth = 1.1; ctx.lineCap = 'round';
            for (var i = 0; i < copos.length; i++) {
                var c = copos[i];
                c.fase += 0.012 * dt;
                c.y += c.vy * dt;
                c.x += Math.sin(c.fase) * c.amp * 0.6 * dt;
                c.giro += 0.004 * dt;
                if (c.y > h + 10) { copos[i] = nuevoCopo(true); continue; }
                if (c.x > w + 10) c.x = -10; else if (c.x < -10) c.x = w + 10;
                ctx.globalAlpha = c.a;
                if (c.estrella) { ctx.strokeStyle = '#8FB0CC'; estrella(c); }
                else {
                    ctx.fillStyle = '#A9C3D9';
                    ctx.beginPath(); ctx.arc(c.x, c.y, c.r, 0, Math.PI * 2); ctx.fill();
                }
            }
            ctx.globalAlpha = 1;
        }
        function arrancar() { if (corriendo) return; corriendo = true; ultimo = 0; requestAnimationFrame(cuadro); }
        function parar() { corriendo = false; }

        medir();
        var t = null;
        window.addEventListener('resize', function () { clearTimeout(t); t = setTimeout(medir, 150); });
        document.addEventListener('visibilitychange', function () { if (document.hidden) parar(); else arrancar(); });
        if (!document.hidden) arrancar();
    }

    function iniciar() { guirnalda(); nieve(); }
    if (document.readyState === 'loading') document.addEventListener('DOMContentLoaded', iniciar); else iniciar();
})();
