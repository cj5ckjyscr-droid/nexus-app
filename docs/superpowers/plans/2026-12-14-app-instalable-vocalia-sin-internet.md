# App instalable y vocalía sin internet: plan de implementación

> **Para agentes:** usar superpowers:executing-plans. Los pasos usan casillas (`- [ ]`).

**Objetivo:** convertir NEXUS en una app instalable (PWA) con:
- estadísticas y vocalía que funcionan sin internet;
- una planilla por dispositivo;
- cero duplicados en todo el sistema;
- bitácora de soporte;
- notificaciones push con recordatorio;
- cámara con recorte y compresión.

**Arquitectura:**
- **Django sigue armando las pantallas.**
- **Capa PWA:** un service worker en `/sw.js` cachea el armazón, las páginas de
  estadísticas y la pantalla de vocalía (primero la red; si falla, la última
  copia).
- **Vocalía:** se dibuja con JS desde un estado guardado en IndexedDB.
- **Sincronización:** sube eventos con código único a una API JSON. La API
  reaplica las reglas en `core/services/vocalia.py` dentro de `select_for_update`.
- **Control de dispositivos:** `PlanillaPartido` decide qué dispositivo puede
  anotar. Lo que llega de un dispositivo sin planilla va a `BitacoraPlanilla`
  para revisión.

**Tecnologías:** Django 6, JS sin compilar, IndexedDB, Service Worker, Web Push
(`pywebpush` + VAPID), GitHub Actions (cron) y Playwright para la prueba visual.

**Spec:** `docs/superpowers/specs/2026-12-14-app-instalable-vocalia-sin-internet-design.md`

## Restricciones globales

- Sin herramientas de compilación de JS: archivos estáticos en `core/static/core/`.
- Sin internet solo funcionan las estadísticas y la vocalía con la planilla
  tomada. El resto muestra «Necesitas internet para esto».
- **En el teléfono nunca se guardan** cédula, teléfono, finanzas ni pagos.
- **La unicidad de códigos la impone la base de datos** (`unique=True`), no solo
  Python.
- Retención de la bitácora: `DIAS_RETENCION_TRAZABILIDAD` (20 días), excepto
  `EN_REVISION` sin resolver. `EnvioProcesado` se borra a los 2 días.
- Solo el dueño o el staff (`ORG`), o el superusuario en modo soporte, pueden
  forzar el traspaso de la planilla y resolver revisiones.
- **Partidos cerrados** (`JUG`/`WO`): siguen con el flujo actual de edición del
  administrador, que exige red. El motor de eventos sin red es para partidos
  `PROG`, `VIVO` y `ACTA`.
- **Exigen red:** cobrar deuda, multa y W.O.
- Diseño claro, verde césped y Barlow Condensed, sin los patrones vetados del
  CLAUDE.md. Controles de al menos 44 px en la vocalía.
- Textos en español. Responder al usuario en español.

## Puntos de revisión

1. **Un mismo lote enviado dos veces** (la respuesta se perdió): no cambia nada la
   segunda vez y responde `ya_estaba`.
2. **Eventos que llegan después de un traspaso forzado:** no se aplican; quedan
   `EN_REVISION`.
3. **Tercera figura o incidencia de un jugador sin `ASIS`, enviadas sin red:** el
   servidor las rechaza con un motivo y la vocalía lo muestra.
4. **Finalizar el acta sin red con una firma faltante:** el acta queda en `ACTA`,
   igual que hoy.
5. **Cerrar sesión con cambios pendientes:** se bloquea con un aviso.

---

### Tarea 1: Cero duplicados en los formularios

**Archivos:**
- Crear `core/envios.py`: el decorador `envio_unico`.
- Modificar:
  - `core/models.py`: modelo `EnvioProcesado` y limpieza en
    `limpiar_trazabilidad_vieja`;
  - `core/templates/core/base.html`: el JS agrega `_envio` a todo form POST;
  - las vistas que crean registros o mueven dinero.
- Prueba: `core/tests_envio_unico.py`.

