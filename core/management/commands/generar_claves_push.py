"""Genera el par de claves VAPID para los avisos push.

Uso: python manage.py generar_claves_push
Copia las dos líneas en las variables de entorno del servidor. Genéralas una
sola vez: si cambian, los teléfonos tienen que volver a activar los avisos."""
import base64

from cryptography.hazmat.primitives import serialization
from cryptography.hazmat.primitives.asymmetric import ec
from django.core.management.base import BaseCommand


def _b64(datos):
    return base64.urlsafe_b64encode(datos).rstrip(b'=').decode()


class Command(BaseCommand):
    help = "Genera las claves VAPID (VAPID_PUBLICA y VAPID_PRIVADA) para los avisos push."

    def handle(self, *args, **opciones):
        clave = ec.generate_private_key(ec.SECP256R1())
        privada = clave.private_numbers().private_value.to_bytes(32, 'big')
        publica = clave.public_key().public_bytes(serialization.Encoding.X962,
                                                   serialization.PublicFormat.UncompressedPoint)
        self.stdout.write(f"VAPID_PUBLICA={_b64(publica)}")
        self.stdout.write(f"VAPID_PRIVADA={_b64(privada)}")
