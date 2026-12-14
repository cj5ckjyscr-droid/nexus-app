# Web promocional, logos y ayuda por rol — Plan

> **For agentic workers:** REQUIRED SUB-SKILL: Use superpowers:subagent-driven-development (recommended) or superpowers:executing-plans to implement this plan task-by-task. Steps use checkbox (`- [ ]`) syntax for tracking.

**Goal:** Rediseñar el inicio público, añadir /instalar/ y /desarrollador/, poner el logo real en todo el sistema, ordenar los menús y cerrar la ayuda por rol.

**Architecture:** Plantillas Django nuevas que extienden `core/base.html`, una hoja `core/static/core/marca.css` compartida por las páginas públicas, imágenes de marca generadas con PIL desde `logo_sistema.png` y `logo_programador.png`, y filtros de rol en `views.centro_ayuda` / `views.guia_ayuda`.

**Tech Stack:** Django 6, Bootstrap 5 + Bootstrap Icons, PIL, playwright-core para capturas.

**Spec:** docs/superpowers/specs/2026-12-14-web-promocional-logos-ayuda-design.md

## Global Constraints
- Español en toda la interfaz. Diseño claro; paleta `#0E4A2E` / `#C9A24A` / `#16241C` / `#F4F7F3`.
- Sin los patrones prohibidos del spec (anti-objetivos).
- Debe verse bien a 390, 768 y 1366 px de ancho, sin superposiciones.
- La suite completa (`python3 manage.py test core`) queda verde.

## Review Focus
- Un dirigente que abre `/ayuda/?rol=ORG` o `/ayuda/crear-torneo/` no debe ver contenido del organizador.
- Un visitante sin cuenta solo ve guías y preguntas del público.
- El service worker cambia de versión al cambiar los íconos (lo cubre `_huella_estaticos`).
- `/instalar/` y `/desarrollador/` cargan sin sesión y funcionan offline solo si ya se visitaron (no se precargan).
- Canchas sin logo muestran el emblema de NEXUS, no un ícono genérico.

---

### Task 1: Imágenes de marca
**Files:** Create `scripts/generar_marca.py`; create `core/static/core/marca/{escudo.png,escudo-512.webp,emblema.png,desarrollador.webp}`; overwrite `core/static/core/iconos/*.png`.
- [ ] Script PIL: recorta el círculo del escudo (fondo gris → transparente), genera escudo 512 webp, emblema central (balón + N + copa) recortado en círculo, íconos 32/180/192/512 y maskable 512 sobre verde `#0E4A2E`, y logo del desarrollador recortado en círculo 512 webp.
- [ ] Ejecutar y revisar visualmente cada imagen.
- [ ] Commit.

### Task 2: Ayuda estricta por rol
**Files:** Modify `core/views.py` (`centro_ayuda`, `guia_ayuda`, `_rol_para_ayuda`), `core/ayuda.py` (guía `instalar-app` para todos los roles), `core/templates/core/ayuda.html`; Test `core/tests_ayuda_roles.py`.
- [ ] Tests (fallan primero): DIR con `?rol=ORG` recibe solo guías DIR; FAN anónimo no ve preguntas solo-ORG; DIR en `/ayuda/crear-torneo/` → 302 a `centro_ayuda`; superusuario puede ver `?rol=DIR`; `instalar-app` aparece para los 4 roles.
- [ ] Implementar: `rol_vista` = `mi_rol` salvo superusuario; preguntas sin fallback; `guia_ayuda` redirige si `mi_rol not in guia['roles']` y no es superusuario; selector de rol en la plantilla solo para superusuario.
- [ ] Tests verdes, commit.

### Task 3: Menús, marca en la barra y bloque "Ayuda para ti"
**Files:** Modify `core/templates/core/base.html`, `core/templates/core/dashboard.html`, `core/views.py` (`dashboard` añade `guias_rol`), login, sin_internet, `views_app.manifest` (colores).
- [ ] Ítems de menú en una línea; Panel SaaS con encabezados Negocio / Herramientas; menú de usuario con Instalar app y separador antes de Cerrar sesión; emblema como logo por defecto y fallback de canchas.
- [ ] Dashboard: bloque con 3 guías del rol y enlace a toda la ayuda.
- [ ] Test: dashboard de DIR contiene una guía DIR y ninguna solo-ORG. Commit.

### Task 4: Inicio público rediseñado
**Files:** Rewrite `core/templates/core/landing_principal.html`; create `core/static/core/marca.css`; adjust `core/templates/core/_vitrina.html` use or replace.
- [ ] Secciones en el orden del spec, con capturas reales de `core/static/core/vitrina/`.
- [ ] Test: `/` responde 200 y contiene enlaces a `instalar_app` y `desarrollador`.
- [ ] Capturas 390/768/1366 y corrección. Commit.

### Task 5: Página /instalar/
**Files:** Create `core/templates/core/instalar.html`, `core/static/core/instalar.js`; URL `instalar/` name `instalar_app`.
- [ ] Pestañas Android / iPhone / Computadora con dibujos de pasos, detección automática, botón directo vía `beforeinstallprompt`, beneficios.
- [ ] El ítem "Instalar app" del menú lleva a `/instalar/` cuando no hay instalación directa.
- [ ] Test 200 sin sesión. Capturas. Commit.

### Task 6: Página /desarrollador/
**Files:** Create `core/templates/core/desarrollador.html`; URL `desarrollador/` name `desarrollador`.
- [ ] Panel del logo oscuro, servicios, caso NEXUS con capturas, WhatsApp.
- [ ] Franja en el inicio y enlace en el pie. Test 200. Capturas. Commit.

### Task 7: Revisión final
- [ ] Suite completa, capturas finales de todo, auto-revisión, limpiar.
