# App instalable (Etapa 1) y vocalía sin internet

## Intención y el porqué

NEXUS SPORTOPS es hoy una web Django que arma cada pantalla en el servidor.
El dueño quiere tres cosas:

- **Una app en el celular, Android y iPhone, sin pasar todavía por las tiendas.**
  Tiene que sentirse como una app de verdad: notificaciones, cámara y funciones
  del teléfono.
- **Que el vocal pueda seguir llevando el partido aunque se caiga la señal en la
  cancha.** Lo anotado se sube solo al volver la señal.
- **Que nunca existan datos duplicados ni fugas de información**, en ningún
  punto, con o sin internet.

Si algo falla, el super administrador, en modo soporte, debe poder ver qué pasó
y resolverlo.

La web sigue funcionando igual: la app instalada es la misma web, con el mismo
servidor y el mismo código.

## Objetivos

1. **App instalable (PWA)** en Android y iPhone, con:
   - un botón «Instalar app». En Android abre el aviso nativo de instalación.
     En iPhone muestra con dibujos los pasos de Safari (Compartir → Agregar a
     pantalla de inicio).
2. **Sin internet se puede, para todos los roles:**
   - ver las estadísticas de los campeonatos, como estaban la última vez que hubo
     señal: posiciones, fixture, llaves y goleadores. Se ve un aviso
     «Actualizado hace X»;
   - usar la vocalía de un partido cuya planilla ya tenía tomada ese dispositivo.

   Todo lo demás muestra «Necesitas internet para esto» y no deja guardar nada.
3. **La vocalía se rehace** para que funcione dentro del teléfono, con o sin
   señal. Debe verse igual o mejor que hoy en el celular.
4. **Una planilla por dispositivo.** Un partido se lleva desde un solo
   dispositivo a la vez; los demás miran en vivo.
5. **Cero duplicados en todo el sistema.** Cada envío lleva un código único y la
   base de datos rechaza los repetidos. Aplica a la vocalía y también a abonos,
   pagos, inscripciones y a todo formulario que cree registros.
6. **Notificaciones push** (web push, gratis), según lo que cada persona siga.
7. **Cámara** para la foto de jugador, el escudo y el comprobante de pago. Recorte
   cuadrado y compresión antes de subir.
8. **Funciones del teléfono en la vocalía:**
   - la pantalla no se apaga durante el partido (Wake Lock);
   - vibración al registrar un gol o una tarjeta;
   - compartir la tabla o un resultado con el menú nativo del teléfono.
9. **Bitácora de planillas para soporte.** El super administrador, en modo
   soporte, ve los problemas de sincronización y los resuelve. Se guarda solo lo
   necesario.

## Fuera de esta etapa

- Publicar en Google Play o en la App Store (Etapa 2: Capacitor/TWA).
- App nativa (Flutter o React Native).
- Límite de sesiones por cuenta. No hace falta para la vocalía, porque el control
  es por partido.
- Cronómetro del partido. Hoy no existe: el minuto se escribe a mano, o queda en
  0. Si algún día se agrega, deberá guardar la hora de inicio de cada tiempo y no
  un contador.

## Lo que no puede pasar (antiobjetivos)

- Un gol, una tarjeta, un abono o un pago guardado dos veces, por reintentos,
  doble toque o una subida que se cortó.
- Dos dispositivos anotando en el mismo partido al mismo tiempo.
- Cambios de un dispositivo al que le quitaron la planilla aplicándose solos.
- Datos sensibles en el teléfono: cédulas, teléfonos, finanzas o pagos.
- Que la planilla de un vocal sin señal venza por tiempo y otro la tome.
- Que la bitácora crezca sin control o guarde copias de lo que ya está en
  `DetallePartido` y `EdicionPartido`.

## Cómo es hoy (lo que se toca)