**Interfaces:**
- Produce:
  - `EnvioProcesado(codigo: UUID unique, usuario FK null, ruta str, respuesta JSON, fecha)`;
  - `reclamar_envio(codigo, usuario, ruta) -> EnvioProcesado | None`, que devuelve
    None si el código ya existía;
  - el decorador `@envio_unico`.

- [ ] Prueba: el mismo POST con el mismo `_envio` sobre `registrar_pago` crea un
  solo `Pago` y el segundo responde con el mismo redirect. Un POST sin `_envio`
  funciona como antes. Un `_envio` inválido (no UUID) se ignora.
- [ ] Implementar. El decorador:
  - corre la vista dentro de `transaction.atomic()`;
  - crea `EnvioProcesado` primero, así un `IntegrityError` significa duplicado;
  - si la respuesta es un redirect, guarda la URL;
  - si es un duplicado, devuelve `HttpResponseRedirect(url guardada)`, o 409 si
    no hay URL;
  - si la vista responde 4xx/5xx o lanza un error, revierte el registro del
    código.
- [ ] Aplicar el decorador a:
  - el POST de `gestionar_vocalia` (cobro, multa, W.O.);
  - `registrar_pago`, `registrar_pago_saas`, los abonos de finanzas;
  - la creación de equipos, jugadores, torneos y partidos;
  - inscripción y solicitud de equipo;
  - `eliminar_multa`, `revertir_cobro_sancion`.
- [ ] JS en `base.html`: al enviar un form POST sin `_envio`, agregar un input
  oculto con `crypto.randomUUID()`, generado al cargar el form. Así el reintento
  del mismo form, que conserva el valor, se reconoce como duplicado.
- [ ] Correr la suite completa y hacer commit.

### Tarea 2: Capa PWA (instalable y estadísticas sin internet)

**Archivos:**
- Crear:
  - `core/views_app.py`: `service_worker`, `manifest`, `sin_internet`;
  - `core/static/core/sw.js` (la plantilla del SW, que se sirve en `/sw.js`);
  - `core/static/core/app.js`: registro del SW, botón «Instalar», aviso de
    conexión, limpieza al cerrar sesión;
  - `core/templates/core/sin_internet.html`;
  - los íconos en `core/static/core/iconos/`.
- Modificar: `config/urls.py` y `base.html` (manifest, meta de theme y
  apple-touch-icon, botón de instalar).
- Prueba: `core/tests_pwa.py`.

**Interfaces:**
- Produce:
  - el nombre de caché `nexus-v<version>`;
  - el mensaje `postMessage({tipo:'limpiar'})` al SW, que borra las cachés;
  - el atributo `data-sin-red` en `<body>` cuando no hay conexión;
  - en `window.NexusApp`: `enLinea()` y `alCambiarConexion(fn)`.

- [ ] Pruebas:
  - `/sw.js` responde 200 con `Content-Type: application/javascript` y
    `Service-Worker-Allowed: /`;
  - `/manifest.webmanifest` responde con `display=standalone` y los íconos 192 y
    512;
  - `/sin-internet/` responde 200.
- [ ] Implementar el SW:
  - **precache:** el armazón y `/sin-internet/`;
  - **navegación GET de estadísticas** (`/campeonato/`, `/tabla/`, `/goleadores/`,
    `/llaves/`, `/proxima-jornada/`, `/vocalia/`, `/relampago/partido/` y la
    raíz): primero la red con un timeout de 6 s; si falla, la copia, con la
    cabecera `X-Nexus-Copia: <fecha>`;
  - **el resto de navegaciones sin red:** responde con `/sin-internet/`;
  - **los POST nunca se tocan.**
- [ ] Banda «Sin conexión, mostrando lo de las HH:MM» cuando la página viene de la
  copia (el SW agrega `?copia` vía cabecera; `app.js` la lee con
  `performance.getEntriesByType('navigation')` o con un mensaje del SW).
- [ ] Botón «Instalar app» en el menú:
  - en Android, `beforeinstallprompt`;
  - en iPhone, un modal con los pasos de Safari dibujados con iconos;
  - se oculta si ya está en `display-mode: standalone`.
