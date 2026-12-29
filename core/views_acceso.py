"""Inicio de sesión y recuperación de contraseña con límite de intentos:
frena a quien prueba contraseñas una tras otra (fuerza bruta) contra una
cuenta o desde una misma conexión."""
from django.contrib.auth import views as auth_views

from .limites import contar, superado

VENTANA_LOGIN = 15 * 60
MAX_FALLOS_CUENTA_DESDE_UNA_IP = 8   # quien prueba claves de una cuenta desde su conexión
MAX_FALLOS_CUENTA_TOTAL = 60         # la cuenta atacada desde muchas conexiones a la vez
MAX_FALLOS_POR_IP = 30
AVISO_BLOQUEO = 'Demasiados intentos fallidos. Por seguridad espera 15 minutos antes de volver a intentarlo.'


class LoginProtegido(auth_views.LoginView):
    template_name = 'core/login.html'

    def _usuario(self):
        """Clave del contador de fallos. Se entra con usuario o con cédula, así
        que se cuenta por la CUENTA a la que apunta lo escrito: si no, alguien
        alternaría usuario y cédula (o mayúsculas y espacios) para duplicar
        sus intentos."""
        import unicodedata
        from django.contrib.auth.models import User
        from .models import Perfil
        escrito = unicodedata.normalize('NFKC', self.request.POST.get('username') or '').strip()
        if not escrito:
            return ''
        cuenta = (User.objects.filter(username__iexact=escrito).values_list('pk', flat=True).first()
                  or Perfil.objects.filter(cedula=escrito).values_list('usuario_id', flat=True).first())
        return f'cuenta:{cuenta}' if cuenta else f'texto:{escrito.lower()}'

    def post(self, request, *args, **kwargs):
        usuario = self._usuario()
        # Con un tope bajo por cuenta, cualquiera podría dejar sin entrar a
        # otra persona fallando 8 veces a propósito. Por eso el tope bajo es
        # para la cuenta DESDE esta conexión; el de la cuenta entera es alto.
        from .limites import clave_ip_cliente
        ip = clave_ip_cliente(request)
        bloqueado = superado(request, 'login-ip', MAX_FALLOS_POR_IP, VENTANA_LOGIN, sumar=False) or (
            usuario and (
                superado(request, 'login-cuenta-ip', MAX_FALLOS_CUENTA_DESDE_UNA_IP, VENTANA_LOGIN,
                         valor=f'{usuario}|{ip}', sumar=False)
                or superado(request, 'login-usuario', MAX_FALLOS_CUENTA_TOTAL, VENTANA_LOGIN, valor=usuario, sumar=False)))
        if bloqueado:
            # Formulario vacío: con el enviado, la plantilla lo validaría y se
            # probaría la contraseña aunque el usuario esté bloqueado.
            form = self.get_form_class()(request=request)
            return self.render_to_response(self.get_context_data(form=form, bloqueo=AVISO_BLOQUEO), status=429)
        return super().post(request, *args, **kwargs)

    def form_invalid(self, form):
        from django.conf import settings
        if getattr(settings, 'NEXUS_LIMITES', True):
            from .limites import clave_ip_cliente
            ip = clave_ip_cliente(self.request)
            contar('login-ip', ip, VENTANA_LOGIN)
            if self._usuario():
                contar('login-cuenta-ip', f'{self._usuario()}|{ip}', VENTANA_LOGIN)
                contar('login-usuario', self._usuario(), VENTANA_LOGIN)
        return super().form_invalid(form)


class RecuperarClaveProtegido(auth_views.PasswordResetView):
    """Cada envío manda un correo: sin límite, alguien podría llenar de
    correos a una persona o gastar el cupo de envíos del sistema."""

    def post(self, request, *args, **kwargs):
        correo = (request.POST.get('email') or '').strip().lower()
        if superado(request, 'recuperar-clave', maximo=5, ventana=3600) or (
                correo and superado(request, 'recuperar-clave-correo', maximo=3, ventana=3600, valor=correo)):
            form = self.get_form()
            form.add_error(None, 'Pediste varios enlaces en la última hora. Revisa tu correo o espera un rato.')
            return self.render_to_response(self.get_context_data(form=form), status=429)
        return super().post(request, *args, **kwargs)
