"""Páginas públicas de marca: la guía para instalar la app y la página del
desarrollador de NEXUS SPORTOPS. No necesitan sesión."""
from django.shortcuts import render

from .views import FUNCIONES_VITRINA

WHATSAPP_DESARROLLADOR = '593987408528'


def instalar_app(request):
    return render(request, 'core/instalar.html')


def desarrollador(request):
    return render(request, 'core/desarrollador.html', {
        'whatsapp': WHATSAPP_DESARROLLADOR,
        'funciones': FUNCIONES_VITRINA,
    })