- [ ] Logout: el link o form de salir pasa por `app.js`. Si
  `NexusVocalia.pendientes() > 0`, avisa y no sale. Si no, borra las cachés e
  IndexedDB y sale.
- [ ] Correr la suite y hacer commit.

### Tarea 3: Planilla por dispositivo

**Archivos:**
- Crear `core/services/planilla.py`.
- Modificar `core/models.py` (`PlanillaPartido`).
- Prueba: `core/tests_planilla.py`.

**Interfaces:**
- Produce:
  - `PlanillaPartido(partido O2O, dispositivo_id str(36), etiqueta str, usuario FK, tomada_en, ultimo_latido, pendientes int, version int)`;
  - `tomar(partido, dispositivo, etiqueta, usuario) -> (planilla, propia: bool)`;
  - `latido(partido, dispositivo, version, pendientes) -> planilla_vigente`;
  - `soltar(partido, dispositivo, pendientes) -> bool`;
  - `traer(partido, dispositivo, etiqueta, usuario) -> bool`: inmediato solo si
    el último latido fue hace menos de 60 s y con 0 pendientes;
  - `forzar(partido, dispositivo, etiqueta, usuario, por) -> planilla`, solo para
    `ORG` o soporte; sube `version`;
  - `liberar(partido)`: al cerrar el acta;
  - `es_vigente(partido, dispositivo, version) -> bool`.

- [ ] Pruebas:
  - tomar libre;
  - tomar ocupada no la quita;
  - traer con un latido de hace 30 s y 0 pendientes funciona; con 2 pendientes o
    con un latido de hace 90 s falla;
  - soltar con pendientes falla;
  - forzar sube `version`;
  - después de forzar, `es_vigente` del viejo da False;
  - la planilla no vence por tiempo (un latido de hace 3 días sigue siendo del
    dueño).
- [ ] Implementar con `select_for_update`. Toda operación registra en
  `BitacoraPlanilla` (Tarea 5) los tipos `TOMADA`, `SOLTADA`, `TRAIDA` y
  `FORZADA`. El modelo de bitácora se crea en esta tarea, junto con la migración.
- [ ] Hacer commit.

### Tarea 4: Motor de eventos de vocalía y API

**Archivos:**
- Crear:
  - `core/services/vocalia.py`;
  - `core/views_api_vocalia.py`.
- Modificar: `core/views.py`, para que `registrar_incidencia`,
  `eliminar_evento_ultimo`, `toggle_asistencia` y la rama `guardar_informe`
  deleguen en el servicio; y `config/urls.py`.
- Prueba: `core/tests_vocalia_motor.py`.

**Interfaces:**
- Produce:
  - `aplicar_evento(partido, evento: dict, usuario) -> dict`. El evento es
    `{codigo, tipo, jugador?, datos?}`; los tipos son `ASIS_ENTRA`, `ASIS_SALE`,
    `GOL`, `TA`, `TR`, `STAR`, `QUITAR` (con `datos.tipo`) y `ACTA` (con
    `datos: informe_vocal, informe_arbitro, firma_local, firma_visita, validado_local, validado_visita, penales_local, penales_visita, finalizar`).
    Devuelve `{codigo, resultado: 'aplicado'|'ya_estaba'|'rechazado', motivo?}`;
  - `estado_partido(partido) -> dict`: partido, equipos, marcador, estado,
    jugadores `{id, nombres, dorsal, equipo, habilitado, motivo}`, eventos
    `{id, jugador, tipo}`, `max_figuras: 2` y la planilla vigente. **Sin cédula ni
    teléfono.**
  - API:
    - `GET /api/vocalia/<id>/estado`;
    - `POST /api/vocalia/<id>/planilla` con `{accion: tomar|latido|soltar|traer|forzar, dispositivo, etiqueta, version, pendientes}`;
    - `POST /api/vocalia/<id>/eventos` con `{dispositivo, version, eventos: [...]}`,
      que responde `{resultados, estado}`.

