/* NEXUS SPORTOPS · service worker ({{ version }})
   Sin internet solo se puede: ver estadísticas ya visitadas y usar la vocalía
   de un partido cuya planilla tiene este dispositivo. Los envíos (POST) nunca
   se guardan ni se reintentan desde aquí. */
'use strict';
const VERSION = 'nexus-{{ version }}';
const ARMAZON = VERSION + '-armazon';
const PAGINAS = 'nexus-paginas';          // estadísticas y vocalía (sobrevive a versiones)
const SIN_INTERNET = '/sin-internet/';
const VOCALIA_APP = '/vocalia/app/';
const PRECARGA = {{ precarga|safe }};
const EXTERNOS = {{ externos|safe }};
const ESTADISTICAS = [/^\/$/, /^\/cancha\/[^/]+\/$/, /^\/campeonato\/\d+\/$/, /^\/llaves\/\d+\/$/, /^\/posiciones(_fase2)?\/\d+\/$/,
                      /^\/goleadores\/\d+\/$/, /^\/estadisticas\/\d+\/$/, /^\/proxima-jornada\/\d+\/$/];
const VOCALIA = [/^\/vocalia\/\d+\/$/, /^\/relampago\/partido\/\d+\/$/];
const ESPERA_RED_MS = 6000;
// Cola de la vocalía (la misma que usa la página): permite subir cambios con la app cerrada.
try { importScripts('{{ nexus_bd }}', '{{ vocalia_cola }}'); } catch (err) { /* sin cola: se sube al abrir la app */ }

self.addEventListener('install', (e) => {
    e.waitUntil((async () => {
        const c = await caches.open(ARMAZON);
        await c.addAll(PRECARGA);
        await Promise.all(EXTERNOS.map(async (url) => {
            try { await c.put(url, await fetch(url, { mode: 'no-cors' })); } catch (err) { /* se intentará al usarlo */ }
        }));
        await self.skipWaiting();
    })());
});

self.addEventListener('activate', (e) => {
    e.waitUntil((async () => {
        for (const k of await caches.keys()) {
            if (k.startsWith('nexus-') && k.endsWith('-armazon') && k !== ARMAZON) await caches.delete(k);
        }
        await self.clients.claim();
    })());
});

self.addEventListener('message', (e) => {
    if (e.data && e.data.tipo === 'limpiar') {
        e.waitUntil(caches.keys().then((ks) => Promise.all(ks.filter((k) => k.startsWith('nexus-')).map((k) => caches.delete(k)))));
    }
    if (e.data && e.data.tipo === 'guardar-vocalia') {
        e.waitUntil(guardarCopia(VOCALIA_APP));
    }
});

async function guardarCopia(url) {
    try {
        const r = await fetch(url, { credentials: 'same-origin' });
        if (r.ok && !r.redirected) await (await caches.open(PAGINAS)).put(url, r);
    } catch (err) { /* sin red */ }
}

function conTimeout(promesa, ms) {
    return new Promise((ok, mal) => {
        const t = setTimeout(() => mal(new Error('timeout')), ms);
        promesa.then((r) => { clearTimeout(t); ok(r); }, (e) => { clearTimeout(t); mal(e); });
    });
}

/* La copia guardada se marca con la hora en que se guardó: la página muestra
   «Sin conexión, mostrando lo de las HH:MM». */
async function marcarCopia(resp) {
    const fecha = resp.headers.get('X-Nexus-Guardado') || '';
    const html = await resp.text();
    return new Response(html.replace('<head>', '<head><meta name="nexus-copia" content="' + fecha + '">'), {
        headers: { 'Content-Type': 'text/html; charset=utf-8' },
    });
}

async function guardarRespuesta(cache, req, resp) {
    const cuerpo = await resp.clone().blob();
    const h = new Headers(resp.headers);
    h.set('X-Nexus-Guardado', new Date().toISOString());
    await cache.put(req, new Response(cuerpo, { status: resp.status, headers: h }));
}

async function navegar(req, url) {
    const esStats = ESTADISTICAS.some((r) => r.test(url.pathname));
    const esVocalia = VOCALIA.some((r) => r.test(url.pathname));
    try {
        const resp = await conTimeout(fetch(req), (esStats || esVocalia) ? ESPERA_RED_MS : 30000);
        // Solo se guardan las estadísticas (datos públicos). La vocalía en línea
        // trae cobros y deudas: no se guarda; sin red se usa el armazón sin dinero.
        if (esStats && resp.ok && !resp.redirected && (resp.headers.get('Content-Type') || '').includes('text/html')) {
            guardarRespuesta(await caches.open(PAGINAS), url.pathname, resp.clone());
        }
        return resp;
    } catch (err) {
        const paginas = await caches.open(PAGINAS);
        if (esStats) {
            const copia = await paginas.match(url.pathname);
            if (copia) return marcarCopia(copia);
        }
        if (esVocalia) {
            const app = await paginas.match(VOCALIA_APP);
            if (app) return app;
        }
        return (await caches.match(SIN_INTERNET)) || new Response('Sin conexión', { status: 503 });
    }
}

self.addEventListener('fetch', (e) => {
    const req = e.request;
    if (req.method !== 'GET') return;                      // los envíos nunca pasan por aquí
    const url = new URL(req.url);
    if (req.mode === 'navigate' && url.origin === location.origin) {
        e.respondWith(navegar(req, url));
        return;
    }
    // Archivos estáticos y librerías: lo guardado primero, si no la red.
    if ((url.origin === location.origin && url.pathname.startsWith('{{ static_url }}')) || EXTERNOS.some((x) => req.url.startsWith(x.split('?')[0]))
        || url.hostname.endsWith('fonts.gstatic.com')) {
        e.respondWith((async () => {
            const guardado = await caches.match(req);
            if (guardado) return guardado;
            const resp = await fetch(req);
            if (resp.ok || resp.type === 'opaque') (await caches.open(ARMAZON)).put(req, resp.clone());
            return resp;
        })());
    }
});

/* ---------- Notificaciones push ---------- */
self.addEventListener('push', (e) => {
    let d = {};
    try { d = e.data ? e.data.json() : {}; } catch (err) { d = { titulo: 'NEXUS', cuerpo: e.data && e.data.text() }; }
    e.waitUntil(self.registration.showNotification(d.titulo || 'NEXUS SPORTOPS', {
        body: d.cuerpo || '', icon: '{{ icono }}', badge: '{{ icono }}',
        tag: d.etiqueta || undefined, data: { url: d.url || '/' },
    }));
});

self.addEventListener('notificationclick', (e) => {
    e.notification.close();
    const destino = (e.notification.data && e.notification.data.url) || '/';
    e.waitUntil((async () => {
        const abiertas = await self.clients.matchAll({ type: 'window', includeUncontrolled: true });
        for (const c of abiertas) {
            if ('focus' in c) { await c.focus(); if ('navigate' in c) return c.navigate(destino); return; }
        }
        return self.clients.openWindow(destino);
    })());
});

/* ---------- Vocalía: subir cambios guardados cuando vuelve la señal (Android) ---------- */
self.addEventListener('sync', (e) => {
    if (e.tag === 'nexus-vocalia') {
        e.waitUntil((async () => {
            const clientes = await self.clients.matchAll({ type: 'window' });
            if (clientes.length) { clientes.forEach((c) => c.postMessage({ tipo: 'sincronizar' })); return; }
            if (self.NexusCola) await self.NexusCola.subirTodo();
        })());
    }
});
