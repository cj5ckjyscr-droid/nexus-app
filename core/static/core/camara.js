/* Fotos desde el teléfono: jugador, escudo y comprobante.

   En los campos <input type="file" data-foto="cuadrada|documento">:
   - "cuadrada" (jugador, escudo): abre un recorte cuadrado que se mueve con el
     dedo y se agranda con la barra; sale a 1024 px como máximo.
   - "documento" (comprobante): sin recorte, se reduce a 1600 px por el lado
     largo para que se lea el número de la transferencia.
   Siempre en JPEG 0,82: la foto pesa mucho menos y sube rápido con datos
   móviles. Si algo falla, se envía la foto original sin tocar. */
(function () {
    'use strict';
    var CALIDAD = 0.82, LADO_CUADRADA = 1024, LADO_DOCUMENTO = 1600;
    if (!window.DataTransfer || !window.HTMLCanvasElement) return;

    var css = document.createElement('style');
    css.textContent =
        '.nx-recorte{position:fixed;inset:0;z-index:2200;background:#F4F6F5;display:flex;flex-direction:column;color:#12261B;touch-action:none}' +
        '.nx-recorte-cab{display:flex;align-items:center;justify-content:space-between;padding:max(10px,env(safe-area-inset-top)) 12px 10px;background:#fff;border-bottom:1px solid #E3E8E5}' +
        '.nx-recorte-cab b{font-weight:700;font-size:1rem}' +
        '.nx-recorte-cab button{border:0;background:none;color:#166534;font-weight:700;min-height:44px;padding:0 8px}' +
        '.nx-recorte-zona{flex:1;display:grid;place-items:center;padding:12px;position:relative;overflow:hidden}' +
        '.nx-recorte-marco{position:relative;width:min(86vw,62vh,420px);aspect-ratio:1;overflow:hidden;border-radius:14px;box-shadow:0 0 0 3px #166534,0 0 0 100vmax rgba(244,246,245,.82);cursor:grab;background:#E3E8E5}' +
        '.nx-recorte-marco.redondo{border-radius:50%}' +
        '.nx-recorte-marco img{position:absolute;left:0;top:0;transform-origin:0 0;user-select:none;-webkit-user-drag:none;max-width:none}' +
        '.nx-recorte-pie{padding:8px 16px max(14px,env(safe-area-inset-bottom));display:grid;gap:10px}' +
        '.nx-recorte-pie label{display:flex;align-items:center;gap:10px;font-size:.88rem;color:#3B4842}' +
        '.nx-recorte-pie input{flex:1;accent-color:#166534}' +
        '.nx-recorte-pie p{margin:0;font-size:.84rem;color:#5B6670;text-align:center}' +
        '.nx-recorte-usar{min-height:52px;border:0;border-radius:14px;background:#166534;color:#fff;font-weight:800;font-size:1.02rem}' +
        '.nx-foto-vista{display:flex;align-items:center;gap:10px;margin-top:8px;font-size:.84rem;color:#5B6670}' +
        '.nx-foto-vista img{width:56px;height:56px;object-fit:cover;border-radius:12px;border:1px solid #E3E8E5;background:#fff}' +
        '.nx-foto-vista.documento img{object-fit:contain}';
    document.head.appendChild(css);

    function cargar(archivo) {
        return new Promise(function (ok, mal) {
            var url = URL.createObjectURL(archivo), img = new Image();
            img.onload = function () { ok({ img: img, url: url }); };
            img.onerror = function () { URL.revokeObjectURL(url); mal(new Error('No se pudo leer la foto.')); };
            img.src = url;
        });
    }

    function aJPEG(lienzo, nombre) {
        return new Promise(function (ok, mal) {
            lienzo.toBlob(function (blob) {
                if (!blob) { mal(new Error('sin blob')); return; }
                ok(new File([blob], (nombre || 'foto').replace(/\.[^.]+$/, '') + '.jpg', { type: 'image/jpeg', lastModified: Date.now() }));
            }, 'image/jpeg', CALIDAD);
        });
    }

    function documento(img, nombre) {
        var k = Math.min(1, LADO_DOCUMENTO / Math.max(img.naturalWidth, img.naturalHeight));
        var c = document.createElement('canvas');
        c.width = Math.round(img.naturalWidth * k);
        c.height = Math.round(img.naturalHeight * k);
        var x = c.getContext('2d');
        x.fillStyle = '#fff';
        x.fillRect(0, 0, c.width, c.height);
        x.drawImage(img, 0, 0, c.width, c.height);
        return aJPEG(c, nombre);
    }

    /* Recorte cuadrado: la foto cubre el marco; se arrastra y se acerca. */
    function recortar(img, nombre, redondo) {
        return new Promise(function (ok, cancelar) {
            var capa = document.createElement('div');
            capa.className = 'nx-recorte';
            capa.setAttribute('role', 'dialog');
            capa.setAttribute('aria-modal', 'true');
            capa.setAttribute('aria-label', 'Ajustar la foto');
            capa.innerHTML =
                '<div class="nx-recorte-cab"><button type="button" data-r="cancelar">Cancelar</button><b>Ajusta la foto</b><span style="width:70px"></span></div>' +
                '<div class="nx-recorte-zona"><div class="nx-recorte-marco' + (redondo ? ' redondo' : '') + '"></div></div>' +
                '<div class="nx-recorte-pie"><p>Mueve la foto con el dedo para centrarla.</p>' +
                '<label><i class="bi bi-zoom-out" aria-hidden="true"></i><input type="range" min="1" max="3" step="0.01" value="1" aria-label="Acercar"><i class="bi bi-zoom-in" aria-hidden="true"></i></label>' +
                '<button type="button" class="nx-recorte-usar" data-r="usar">Usar esta foto</button></div>';
            document.body.appendChild(capa);
            var marco = capa.querySelector('.nx-recorte-marco'), zoom = capa.querySelector('input');
            var vista = img.cloneNode();
            marco.appendChild(vista);
            var lado = marco.clientWidth, w = img.naturalWidth, h = img.naturalHeight;
            var base = lado / Math.min(w, h), escala = base, x = (lado - w * base) / 2, y = (lado - h * base) / 2;
            var punteros = {}, previo = null;

            function limitar() {
                x = Math.min(0, Math.max(lado - w * escala, x));
                y = Math.min(0, Math.max(lado - h * escala, y));
                vista.style.transform = 'translate(' + x + 'px,' + y + 'px) scale(' + escala + ')';
            }
            function acercar(nueva, cx, cy) {
                nueva = Math.max(base, Math.min(base * 3, nueva));
                x = cx - (cx - x) * nueva / escala;
                y = cy - (cy - y) * nueva / escala;
                escala = nueva;
                zoom.value = escala / base;
                limitar();
            }
            limitar();
            marco.addEventListener('pointerdown', function (e) {
                marco.setPointerCapture(e.pointerId);
                punteros[e.pointerId] = [e.clientX, e.clientY];
            });
            marco.addEventListener('pointermove', function (e) {
                if (!punteros[e.pointerId]) return;
                var ids = Object.keys(punteros);
                if (ids.length === 2) {
                    punteros[e.pointerId] = [e.clientX, e.clientY];
                    var a = punteros[ids[0]], b = punteros[ids[1]], d = Math.hypot(a[0] - b[0], a[1] - b[1]);
                    var r = marco.getBoundingClientRect();
                    if (previo) acercar(escala * d / previo, (a[0] + b[0]) / 2 - r.left, (a[1] + b[1]) / 2 - r.top);
                    previo = d;
                    return;
                }
                x += e.clientX - punteros[e.pointerId][0];
                y += e.clientY - punteros[e.pointerId][1];
                punteros[e.pointerId] = [e.clientX, e.clientY];
                limitar();
            });
            ['pointerup', 'pointercancel'].forEach(function (t) {
                marco.addEventListener(t, function (e) { delete punteros[e.pointerId]; previo = null; });
            });
            zoom.addEventListener('input', function () { acercar(base * Number(zoom.value), lado / 2, lado / 2); });

            function cerrar() { capa.remove(); document.removeEventListener('keydown', tecla); }
            function tecla(e) { if (e.key === 'Escape') { cerrar(); cancelar(new Error('cancelado')); } }
            document.addEventListener('keydown', tecla);
            capa.addEventListener('click', function (e) {
                var b = e.target.closest('[data-r]');
                if (!b) return;
                if (b.dataset.r === 'cancelar') { cerrar(); cancelar(new Error('cancelado')); return; }
                var sx = -x / escala, sy = -y / escala, sl = lado / escala;
                var salida = Math.round(Math.min(LADO_CUADRADA, sl));
                var c = document.createElement('canvas');
                c.width = c.height = salida;
                var cx = c.getContext('2d');
                cx.fillStyle = '#fff';
                cx.fillRect(0, 0, salida, salida);
                cx.drawImage(img, sx, sy, sl, sl, 0, 0, salida, salida);
                cerrar();
                aJPEG(c, nombre).then(ok, cancelar);
            });
            capa.querySelector('.nx-recorte-usar').focus();
        });
    }

    function mostrarVista(input, archivo, tipo) {
        var v = input.parentNode.querySelector('.nx-foto-vista[data-para="' + input.name + '"]');
        if (!v) {
            v = document.createElement('div');
            v.className = 'nx-foto-vista' + (tipo === 'documento' ? ' documento' : '');
            v.dataset.para = input.name;
            input.insertAdjacentElement('afterend', v);
        }
        var url = URL.createObjectURL(archivo);
        v.innerHTML = '';
        var i = document.createElement('img');
        i.alt = 'Vista previa';
        i.src = url;
        i.onload = function () { URL.revokeObjectURL(url); };
        var t = document.createElement('span');
        t.textContent = 'Lista para subir (' + Math.max(1, Math.round(archivo.size / 1024)) + ' KB)';
        v.appendChild(i);
        v.appendChild(t);
    }

    function reemplazar(input, archivo) {
        var dt = new DataTransfer();
        dt.items.add(archivo);
        input.dataset.procesando = '1';
        input.files = dt.files;
        delete input.dataset.procesando;
    }

    document.addEventListener('change', function (e) {
        var input = e.target;
        if (!input.matches || !input.matches('input[type=file][data-foto]') || input.dataset.procesando) return;
        var original = input.files && input.files[0];
        if (!original || !/^image\//.test(original.type) || original.type === 'image/gif') return;
        var tipo = input.dataset.foto;
        cargar(original).then(function (r) {
            var hecho = tipo === 'cuadrada' ? recortar(r.img, original.name, input.dataset.fotoForma === 'redonda') : documento(r.img, original.name);
            return hecho.then(function (f) { URL.revokeObjectURL(r.url); return f; }, function (err) { URL.revokeObjectURL(r.url); throw err; });
        }).then(function (archivo) {
            // Solo se usa la versión liviana si de verdad pesa menos.
            var final = archivo.size < original.size || tipo === 'cuadrada' ? archivo : original;
            reemplazar(input, final);
            mostrarVista(input, final, tipo);
        }).catch(function (err) {
            if (err && err.message === 'cancelado') { input.value = ''; return; }
            if (window.console) console.warn('Foto sin procesar:', err && err.message);
            mostrarVista(input, original, tipo);   // se sube la original; el servidor también la reduce
        });
    });
})();