- [ ] Pruebas:
  - un lote repetido da `ya_estaba` y no altera `DetallePartido`;
  - un `GOL` sin `ASIS` da `rechazado`;
  - la segunda `TA` crea `DA`;
  - la tercera `STAR` da `rechazado`;
  - `QUITAR` de `TA` con `DA` restaura la `TA`;
  - `ACTA` con `finalizar` y ambas firmas pasa a `JUG` y aplica sanciones; sin
    firmas queda en `ACTA`;
  - eventos con una `version` vieja no se aplican y crean `BitacoraPlanilla`
    `EN_REVISION`;
  - un partido `JUG` rechaza los eventos (responde 409, «partido cerrado»);
  - un usuario sin rol `ORG`/`VOC` recibe 403;
  - las vistas viejas siguen pasando las pruebas existentes.
- [ ] Implementar:
  - cada evento corre en su propia transacción con `select_for_update` del
    partido;
  - el código se registra con `EnvioProcesado` (ruta `vocalia:<partido_id>`);
  - se escribe `EdicionPartido` solo si el partido estaba cerrado (como hoy) y se
    crea `DetallePartido` igual que hoy;
  - `ACTA` reutiliza la lógica movida desde `gestionar_vocalia` a
    `guardar_acta(partido, datos) -> (estado, mensaje)`, que incluye la regla de
    empate de la llave; al finalizar llama a `planilla.liberar`;
  - CSRF: la API usa el token CSRF de la cookie (cabecera `X-CSRFToken`).
- [ ] Correr la suite y hacer commit.

### Tarea 5: Pantalla de vocalía que funciona sin internet

**Archivos:**
- Crear `core/static/core/vocalia.js` (estado, IndexedDB, cola, render, Wake Lock
  y vibración).
- Modificar:
  - `core/templates/core/gestionar_vocalia.html`: los paneles de jugadores y el
    marcador se dibujan desde JS cuando el partido está abierto; se carga el JSON
    inicial; el acta se envía como evento `ACTA`;
  - `core/views.py` (contexto de `gestionar_vocalia`).

**Interfaces:**
- Consume la API de la Tarea 4 y `window.NexusApp` de la Tarea 2.
- Produce en `window.NexusVocalia`: `pendientes()` y `sincronizar()`.

- [ ] Comportamiento:
  - al abrir con red: `GET estado` y luego `tomar`. Si la planilla es de otro
    dispositivo, modo solo mirar (sondeo cada 10 s) con «La lleva X desde Y» y los
    botones «Traer aquí» y, para `ORG`, «Forzar». Sin red: estado desde IndexedDB
    solo si la planilla es de este dispositivo; si no, «Necesitas internet para
    abrir esta planilla»;
  - cada toque: guarda el evento en IndexedDB, aplica las reglas locales (las
    mismas del servidor), vuelve a dibujar, vibra 30 ms en gol o tarjeta y
    agenda la sincronización;
  - **sincronización:** lotes de hasta 50 eventos en orden. Al responder, los
    rechazados se muestran en un aviso y se reemplaza el estado por el oficial
    más los pendientes aún no enviados. Se reintenta al pasar a online, al
    hacerse visible la página, cada 5 s con pendientes y con
    `registration.sync` (`nexus-vocalia`) en Android;
  - **latido:** cada 20 s con red, con los pendientes;
  - **indicador fijo:** «Sin conexión», «N cambios por subir» o «Todo guardado»;
  - **Wake Lock:** mientras la página está visible y el partido abierto;
  - los forms de cobro, multa y W.O. se deshabilitan con `data-sin-red`;
  - `navigator.storage.persist()` al abrir.
- [ ] Prueba con Playwright (`context.setOffline`):
  - anotar 2 goles sin red, recargar la página, ver 2-0, volver la red y
    comprobar que se suben exactamente 2 `GOL`;
  - un segundo contexto ve «La lleva…» y no puede anotar.
- [ ] Capturas en 390 px y en PC. Hacer commit.

### Tarea 6: Bitácora y pantalla de soporte

