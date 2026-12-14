"""Genera las imágenes de marca de NEXUS SPORTOPS y del desarrollador.

Uso:  python3 scripts/generar_marca.py docs/marca/logo_sistema.png docs/marca/logo_programador.png

Recorta los logos en círculo (el fondo gris queda transparente) y escribe:
  core/static/core/marca/escudo.webp        escudo completo, 640 px
  core/static/core/marca/escudo-chico.webp  escudo completo, 240 px
  core/static/core/marca/emblema.webp       centro del escudo (balón, N y copa), 160 px
  core/static/core/marca/desarrollador.webp logo de Deyvi Rivera, 480 px
  core/static/core/iconos/*.png             íconos de la app y del navegador
"""
import sys
from pathlib import Path

from PIL import Image, ImageDraw

RAIZ = Path(__file__).resolve().parent.parent
MARCA = RAIZ / 'core/static/core/marca'
ICONOS = RAIZ / 'core/static/core/iconos'
VERDE = (14, 74, 46, 255)
SUPER = 4  # sobremuestreo para bordes suaves


def recorte_circular(im, cx, cy, r):
    """Devuelve un cuadrado RGBA de lado 2r con todo lo de fuera del círculo transparente."""
    caja = (cx - r, cy - r, cx + r, cy + r)
    pieza = im.crop(caja).convert('RGBA')
    lado = pieza.size[0]
    mascara = Image.new('L', (lado * SUPER, lado * SUPER), 0)
    ImageDraw.Draw(mascara).ellipse((0, 0, lado * SUPER - 1, lado * SUPER - 1), fill=255)
    mascara = mascara.resize((lado, lado), Image.LANCZOS)
    pieza.putalpha(mascara)
    return pieza


def a_tamano(im, lado):
    return im.resize((lado, lado), Image.LANCZOS)


def icono_sobre_verde(emblema, lado, margen):
    """Emblema centrado sobre un cuadrado verde (íconos de la app)."""
    fondo = Image.new('RGBA', (lado, lado), VERDE)
    interior = lado - 2 * margen
    fondo.alpha_composite(a_tamano(emblema, interior), (margen, margen))
    return fondo.convert('RGB')


def main(ruta_sistema, ruta_dev):
    MARCA.mkdir(parents=True, exist_ok=True)
    sistema = Image.open(ruta_sistema).convert('RGB')
    escudo = recorte_circular(sistema, 1024, 1024, 922)
    a_tamano(escudo, 640).save(MARCA / 'escudo.webp', quality=90)
    a_tamano(escudo, 240).save(MARCA / 'escudo-chico.webp', quality=90)

    # El centro del escudo: el disco verde interior con el balón, la N y la copa.
    emblema = recorte_circular(sistema, 1024, 1000, 560)
    a_tamano(emblema, 160).save(MARCA / 'emblema.webp', quality=90)

    # Íconos: el emblema llena el círculo del ícono redondo; en el "maskable"
    # queda dentro de la zona segura (80 % central).
    a_tamano(emblema, 32).save(ICONOS / 'favicon-32.png')
    icono_sobre_verde(emblema, 180, 8).save(ICONOS / 'apple-touch-icon.png')
    icono_sobre_verde(emblema, 192, 8).save(ICONOS / 'icono-192.png')
    icono_sobre_verde(emblema, 512, 20).save(ICONOS / 'icono-512.png')
    icono_sobre_verde(emblema, 512, 72).save(ICONOS / 'icono-maskable-512.png')

    dev = Image.open(ruta_dev).convert('RGB')
    a_tamano(recorte_circular(dev, 1024, 1024, 1016), 480).save(MARCA / 'desarrollador.webp', quality=90)


if __name__ == '__main__':
    main(sys.argv[1], sys.argv[2])