- **`gestionar_vocalia`** (`core/views.py`, alrededor de la línea 1918) y su
  plantilla `gestionar_vocalia.html` (unas 950 líneas). Son formularios POST que
  recargan la página. Las acciones son:
  - en el POST de la vista: `cobrar_deuda`, `declarar_wo`, `guardar_informe`
    (informe, firmas base64, penales, finalizar o «guardar y volver") y
    `nueva_multa`;
  - las incidencias van por `registrar_incidencia` (alrededor de la línea 2115).
- **Reglas de negocio que hoy viven en `registrar_incidencia`, dentro de un
  `select_for_update` del partido:**
  - el jugador debe tener `ASIS` (estar en cancha) antes de cualquier incidencia;
  - la segunda `TA` borra la primera y crea `DA` (roja por acumulación);
  - un `GOL` suma al marcador del equipo del jugador;
  - máximo 2 `STAR` por partido;
  - el primer evento pasa el partido de `PROG` a `VIVO`;
  - `partido_bloqueado()` impide editar un acta cerrada;
  - cada acción deja un texto en `EdicionPartido`.
- **La vocalía del relámpago** es aparte: `views_relampago.vocalia_relampago`,
  con un marcador simplificado.
- **Base JS en `base.html`:** `enviarSinHistorial`, `data-enviando` contra el
  doble envío y la cabecera `X-Nexus-Envio`.
- **Bitácoras:** `RegistroCambio` y `MovimientoFinanciero` se limpian a los
  `DIAS_RETENCION_TRAZABILIDAD = 20` días con `limpiar_trazabilidad_vieja`.
- **Modo soporte:** `complejo_en_soporte(user)` dice qué cancha atiende el
  superusuario.
- **Notificaciones:** hoy solo correo (`send_mail`) y enlaces de WhatsApp.
- **Infraestructura:** PostgreSQL en Supabase (gratis), fotos en Cloudinary y
  hosting gratis que se duerme.

## Enfoques considerados

- **A, elegido:** rehacer solo la vocalía como pantalla que vive en el
  dispositivo. Guarda sus datos en IndexedDB y habla con el servidor por una API
  JSON con códigos únicos. El resto sigue siendo la web Django de hoy, más la
  capa PWA.
  - Ventaja: el marcador se actualiza al instante aunque no haya señal y el
    control de duplicados es total.
  - Costo: rehacer la pantalla más grande.
- **B, descartado:** guardar las páginas como están y reenviar los formularios
  después (Background Sync de formularios). Se descartó por tres motivos:
  - sin señal la pantalla no cambia;
  - los tokens CSRF caducan;
  - es justo donde nacen los duplicados.
- **C, descartado para esta etapa:** app nativa. Costaría meses y no resuelve
  nada que A no resuelva.

El dueño eligió A.

## Diseño

### 1. Capa PWA

- **`manifest.webmanifest`**: nombre, íconos de 192, 512 y maskable, colores y
  `display: standalone`.
- **Service worker en la raíz** (`/sw.js`, servido por una vista Django para
  tener alcance `/`). Cachea:
  - **el armazón de la app:** CSS y JS estáticos y fuentes;
  - **las páginas públicas de estadísticas** (campeonato, tabla de posiciones,
    goleadores, llaves). Estrategia «red primero; si falla, la última copia»,
    con la fecha de esa copia;
  - **la pantalla de vocalía** (su HTML base y su JS), para abrirla sin red.
- **Cualquier otra página sin red** muestra una pantalla propia: «Necesitas
  internet para esto», con un enlace a lo que sí funciona sin señal.
- **Los POST nunca se cachean ni se reintentan desde el service worker**, excepto
  la cola de la vocalía (sección 3).
- **Almacenamiento persistente:** se pide `navigator.storage.persist()` al entrar
  a la vocalía.
- **Al cerrar sesión** se borran las cachés e IndexedDB. Si hay cambios de
  planilla sin subir, se bloquea el cierre con un aviso hasta que se suban.

### 2. Planilla por dispositivo

**Modelo nuevo `PlanillaPartido`** (uno por partido). Guarda:
- el partido;
- `dispositivo_id`: un UUID generado una vez por navegador y guardado en
  IndexedDB y en una cookie;
- el usuario y una etiqueta legible del dispositivo, por ejemplo «Celular
  Android, Chrome»;
- `tomada_en`;
- `ultimo_latido`;
- `pendientes_reportados`;
- `version`: un entero que sube en cada traspaso.

**Reglas:**

| Situación | Qué pasa |
|---|---|
| Se abre la vocalía con red y nadie tiene la planilla | Se toma automáticamente. |
| Otro dispositivo la tiene | Modo «solo mirar», con actualización periódica, y el aviso «La lleva X desde Y». |
| El dueño de la planilla toca «Soltar planilla» | Solo funciona con red y con 0 pendientes. |
| «Traer aquí» | Inmediato solo si el dispositivo que la tiene envió un latido hace menos de 60 s y reportó 0 pendientes. El viejo pasa a «solo mirar» en su próximo latido. |
| El dispositivo que la tiene no responde | Solo el dueño o el staff de la cancha (`ORG`), o el superusuario en modo soporte, pueden **forzar el traspaso**. Sube `version`. |

- **La planilla no vence por tiempo.**
- **Latido:** cada 20 s mientras hay red, con el número de pendientes.
- Todo envío de eventos lleva `dispositivo_id` y `version`. Si no coinciden con
  la planilla vigente, los eventos **no se aplican**: van a revisión (sección 4).
- **Al cerrar el acta,** la planilla se libera.

### 3. La vocalía nueva

**Datos que baja al tomar la planilla** (JSON):
- partido, equipos y marcador;
- jugadores con id, nombres, dorsal y si está habilitado o sancionado (sin
  cédula ni teléfono);
- los eventos actuales del partido;
- las reglas que necesita mostrar (máximo de figuras).

Se guarda en IndexedDB.

**Cada acción** (ingresar a cancha, gol, amarilla, roja, figura, quitar
cualquiera de ellas, penales, informe, firmas, finalizar):
1. se guarda primero en IndexedDB como evento con su `codigo` (UUID v4) y la hora
   del dispositivo;
2. se aplica al estado local para que el marcador cambie al instante, con las
   mismas reglas del servidor: ASIS previo, segunda amarilla = DA, máximo 2
   figuras;
3. entra a la cola de subida.

**Subida:**
- Lotes en orden por `POST /api/vocalia/<partido>/eventos`.
- El servidor procesa cada evento dentro de `select_for_update` del partido,
  **reaplicando las reglas reales**.
- **Respuesta por evento:** `aplicado`, `ya_estaba` (código repetido) o
  `rechazado` (con el motivo).
- Lo rechazado se muestra al vocal («La 3ª figura no se guardó: máximo 2») y queda
  en la bitácora.
- Al terminar, el teléfono recibe el estado oficial y reemplaza el local.

**Cuándo se intenta subir:**
- al volver la red;
- al abrir la app;
- cada pocos segundos mientras hay red;
- en Android, también con Background Sync aunque la app esté cerrada. En iPhone
  se sube al reabrir la app.

**Lo que exige red** (en la nueva pantalla aparece deshabilitado sin señal):
- cobrar deudas y registrar multas, porque son dinero;
- declarar W.O.

**Finalizar sin red se permite:** el acta queda «cerrada en el teléfono, por
subir». Se cierra de verdad en el servidor al sincronizar. Al cerrar se aplican
sanciones y tabla.

**Indicadores siempre visibles:**
- «Sin conexión»;
- «N cambios por subir»;
- «Todo guardado».

**Funciones del teléfono:**
- Wake Lock mientras la vocalía está abierta;
- `navigator.vibrate` corto en gol o tarjeta.

**Relámpago:** `vocalia_relampago` usa el mismo motor de eventos, planilla y
cola. Solo cambia la pantalla, que sigue siendo el marcador simplificado actual.

**El servidor sigue siendo la fuente de verdad:**
- `DetallePartido`, el marcador del `Partido` y `EdicionPartido` se escriben
  igual que hoy.
- La lógica de `registrar_incidencia` y del POST de `gestionar_vocalia` se mueve a
  funciones de servicio (`core/services/vocalia.py`) que usan la API nueva y, si
  conviene, las vistas viejas mientras se reemplazan.

### 4. Cero duplicados en todo el sistema

**Modelo nuevo `EnvioProcesado`:**
- `codigo` UUID, único;
- usuario, ruta, fecha;
- resultado: la respuesta resumida o la URL de redirección.

**Vocalía:**
- cada evento lleva `codigo`;
- el procesamiento y el registro del código van en la misma transacción;
- **unicidad en la base**: no se depende solo de un chequeo en Python.

**Resto del sistema:**
- Un middleware o decorador lee el campo oculto `_envio` (UUID). El JS de
  `base.html` se lo agrega a todo form POST al cargar la página, y uno nuevo cada
  vez que se recarga.
- Si el código ya fue procesado, devuelve el mismo resultado (el mismo redirect)
  sin ejecutar la vista otra vez.
- **Se aplica obligatoriamente** a las vistas que crean registros o mueven dinero:
  - abonos y cobros de sanciones;
  - pagos y pagos SaaS;
  - multas;
  - inscripciones y solicitudes;
  - fichaje de jugadores;
  - creación de equipos, torneos y partidos.
- Los formularios sin `_envio` siguen funcionando como hoy, para no romper nada.
- `EnvioProcesado` se limpia a los 2 días: un reintento nunca llega más tarde.

### 5. Bitácora de planillas para soporte

**Modelo nuevo `BitacoraPlanilla`.** Registra **solo hechos de la planilla**, no
cada gol, porque eso ya vive en `DetallePartido` y `EdicionPartido`:

| Tipo | Qué guarda |
|---|---|
| `TOMADA`, `SOLTADA`, `TRAIDA`, `FORZADA` | Quién, qué dispositivo y quién forzó. |
| `SINCRONIZADO` | Solo si el lote venía de un tiempo sin red de más de 1 minuto: cuántos eventos, cuánto tiempo sin red y cuántos `ya_estaba`. Las subidas normales no se registran. |
| `RECHAZADO` | Evento, motivo y lo mínimo para entenderlo. |
| `EN_REVISION` | Eventos que llegaron de un dispositivo sin la planilla vigente. Guarda su contenido completo, porque se necesita para decidir. |
| `RESUELTO` | Quién y qué decidió: aplicar todo, aplicar algunos o descartar. |

**Retención:**
- se borra a los `DIAS_RETENCION_TRAZABILIDAD` días, reutilizando
  `limpiar_trazabilidad_vieja`;
- **excepto** las entradas `EN_REVISION` sin resolver, que no se borran nunca.

**Pantalla para el super administrador en modo soporte**, dentro de la cancha
atendida:
- lista de partidos con problemas: pendientes de revisión primero, luego
  rechazos recientes. Un filtro muestra todo;
- por partido: la línea de tiempo de la planilla, el dispositivo actual con su
  último latido, y los botones «Forzar traspaso» y «Revisar cambios»;
- «Revisar cambios» muestra cada evento en revisión con el marcador que quedaría.
  Se aplica uno por uno o todos; los aplicados pasan por las mismas reglas y la
  misma protección de duplicados.

**El dueño y el staff de la cancha** ven esa misma pantalla, limitada a su cancha.
Ahí reciben el aviso «Hay cambios por revisar».

### 6. Notificaciones push

**Modelos nuevos:**
- `SuscripcionPush`: endpoint, claves, usuario o anónimo, dispositivo, fecha. Se
  borra sola si el servicio push responde 404 o 410;
- `Seguimiento`: quién sigue qué equipo o campeonato.

**Técnica:** claves VAPID en variables de entorno. Envío con `pywebpush`.

**Avisos:**

| Para quién | Qué |
|---|---|
| Seguidores de un equipo o campeonato | Empezó un partido (pasa a `VIVO`), resultado final y partido programado o reprogramado. |
| Seguidores, 1 hora antes del partido | Recordatorio «Tu partido empieza en 1 hora». |
| Dirigente | Inscripción aprobada o rechazada; un jugador suyo recibió una sanción; tiene una multa pendiente. |
| Dueño y staff | Nueva solicitud de inscripción; hay cambios por revisar en una planilla; su plan vence en 3 días. |
| Vocal | Le asignaron la planilla de un partido. Aplica cuando el dueño la traspasa a su dispositivo. |

**Dónde se envían:**
- **Los avisos por evento** salen al momento, tras el commit
  (`transaction.on_commit`), para no avisar algo que luego se revirtió.
- **El recordatorio** necesita un reloj: el endpoint protegido
  `/tareas/recordatorios` (con un token en variable de entorno) envía los
  recordatorios de los partidos que empiezan dentro de 55 a 65 minutos.
  - Marca cada partido como avisado, para no repetir.
  - Lo despierta un workflow programado de GitHub Actions cada 10 minutos, que es
    gratis. Eso también despierta al servidor dormido.

**Permiso:** se pide solo cuando la persona toca «Seguir» o «Avisarme», nunca al
entrar. En iPhone se pide solo con la app instalada; si no, se explica que debe
instalarla primero.

### 7. Cámara

- En foto de jugador, escudo y comprobante:
  - `<input type="file" accept="image/*" capture>`, con la cámara frontal o
    trasera según el caso;
  - recorte cuadrado en el teléfono para foto y escudo;
  - compresión a unos 1024 px en JPEG o WebP antes de subir.
- Mientras se sube se muestra el avance. Si no hay red, la acción se bloquea con
  el aviso estándar: estas pantallas exigen red.
- El servidor sigue validando el tipo y el tamaño, como hoy.

### 8. Diseño visual

- Mismo lenguaje que el resto del sistema: claro, verde césped y Barlow Condensed
  para números y títulos. Pensado primero para el celular.
- Nada de lo vetado en el CLAUDE.md del dueño.
- Botones de acción de la vocalía de al menos 44 px.
- El estado de conexión siempre visible y discreto.
- Se revisa con capturas en 390 px y en PC antes de darlo por terminado.

## Decisiones que quedan a quien construye

- Organización del JS, siempre sin herramientas de compilación, igual que hoy.
  Usar o no Workbox desde un archivo estático es su decisión.
- Formato exacto de la API JSON y de los eventos.
- Íconos de la PWA (derivados del logo actual).
- Intervalos finos (latido, reintentos), dentro de lo indicado.
- Orden de las etapas del plan. Sugerido:
  1. cero duplicados en el servidor;
  2. PWA y caché de estadísticas;
  3. planilla y vocalía nueva;
  4. bitácora y soporte;
  5. push y recordatorio;
  6. cámara.

## Pruebas

- Pruebas Django para:
  - unicidad del código (el mismo lote enviado dos veces no cambia nada);
  - reglas reaplicadas en el servidor (ASIS, DA, figuras, acta cerrada);
  - planilla: tomar, soltar, traer con latido viejo o reciente, forzar,
    `version` vencida va a revisión;
  - retención de la bitácora, que no borra lo que está en revisión;
  - `_envio` en abonos y pagos;
  - el endpoint de recordatorios, que no repite avisos.
- Pruebas con Playwright en modo sin red:
  - anotar, cerrar la página, reabrir sin red, ver el estado, volver la red y
    comprobar que se sube sin duplicados;
  - dos navegadores sobre el mismo partido.
- La suite completa en verde antes de cada commit.
