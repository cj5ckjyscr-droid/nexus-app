from django.contrib import admin
from django.urls import path, include
from core import views, views_acceso, views_cobros, views_api_vocalia, views_app, views_marca, views_planillas, views_privacidad, views_push, views_relampago
from django.contrib.auth import views as auth_views
from django.conf import settings
from django.conf.urls.static import static

urlpatterns = [

    # 1. LANDING SAAS Y LOGIN
    path('', views.landing_principal, name='landing_principal'),
    path('sw.js', views_app.service_worker, name='service_worker'),
    path('manifest.webmanifest', views_app.manifest, name='manifest'),
    path('sin-internet/', views_app.sin_internet, name='sin_internet'),
    path('app/inicio/', views_app.inicio_app, name='inicio_app'),
    path('instalar/', views_marca.instalar_app, name='instalar_app'),
    path('desarrollador/', views_marca.desarrollador, name='desarrollador'),
    path('login/', views_acceso.LoginProtegido.as_view(), name='login'),
    path('logout/', auth_views.LogoutView.as_view(next_page='login'), name='logout'),
    path('registro/', views.registro_publico, name='registro_publico'),
    path('privacidad/', views_privacidad.politica_privacidad, name='politica_privacidad'),
    path('terminos/', views_privacidad.terminos_uso, name='terminos_uso'),
    path('aceptar-politica/', views_privacidad.aceptar_politica, name='aceptar_politica'),
    path('mis-datos/', views_privacidad.mis_datos, name='mis_datos'),
    path('mis-datos/descargar/', views_privacidad.descargar_mis_datos, name='descargar_mis_datos'),
    path('robots.txt', views_privacidad.robots_txt, name='robots_txt'),
    path('auth/google/callback/', views.google_login_callback, name='google_login_callback'),
    path('nexus-admin/planes/', views.gestionar_planes_saas, name='gestionar_planes_saas'),
    path('nexus-admin/planes/<int:plan_id>/editar/', views.editar_plan_saas, name='editar_plan_saas'),
    path('nexus-admin/planes/<int:plan_id>/visibilidad/', views.alternar_visibilidad_plan, name='alternar_visibilidad_plan'),
    path('nexus-admin/planes/<int:plan_id>/eliminar/', views.eliminar_plan_saas, name='eliminar_plan_saas'),
    
    # 2. PORTAL MULTI-TENANT (PÚBLICO POR CANCHA)
    # Por ahora lo dejamos simple, luego se puede expandir
    path('cancha/<slug:slug_complejo>/', views.portal_complejo, name='portal_complejo'),

    # 3. RUTAS DEL SISTEMA PRIVADO (DASHBOARD)
    path('dashboard/', views.dashboard, name='dashboard'),
    
    # Torneos y Equipos
    path('torneos/', views.gestionar_torneos, name='gestionar_torneos'),
    path('torneos/editar/<int:torneo_id>/', views.editar_torneo, name='editar_torneo'),
    path('torneos/eliminar/<int:torneo_id>/', views.eliminar_torneo, name='eliminar_torneo'),
    path('torneos/estado/<int:torneo_id>/', views.cambiar_estado_torneo, name='cambiar_estado_torneo'),
    path('relampago/<int:torneo_id>/equipos/', views_relampago.equipos_relampago, name='equipos_relampago'),
    path('relampago/equipo/<int:equipo_id>/eliminar/', views_relampago.eliminar_equipo_relampago, name='eliminar_equipo_relampago'),
    path('relampago/partido/<int:partido_id>/', views_relampago.vocalia_relampago, name='vocalia_relampago'),
    
    path('categorias/', views.gestionar_categorias, name='gestionar_categorias'),
    path('categorias/editar/<int:categoria_id>/', views.editar_categoria, name='editar_categoria'),
    path('categorias/eliminar/<int:categoria_id>/', views.eliminar_categoria, name='eliminar_categoria'),

    path('equipos/', views.gestionar_equipos, name='gestionar_equipos'),
    path('equipos/editar/<int:equipo_id>/', views.editar_equipo, name='editar_equipo'),
    path('equipos/eliminar/<int:equipo_id>/', views.eliminar_equipo, name='eliminar_equipo'),
    path('sancionar_equipo/<int:equipo_id>/', views.sancionar_equipo, name='sancionar_equipo'),
    path('asignar_cupos/<int:equipo_id>/', views.asignar_cupos, name='asignar_cupos'),
    
    # Jugadores y Carnets
    path('jugadores/', views.gestionar_jugadores, name='gestionar_jugadores'),
    path('jugadores/editar/<int:jugador_id>/', views.editar_jugador, name='editar_jugador'),
    path('jugadores/eliminar/<int:jugador_id>/', views.eliminar_jugador, name='eliminar_jugador'),
    path('imprimir-carnets/<int:equipo_id>/', views.imprimir_carnets, name='imprimir_carnets'),
    path('api/buscar_jugador/<str:cedula>/', views.buscar_jugador_api, name='buscar_jugador_api'),
    path('traspasar_jugador/<int:jugador_id>/', views.traspasar_jugador, name='traspasar_jugador'),
    path('jugadores/suspender/<int:jugador_id>/', views.suspender_jugador, name='suspender_jugador'),
    path('torneo/<int:torneo_id>/suspender-cuota/', views.suspender_por_cuota, name='suspender_por_cuota'),
    path('torneo/<int:torneo_id>/revertir-cuota/', views.revertir_cuota, name='revertir_cuota'),

    # Calendario y Vocalía
    path('programar/', views.programar_partidos, name='programar_partidos'),
    path('torneo/<int:torneo_id>/cambiar-formato/', views.cambiar_formato_fase1, name='cambiar_formato_fase1'),
    path('partido/editar/<int:partido_id>/', views.editar_partido, name='editar_partido'),
    path('partido/eliminar/<int:partido_id>/', views.eliminar_partido, name='eliminar_partido'),
    path('partido/reiniciar/<int:partido_id>/', views.reiniciar_partido, name='reiniciar_partido'),
    path('partido/resultado/<int:partido_id>/', views.registrar_resultado, name='registrar_resultado'),
    
    path('vocalia/app/', views.vocalia_app, name='vocalia_app'),
    path('vocalia/<int:partido_id>/', views.gestionar_vocalia, name='gestionar_vocalia'),
    path('push/clave', views_push.clave, name='push_clave'),
    path('push/suscribir', views_push.suscribir, name='push_suscribir'),
    path('push/seguir', views_push.seguir, name='push_seguir'),
    path('push/siguiendo', views_push.estado_seguimiento, name='push_siguiendo'),
    path('tareas/recordatorios', views_push.tareas_recordatorios, name='tareas_recordatorios'),
    path('planillas/', views_planillas.planillas_cancha, name='planillas_cancha'),
    path('planillas/revision/<int:bitacora_id>/', views_planillas.resolver_revision, name='resolver_revision'),
    path('planillas/liberar/<int:partido_id>/', views_planillas.liberar_planilla, name='liberar_planilla'),
    path('api/vocalia/<int:partido_id>/estado', views_api_vocalia.estado, name='api_vocalia_estado'),
    path('api/vocalia/<int:partido_id>/planilla', views_api_vocalia.accion_planilla, name='api_vocalia_planilla'),
    path('api/vocalia/<int:partido_id>/eventos', views_api_vocalia.subir_eventos, name='api_vocalia_eventos'),
    path('vocalia/incidencia/<int:partido_id>/', views.registrar_incidencia, name='registrar_incidencia'),
    path('vocalia/eliminar-evento/<int:partido_id>/<int:jugador_id>/<str:tipo>/', views.eliminar_evento_ultimo, name='eliminar_evento_ultimo'),
    path('vocalia/eliminar_evento_exacto/<int:evento_id>/', views.eliminar_evento, name='eliminar_evento'),
    path('vocalia/eliminar_multa/<int:multa_id>/', views.eliminar_multa, name='eliminar_multa'),
    path('vocalia/toggle-asistencia/<int:partido_id>/<int:jugador_id>/', views.toggle_asistencia, name='toggle_asistencia'),
    path('acta/pdf/<int:partido_id>/', views.generar_acta_pdf, name='generar_acta_pdf'),

    # Campeonato (modalidades, grupos y llaves)
    path('campeonato/<int:torneo_id>/', views.ver_campeonato, name='ver_campeonato'),
    path('campeonato/<int:torneo_id>/empezar/', views.iniciar_campeonato, name='iniciar_campeonato'),
    path('campeonato/<int:torneo_id>/cerrar-fase/', views.cerrar_fase_regular, name='cerrar_fase_regular'),
    path('campeonato/<int:torneo_id>/reiniciar/', views.reiniciar_campeonato, name='reiniciar_campeonato'),
    path('campeonato/<int:torneo_id>/incorporar/', views.incorporar_equipo_campeonato, name='incorporar_equipo_campeonato'),
    path('campeonato/<int:torneo_id>/ordenar-jornadas/', views.ordenar_jornadas_campeonato, name='ordenar_jornadas_campeonato'),
    path('campeonato/<int:torneo_id>/fixture.pdf', views.fixture_pdf_campeonato, name='fixture_pdf_campeonato'),
    path('campeonato/llave/<int:llave_id>/retirar/<int:equipo_id>/', views.retirar_equipo_llave, name='retirar_equipo_llave'),

    # Fixtures Automáticos (formato clásico)
    path('generar-fixture/<int:torneo_id>/', views.generar_fixture, name='generar_fixture'),
    path('generar_fase2/<int:torneo_id>/', views.generar_fase2, name='generar_fase2'),
    path('generar-semis-directas/<int:torneo_id>/', views.generar_semis_directas, name='generar_semis_directas'),
    path('generar-cuartos-directos/<int:torneo_id>/', views.generar_cuartos_directos, name='generar_cuartos_directos'),
    path('generar_cuartos_final/<int:torneo_id>/', views.generar_cuartos_final, name='generar_cuartos_final'),
    path('generar_semifinales/<int:torneo_id>/', views.generar_semifinales, name='generar_semifinales'),
    path('generar_finales/<int:torneo_id>/', views.generar_finales, name='generar_finales'),
    path('llaves/<int:torneo_id>/', views.llaves_eliminatorias, name='llaves_eliminatorias'),
    path('revertir-transicion/<int:torneo_id>/', views.revertir_transicion, name='revertir_transicion'),
    path('activar-vuelta-f1/<int:torneo_id>/', views.activar_vuelta_f1, name='activar_vuelta_f1'),
    path('cambiar-formato-f1/<int:torneo_id>/', views.cambiar_formato_fase1, name='cambiar_formato_f1'),

    # Tablas y Estadísticas
    path('posiciones/<int:torneo_id>/', views.tabla_posiciones, name='tabla_posiciones'),
    path('posiciones_fase2/<int:torneo_id>/', views.tabla_posiciones_f2, name='tabla_posiciones_f2'),
    path('goleadores/<int:torneo_id>/', views.tabla_goleadores, name='tabla_goleadores'),
    path('seleccionar-reporte/', views.seleccionar_reporte, name='seleccionar_reporte'),
    path('estadisticas/<int:torneo_id>/', views.reporte_estadisticas, name='reporte_estadisticas'),
    path('proxima-jornada/<int:torneo_id>/', views.proxima_jornada, name='proxima_jornada'),

    # Finanzas
    path('finanzas/', views.gestionar_finanzas, name='gestionar_finanzas'),
    path('finanzas/caja-diaria/', views.cierre_diario_caja, name='cierre_diario_caja'),
    path('finanzas/trazabilidad/', views.trazabilidad_financiera, name='trazabilidad_financiera'),
    path('trazabilidad/cambios/', views.trazabilidad_cambios, name='trazabilidad_cambios'),
    path('finanzas/notificar-whatsapp/<int:equipo_id>/', views.notificar_equipo_whatsapp, name='notificar_equipo_whatsapp'),
    path('pago/registrar/', views.registrar_pago, name='registrar_pago'),
    path('pago/historial/<int:equipo_id>/', views.historial_pagos_equipo, name='historial_pagos_equipo'),
    path('pago/pdf/<int:pago_id>/', views.generar_recibo_pago_pdf, name='generar_recibo_pago_pdf'),
    path('sancion/cobrar/<int:sancion_id>/', views.cobrar_sancion, name='cobrar_sancion'),
    path('sancion/reversar/<int:sancion_id>/', views.revertir_cobro_sancion, name='revertir_cobro_sancion'),

    # Solicitudes e Inscripciones Publicas
    path('torneos-activos/', views.ver_torneos_activos, name='ver_torneos_activos'),
    path('solicitar-inscripcion/<int:torneo_id>/', views.solicitar_inscripcion, name='solicitar_inscripcion'),
    path('cancelar-inscripcion/<int:equipo_id>/', views.cancelar_inscripcion_equipo, name='cancelar_inscripcion_equipo'),
    path('solicitudes/', views.gestionar_solicitudes, name='gestionar_solicitudes'),
    path('importar-equipo/<int:torneo_nuevo_id>/', views.importar_equipo_existente, name='importar_equipo_existente'),

    # Configuracion de Admin y Medios
    path('configuracion/', views.gestionar_configuracion, name='gestionar_configuracion'),
    path('medios/', views.gestionar_medios, name='gestionar_medios'),
    path('medios/eliminar-foto/<int:foto_id>/', views.eliminar_foto, name='eliminar_foto'),
    path('horarios/imagen/', views.generar_horarios_imagen, name='generar_horarios_imagen'),
    path('mis-finanzas-equipo/', views.mis_finanzas_equipo, name='mis_finanzas_equipo'),

    # Gestión Global de Usuarios
    path('usuarios/crear/', views.crear_usuario, name='crear_usuario'),
    path('usuarios/credenciales/', views.credenciales_cuenta, name='credenciales_cuenta'),
    path('usuarios/gestionar/', views.gestionar_usuarios, name='gestionar_usuarios'),
    path('admin_jugadores/', views.admin_gestion_jugadores, name='admin_gestion_jugadores'),
    path('admin_usuarios/', views.admin_gestion_usuarios, name='admin_gestion_usuarios'),
    
    # Recuperación de Contraseña
    path('password_reset/', views_acceso.RecuperarClaveProtegido.as_view(template_name='core/password_reset_form.html', email_template_name='core/password_reset_email.html', subject_template_name='core/password_reset_asunto.txt'), name='password_reset'),
    path('password_reset/done/', auth_views.PasswordResetDoneView.as_view(template_name='core/password_reset_done.html'), name='password_reset_done'),
    path('reset/<uidb64>/<token>/', auth_views.PasswordResetConfirmView.as_view(template_name='core/password_reset_confirm.html'), name='password_reset_confirm'),
    path('reset/done/', auth_views.PasswordResetCompleteView.as_view(template_name='core/password_reset_complete.html'), name='password_reset_complete'),
    path('nexus-admin/', views.dashboard_saas, name='dashboard_saas'),
    path('nexus-admin/canchas/', views.gestionar_canchas_saas, name='gestionar_canchas_saas'),
    path('nexus-admin/canchas/editar/<int:cancha_id>/', views.editar_cancha_saas, name='editar_cancha_saas'),
    path('nexus-admin/canchas/<int:cancha_id>/suspender/', views.suspender_cancha_saas, name='suspender_cancha_saas'),
    path('nexus-admin/canchas/<int:cancha_id>/reactivar/', views.reactivar_cancha_saas, name='reactivar_cancha_saas'),
    path('nexus-admin/pagos/', views_cobros.cobros_saas, name='registrar_pago_saas'),
    path('nexus-admin/pruebas/', views.gestionar_roles_prueba, name='gestionar_roles_prueba'),
    path('nexus-admin/correo/', views.probar_correo_saas, name='probar_correo_saas'),
    path('nexus-admin/soporte/entrar/<int:cancha_id>/', views.soporte_entrar, name='soporte_entrar'),
    path('nexus-admin/soporte/salir/', views.soporte_salir, name='soporte_salir'),
    path('prueba/dirigente/', views.prueba_seleccionar_equipo, name='prueba_seleccionar_equipo'),
    path('prueba/dirigente/activar/<int:equipo_id>/', views.prueba_activar_dirigente, name='prueba_activar_dirigente'),
    path('prueba/dirigente/salir/', views.prueba_salir_modo_dirigente, name='prueba_salir_modo_dirigente'),

    path('precios/', views.precios_publicos, name='precios_publicos'),
    path('conoce-nexus/', views.vitrina_nexus, name='vitrina_nexus'),
    path('ayuda/', views.centro_ayuda, name='centro_ayuda'),
    path('ayuda/<slug:slug>/', views.guia_ayuda, name='guia_ayuda'),

    path('nexus-admin/pagos/<int:pago_id>/anular/', views_cobros.anular_pago_saas, name='anular_pago_saas'),
    # URL Secreta de Automatización
    path('api/cron/revision-diaria/', views.automatizacion_diaria_saas, name='cron_revision_diaria'),
]


# Servir archivos estáticos/media en entorno local de desarrollo
if settings.DEBUG:
    urlpatterns += static(settings.MEDIA_URL, document_root=settings.MEDIA_ROOT)

# El admin de Django solo existe en la ruta secreta de DJANGO_ADMIN_URL
# (en producción no hay /admin/).
from django.conf import settings as _settings
if _settings.DJANGO_ADMIN_URL:
    urlpatterns.insert(0, path(_settings.DJANGO_ADMIN_URL + '/', admin.site.urls))
