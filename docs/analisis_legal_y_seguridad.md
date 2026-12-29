# NEXUS SPORTOPS: análisis legal de datos personales y seguridad

Fecha: 28/12/2026. Revisión técnica hecha sobre el código del sistema. **No es asesoría
legal**: sirve para ordenar el tema y llevarlo a un abogado especializado en protección
de datos en Ecuador, que debe confirmarlo antes de dar algo por cumplido.

## 1. Qué ley aplica

- **Ley Orgánica de Protección de Datos Personales (LOPDP)**, Registro Oficial Suplemento
  459 del 26 de mayo de 2021, y su **Reglamento General** (2023).
- La autoridad es la **Superintendencia de Protección de Datos Personales (SPDP)**, que
  puede sancionar (art. 72 y siguientes de la LOPDP) y recibe los reclamos de los titulares.

## 2. Qué datos maneja NEXUS y qué papel tiene cada uno

| Datos | Ejemplos | Quién es el responsable | Papel de NEXUS |
|---|---|---|---|
| Cuentas | nombres, cédula (usuario), correo, celular, contraseña cifrada | NEXUS SPORTOPS | Responsable |
| Jugadores | nombres, documento, **foto**, dorsal, goles, tarjetas, sanciones | La cancha que organiza | **Encargado** (trata por cuenta de la cancha) |
| Dirigentes y capitanes | celular del equipo, deudas y abonos, **firmas en el acta** | La cancha | Encargado |
| Técnicos | IP, fecha de acceso, suscripción a avisos | NEXUS SPORTOPS | Responsable |

Puntos de cuidado:

- **Menores de edad.** Muchos campeonatos barriales tienen jugadores menores. Los datos de
  niñas, niños y adolescentes son **categoría especial** en el Reglamento. Menores de
  **15 años**: autoriza su representante legal. Desde los **15 años**: puede autorizar el
  propio adolescente. Nunca puede ir contra el interés superior del menor.
- **Fotos.** Una foto es un dato personal. No es dato biométrico mientras no se procese para
  identificar a la persona de forma automática (NEXUS no lo hace). Si algún día se agrega
  reconocimiento facial, pasa a ser dato sensible y necesita consentimiento expreso.
- **Firmas** en el acta del partido: son datos personales de los capitanes. Se usan solo
  para validar el acta.
- **Transferencia internacional.** Los servidores de Render, Supabase, Cloudinary, Google y
  Brevo están fuera de Ecuador. Debe informarse (ya está en la política) y conviene que el
  abogado confirme que estos proveedores dan garantías suficientes según la LOPDP.

## 3. Qué faltaba y qué quedó hecho en el sistema

| Requisito | Antes | Ahora |
|---|---|---|
| Política de privacidad pública | No existía | `/privacidad/`, enlazada en el pie de todas las páginas |
| Términos de uso (incluye el encargo de tratamiento con cada cancha) | No existían | `/terminos/` |
| Consentimiento informado al registrarse | Solo «certifico que los datos me pertenecen» | Casilla obligatoria de aceptación y **prueba guardada** (versión, fecha, IP, medio) en `ConsentimientoDatos` |
| Consentimiento con Google | Ninguno | Aviso junto al botón y registro al crear la cuenta |
| Cuentas que ya existían | Sin consentimiento | Al entrar se les pide aceptar una vez por versión (`/aceptar-politica/`) |
| Autorización de datos del jugador | Ninguna | Casilla obligatoria al fichar y registro de **quién declaró y cuándo** |
| Derecho de acceso y portabilidad | No había forma | `/mis-datos/`: descarga de la cuenta, los equipos y las autorizaciones en un archivo JSON. Las fichas de jugador se entregan por solicitud, después de que la cancha confirma la identidad: la cédula de una cuenta no está verificada |
| Derechos de rectificación, eliminación y oposición | No había forma | Solicitud desde `/mis-datos/`, que queda registrada y avisa por correo; plazo de 15 días |
| Datos públicos | Nombres y goles en tablas públicas, sin cédulas ni fotos | Igual, y declarado en la política |

## 4. Lo que el sistema no puede resolver solo (tareas para ti)

1. **Revisión por un abogado** de `/privacidad/` y `/terminos/` antes de darlas por finales.
2. **Datos del responsable**: completar en Render las variables `NEXUS_RESPONSABLE`,
   `NEXUS_RUC`, `NEXUS_DIRECCION` y `CORREO_PRIVACIDAD` (correo para temas de datos).
3. **Hoja de autorización en papel** para los campeonatos con menores: que la cancha o el
   dirigente la haga firmar al representante y la guarde. El sistema registra la
   declaración, pero la firma del representante la tiene la cancha.
4. **Registro ante la SPDP**: confirmar con el abogado si NEXUS debe inscribirse en el
   registro de la Superintendencia y si necesita **delegado de protección de datos**
   (puede ser obligatorio cuando se tratan a gran escala datos de categorías especiales,
   como los de menores).
5. **Plan ante una filtración**: la ley obliga a notificar a la SPDP en un plazo corto
   (5 días según el art. 43; confirmar si son hábiles) y avisar a los afectados. Tener
   anotado a quién se avisa y cómo.
6. **Atender las solicitudes** que lleguen a `/mis-datos/` dentro de los 15 días.

## 5. Seguridad: lo que se encontró y lo que se corrigió

