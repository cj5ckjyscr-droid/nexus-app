# Web promocional, logos, guía de instalación, página del desarrollador y ayuda por rol

Aprobado por el usuario el 2026-12-14.

## Por qué
La página de inicio se ve amontonada y con recursos "de IA"; los logos son genéricos; no hay
una guía clara para instalar la app; el desarrollador quiere promocionarse para vender más
sistemas; y la ayuda muestra a un rol cosas de otro.

## Objetivos
1. Inicio público rediseñado (orden: portada → encuentra tu cancha → qué hace NEXUS →
   quién lo usa → instala la app → planes/contacto → franja del desarrollador).
2. Página `/instalar/` con pestañas Android / iPhone / Computadora (elige sola según el
   aparato), pasos con dibujos de celular que marcan dónde tocar, botón de instalar directo
   cuando el navegador lo permita, y qué se gana al instalar.
3. Página `/desarrollador/` de Deyvi Rivera: logo sobre panel oscuro (su identidad), resto
   claro; quién es, servicios (sistemas a medida, páginas web, apps instalables, sistemas
   deportivos), NEXUS como caso real con capturas, contacto por WhatsApp.
4. Logo del sistema en todas partes: escudo completo (portada, login, pie, sin internet);
   emblema central (ícono de app, favicon, barra superior, fallback de canchas sin logo).
5. Menús en una línea; Panel SaaS agrupado en Negocio / Herramientas; menú de usuario con
   Inicio global, Activar avisos, Instalar app, Ayuda, Soporte y Cerrar sesión aparte.
6. Ayuda estricta por rol: cada rol solo ve sus guías y preguntas (sin fallback a todas);
   `?rol=` solo vale para el superusuario; una guía de otro rol redirige a la ayuda propia;
   bloque "Ayuda para ti" en el inicio de cada rol; guía de instalar la app para todos.

## No objetivos / anti-objetivos
- No tocar lógica de torneos, vocalía ni finanzas.
- Nada de: mayúsculas condensadas en titulares, palabra en otro color, numeración 01/02
  falsa, cinta en movimiento, aparecer-al-bajar en cada sección, "→" en botones, tarjetas
  idénticas, fondo oscuro con neón (salvo el panel del logo del desarrollador).

## Decisiones
- Paleta: verde cancha `#0E4A2E`, dorado `#C9A24A`, tinta `#16241C`, fondo `#F4F7F3`, blanco.
- Los pasos de instalación son dibujos HTML/CSS (el usuario eligió dibujos, no fotos).
- Promoción del desarrollador: página propia + franja al final del inicio.
- WhatsApp de contacto existente: 0987 408 528 (wa.me/593987408528).
