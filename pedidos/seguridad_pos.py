"""Roles optativos del panel.

Sin SM_OWNER_PIN / SM_ADMIN_PIN / SM_CAJERO_PIN conserva el acceso legado
hasta que el propietario configure las tres claves distintas en Render.
No sustituye las cuentas Django para administración fiscal.
"""
import os
import secrets


def roles_configurados():
    campos = [os.environ.get(k, '').strip() for k in ('SM_OWNER_PIN', 'SM_ADMIN_PIN', 'SM_CAJERO_PIN')]
    return all(campos) and len(set(campos)) == 3 and all(len(pin) >= 6 for pin in campos)


def rol_de_pin(entrada):
    entrada = str(entrada or '').strip()
    if roles_configurados():
        for nombre, variable in [('propietario','SM_OWNER_PIN'), ('administrador','SM_ADMIN_PIN'), ('cajero','SM_CAJERO_PIN')]:
            if secrets.compare_digest(entrada, os.environ[variable].strip()):
                return nombre
        return None
    # Si intentaron activar roles y los 3 PIN no son válidos, bloquear acceso
    # en vez de habilitar silenciosamente el PIN legado conocido.
    if any(os.environ.get(k, '').strip() for k in ('SM_OWNER_PIN','SM_ADMIN_PIN','SM_CAJERO_PIN')):
        return None
    # Compatibilidad hasta completar onboarding. No usar el PIN predeterminado para comercializar.
    pin_legado = os.environ.get('SM_LEGACY_PANEL_PIN', '5968').strip()
    if pin_legado and secrets.compare_digest(entrada, pin_legado):
        return 'propietario'
    return None


def autorizado(request, *roles):
    if not request.session.get('dashboard_auth'):
        return False
    rol = request.session.get('sm_rol_pos')
    if not rol:
        # Sesiones activas previas al cambio: si están configurados los PINs nuevos,
        # exigir nuevo inicio de sesión para operaciones administrativas.
        if roles_configurados():
            return False
        rol = 'propietario'
    return rol in roles


def requiere_rol(*roles):
    """Permiso sobre operaciones administrativas del panel; no bloquea el POS de venta."""
    from functools import wraps
    from django.http import JsonResponse
    def aplicar(view):
        @wraps(view)
        def ejecutar(request, *args, **kwargs):
            if not autorizado(request, *roles):
                return JsonResponse({'status':'error','mensaje':'Acceso administrativo requerido.'},status=403)
            return view(request,*args,**kwargs)
        return ejecutar
    return aplicar