**Archivos:**
- Crear:
  - `core/views_planillas.py`;
  - `core/templates/core/planillas_soporte.html`.
- Modificar:
  - `core/models.py` (`BitacoraPlanilla` ya creado, más la retención);
  - `config/urls.py`;
  - el enlace en el panel del organizador y en el panel SaaS.
- Prueba: `core/tests_planillas_soporte.py`.

**Interfaces:**
- Produce:
  - `BitacoraPlanilla(partido FK, tipo, usuario FK null, dispositivo str, detalle JSON, resuelto bool, fecha)`;
  - el tipo `SINCRONIZADO` se registra solo si el lote estuvo más de 60 s sin red
    (el cliente manda `desconectado_desde`);
  - las vistas `planillas_cancha` (lista de problemas), `planilla_detalle` y
    `resolver_revision` (POST con `aplicar: [codigos] | todo` o `descartar`).

- [ ] Pruebas:
  - `ORG` ve solo su cancha;
  - el superusuario sin modo soporte es redirigido al panel SaaS;
  - aplicar una revisión crea los `DetallePartido` una sola vez aunque se envíe
    dos veces;
  - la retención borra lo viejo pero conserva `EN_REVISION` sin resolver.
- [ ] Hacer commit.

### Tarea 7: Notificaciones push y recordatorio

**Archivos:**
- Crear:
  - `core/notificaciones.py`;
  - `core/views_push.py`;
  - `.github/workflows/recordatorios.yml`.
- Modificar:
  - `core/models.py` (`SuscripcionPush`, `Seguimiento` y
    `Partido.recordatorio_enviado`);
  - `sw.js` (eventos `push` y `notificationclick`);
  - `app.js` (suscribirse);
  - las plantillas del campeonato y del equipo (botón «Seguir»);
  - `requirements.txt` (`pywebpush`).
- Prueba: `core/tests_push.py`.

**Interfaces:**
- Produce:
  - `notificar(usuarios=None, equipos=None, torneos=None, titulo, cuerpo, url)`, que
    se envía con `transaction.on_commit`;
  - `/push/clave`, `/push/suscribir`, `/push/seguir` (POST alterna) y
    `/tareas/recordatorios` (POST con la cabecera `X-Tarea-Token` igual a
    `TAREAS_TOKEN`).

- [ ] Pruebas, con el envío simulado (mock de `webpush`):
  - pasar a `VIVO` notifica a los seguidores del equipo;
  - el recordatorio sale una sola vez por partido;
  - sin token responde 403;
  - una suscripción con 410 se borra.
- [ ] Disparadores:
  - partido a `VIVO`, final (`JUG`/`WO`), programado o reprogramado;
  - inscripción aprobada o rechazada;
  - sanción creada para un jugador del dirigente;
  - nueva solicitud (al dueño);
  - `EN_REVISION` (al dueño y al staff);
  - plan que vence en 3 días (en el endpoint de tareas);
  - planilla forzada a un dispositivo (al vocal de ese dispositivo).
- [ ] Hacer commit.

### Tarea 8: Cámara y compartir

**Archivos:**
- Crear `core/static/core/camara.js`.
- Modificar las plantillas con input de foto (jugador, escudo, comprobante) y la
  del campeonato (botón compartir).

- [ ] Para inputs `data-foto="cuadrada|documento"`:
  - `accept="image/*"`; `capture` (`user` para el jugador, `environment` para el
    resto);
  - al elegir la foto: vista previa y, si es cuadrada, recorte central
    arrastrable;
  - compresión con canvas a un máximo de 1024 px en JPEG 0.82;
  - reemplazar el archivo con `DataTransfer`.
- [ ] Botón «Compartir» con `navigator.share({title, url})`. Si no está
  disponible, copia el enlace.
- [ ] Captura en 390 px. Hacer commit.

### Tarea 9: Cierre

- [ ] Correr la suite completa.
- [ ] Revisión visual con capturas.
- [ ] Hacer el commit final.
- [ ] Escribir las instrucciones de configuración para el usuario: claves VAPID,
  `TAREAS_TOKEN` y el secreto de GitHub.
