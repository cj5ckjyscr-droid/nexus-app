"""Envío de correos por la API web de Brevo (HTTPS, puerto 443).

Se usa cuando existe la variable BREVO_API_KEY. Sirve en servidores que
bloquean los puertos SMTP (25/465/587), como el plan gratis de Render, donde
Gmail por SMTP nunca llega a conectarse. El remitente (DEFAULT_FROM_EMAIL)
debe estar verificado en Brevo → Senders.
"""
from email.utils import parseaddr

import requests
from django.conf import settings
from django.core.mail.backends.base import BaseEmailBackend

URL_BREVO = 'https://api.brevo.com/v3/smtp/email'


def _persona(direccion):
    nombre, correo = parseaddr(direccion)
    return {'email': correo, **({'name': nombre} if nombre else {})}


class BrevoBackend(BaseEmailBackend):
    def send_messages(self, email_messages):
        enviados = 0
        for mensaje in email_messages:
            destinos = [_persona(d) for d in mensaje.recipients()]
            if not destinos:
                continue
            cuerpo = {
                'sender': _persona(mensaje.from_email or settings.DEFAULT_FROM_EMAIL),
                'to': destinos,
                'subject': mensaje.subject,
                'textContent': mensaje.body or ' ',
            }
            for contenido, tipo in getattr(mensaje, 'alternatives', []) or []:
                if tipo == 'text/html':
                    cuerpo['htmlContent'] = contenido
            try:
                r = requests.post(URL_BREVO, json=cuerpo, timeout=getattr(settings, 'EMAIL_TIMEOUT', 10) or 10,
                                  headers={'api-key': settings.BREVO_API_KEY, 'accept': 'application/json'})
                if r.status_code >= 300:
                    raise RuntimeError(f"Brevo respondió {r.status_code}: {r.text[:300]}")
            except Exception:
                if not self.fail_silently:
                    raise
                continue
            enviados += 1
        return enviados