| Riesgo | Antes | Ahora |
|---|---|---|
| Admin de Django en `/admin/` (lo primero que prueban los bots) | Abierto en `/admin/` | En producción solo existe en la ruta secreta de `DJANGO_ADMIN_URL`; si no se define, no hay admin |
| `ALLOWED_HOSTS = ['*']` (permite envenenar los enlaces de «olvidé mi contraseña») | Cualquier dominio | Solo los dominios de `ALLOWED_HOSTS` (por defecto `.onrender.com`) |
| `DEBUG` encendido si faltaba la variable (mostraría código y configuración) | Encendido por defecto | Apagado siempre en Render |
| `SECRET_KEY` con valor de desarrollo escrito en el código | Clave pública | En producción solo por variable; si falta, una temporal aleatoria |
| Token de la tarea diaria escrito en el código (`NEXUS_SECRETO_2026`) | Cualquiera podía suspender canchas morosas y enviar correos | Sin variable, el endpoint queda cerrado |
| Fuerza bruta contra contraseñas | Sin límite | 8 fallos por usuario o 30 por IP en 15 minutos, y el ingreso se pausa |
| Registro masivo de cuentas | Sin límite | 5 cuentas por IP por hora, 120 en total por hora, campo trampa para bots y tiempo mínimo de llenado |
| Correos de «olvidé mi contraseña» sin límite | Sin límite | 5 por IP por hora |
| Scraping o ataques a puro pedido | Sin límite | 300 páginas cada 5 minutos por IP sin sesión (1200 con sesión) y luego «espera» (429) |
| Búsqueda de cédulas en serie (nombres y fotos) | Sin límite | 60 búsquedas cada 10 minutos por usuario |
| Indexación de pantallas privadas y bots de IA | Sin `robots.txt` | `robots.txt` cierra lo privado y a los bots de entrenamiento de IA; las páginas con sesión llevan `noindex` |
| Cabeceras de seguridad | Parciales | `X-Frame-Options: DENY`, `nosniff`, `Referrer-Policy`, `Permissions-Policy`, cookies `HttpOnly` y `SameSite`, sesión de 14 días |

### Sobre «que no aparezcan los nombres de los HTML»

Las direcciones de NEXUS no muestran nombres de archivos `.html`. Django arma las rutas
(`/dashboard/`, `/jugadores/`), y los nombres de las plantillas solo aparecían en las
pantallas de error con `DEBUG` encendido, que ya quedó apagado en producción. Esconder
las rutas no protege por sí solo. Lo que protege es que cada ruta pida sesión y permisos,
y eso ya se cumple: cada cancha ve solo lo suyo.

### Límites honestos

- Las **páginas públicas** (tablas y goleadores) cualquiera puede verlas a mano. Los límites
  frenan el copiado automático masivo, no impiden mirarlas.
- La **idea del producto** no se protege escondiendo pantallas, sino con los términos de uso
  (ya prohíben copiar el sistema) y, si quieres, con el **registro de la marca NEXUS
  SPORTOPS en el SENADI** y del software como obra.
- Para ataques grandes de denegación de servicio, el freno real va **delante** del servidor:
  Cloudflare (tiene plan gratuito) con su protección contra bots. Lo recomiendo.
- Los límites usan memoria del proceso. Con un solo proceso de gunicorn funcionan bien. Si se
  agregan más procesos o servidores, conviene pasar a Redis.

## 6. Variables nuevas para Render

| Variable | Para qué | Ejemplo |
|---|---|---|
| `SECRET_KEY` | Clave secreta (si no existe ya) | una cadena larga aleatoria |
| `ALLOWED_HOSTS` | Dominios permitidos | `nexus-app.onrender.com,midominio.com` |
| `DJANGO_ADMIN_URL` | Ruta secreta del admin de Django (opcional) | `gestion-k39x7` |
| `CRON_SECRET_TOKEN` | Token de la tarea diaria (si se usa) | una cadena larga aleatoria |
| `NEXUS_RESPONSABLE`, `NEXUS_RUC`, `NEXUS_DIRECCION`, `CORREO_PRIVACIDAD` | Datos del responsable en las páginas legales | — |
| `NEXUS_CONFIAR_CLOUDFLARE` | Poner `1` solo si se coloca Cloudflare delante; así los límites leen la IP real del visitante | `1` |
| `NEXUS_PROXIES_CONFIABLES` | Proxies delante del servidor (en Render ya vale 1 por defecto) | `1` |

## Fuentes

- LOPDP, texto publicado por el Gobierno del Ecuador:
  https://www.gob.ec/sites/default/files/regulations/2025-01/01%20Ley%20Org%C3%A1nica%20de%20Protecci%C3%B3n%20de%20Datos%20Personales.pdf
- Reglamento General de la LOPDP (SPDP):
  https://www.spdp.gob.ec/docs/normativa/lopdp/reglamento-general-de-la-ley-organica-de-proteccion-de-datos-personales/
- Reglamento General (texto en gob.ec):
  https://www.gob.ec/sites/default/files/regulations/2025-01/02%20Reglamento%20General%20a%20la%20Ley%20Org%C3%A1nica%20de%20Protecci%C3%B3n%20de%20Datos%20Personales_0.pdf
- Sobre la notificación de vulneraciones (fuente no oficial, confirmar en el Registro
  Oficial): https://www.piranirisk.com/es/hub-regulatorio/notificacion-vulneracion-datos-personales-ecuador-spdp
