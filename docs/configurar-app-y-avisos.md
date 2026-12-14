# Configurar la app instalable y los avisos

La app instalable y la vocalía sin internet funcionan sin configurar nada. Los
avisos push necesitan tres pasos, una sola vez.

## 1. Claves de los avisos (VAPID)

En la computadora, dentro del proyecto:

```bash
python manage.py generar_claves_push
```

Copia las dos líneas que imprime en las variables de entorno del servidor:

- `VAPID_PUBLICA`
- `VAPID_PRIVADA`
- `VAPID_CONTACTO` es opcional: un correo de contacto con el formato
  `mailto:tu-correo@dominio`.

Genéralas una sola vez. Si cambian, cada teléfono tiene que volver a activar los
avisos.

## 2. Token de tareas

Inventa un valor largo y difícil de adivinar. Por ejemplo:

```bash
python -c "import secrets; print(secrets.token_urlsafe(32))"
```

Ponlo en la variable de entorno `TAREAS_TOKEN` del servidor.

## 3. Secretos en GitHub (recordatorio de 1 hora antes)

En el repositorio de GitHub, entra a Settings, luego Secrets and variables y
luego Actions. Crea dos secretos:

- `NEXUS_URL`: la dirección pública del sitio, sin barra al final
  (`https://...`).
- `TAREAS_TOKEN`: el mismo valor del paso 2.

El workflow `Recordatorios` corre cada 10 minutos. Envía:

- el aviso «Tu partido empieza en 1 hora»;
- el aviso de plan por vencer en 3 días.

De paso, despierta al servidor si estaba dormido.

## Dependencia

`pywebpush` está en `requirements.txt` y se instala con el despliegue normal. Sin
esa librería, o sin las claves, no se envía ningún aviso, pero todo lo demás
funciona igual.

## iPhone

En iPhone los avisos solo funcionan con la app instalada en la pantalla de
inicio (Safari, luego Compartir y luego «Agregar a pantalla de inicio»). El
botón «Seguir» muestra esos pasos si la app no está instalada.
