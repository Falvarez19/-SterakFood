"""Configuración web de ARCA: solo administradores, sin emisión fiscal."""
from django.contrib import messages
from django.contrib.auth.decorators import user_passes_test
from django.shortcuts import redirect, render
from django.views.decorators.cache import never_cache
from django.views.decorators.http import require_http_methods

from .arca_web_secure import ErrorPerfilARCA, validar_formulario, normalizar_certificado, verificar_cifrado, clave_cifrado
from .models import PerfilARCAWeb, FacturaFiscal


def _solo_propietario(usuario):
    return usuario.is_authenticated and usuario.is_active and usuario.is_superuser


@never_cache
@user_passes_test(_solo_propietario, login_url='/admin/login/')
@require_http_methods(['GET', 'POST'])
def configurar_arca_web(request):
    perfil = PerfilARCAWeb.objects.filter(pk=1).first()
    if request.method == 'POST':
        # Para operaciones sensibles, exigir la contraseña actual del propietario.
        if not request.user.check_password(request.POST.get('clave_admin', '')):
            messages.error(request, 'Contraseña de administrador incorrecta.')
            return redirect('pedidos:arca_configurar_web')
        accion = request.POST.get('accion', '')
        try:
            if accion == 'guardar_datos':
                nuevos = validar_formulario(request.POST)
                existentes = list(FacturaFiscal.objects.filter(entorno=nuevos['entorno'])
                                  .values_list('cuit_emisor', 'punto_venta').distinct())
                # Bloquear cambios de identidad para un entorno que ya tiene comprobantes,
                # sin impedir pasar de homologacion a produccion en el futuro.
                if existentes and any((c, int(p)) != (nuevos['cuit'], nuevos['punto_venta'])
                                      for c, p in existentes):
                    raise ErrorPerfilARCA('Ya existen facturas de ese entorno con otro CUIT o punto de venta. Revisar antes de cambiar.')
                perfil, _ = PerfilARCAWeb.objects.get_or_create(pk=1)
                # Si cambia la identidad fiscal, exigir un nuevo certificado compatible.
                if perfil.cuit and any(getattr(perfil, campo) != nuevos[campo]
                                      for campo in ('cuit', 'entorno')):
                    perfil.certificado_cifrado = None
                    perfil.cert_asunto = ''
                    perfil.cert_vencimiento = None
                for campo, valor in nuevos.items():
                    setattr(perfil, campo, valor)
                perfil.save()
                messages.success(request, 'Datos del emisor guardados. La emisión de ARCA NO fue habilitada.')
            elif accion == 'subir_certificado':
                if not perfil or not perfil.cuit:
                    raise ErrorPerfilARCA('Primero guardá los datos fiscales del emisor.')
                cifrado, vence, asunto = normalizar_certificado(request.FILES, request.POST)
                perfil.certificado_cifrado = cifrado
                perfil.cert_vencimiento = vence
                perfil.cert_asunto = asunto
                perfil.save(update_fields=['certificado_cifrado','cert_vencimiento','cert_asunto','actualizado'])
                messages.success(request, 'Certificado validado y guardado cifrado. NO se emitió ninguna factura.')
            elif accion == 'probar_almacenamiento':
                if not perfil or not perfil.certificado_cifrado:
                    raise ErrorPerfilARCA('Todavía no hay un certificado cargado.')
                verificar_cifrado(perfil.certificado_cifrado)
                messages.success(request, 'Certificado legible, vigente y cifrado. Esto NO prueba permisos WSAA/WSFE ni conexión con ARCA.')
            else:
                raise ErrorPerfilARCA('Acción desconocida.')
        except ErrorPerfilARCA as exc:
            messages.error(request, str(exc))
        return redirect('pedidos:arca_configurar_web')

    preparado = bool(perfil and perfil.cuit and perfil.punto_venta)
    try:
        clave_lista = bool(clave_cifrado())
    except ErrorPerfilARCA:
        clave_lista = False
    return render(request, 'pedidos/arca_config_web.html', {
        'perfil': perfil,
        'datos_listos': preparado,
        'cifrado_listo': clave_lista,
        'certificado_listo': bool(perfil and perfil.certificado_cifrado),
        'emision_web_desde_perfil': False,
    })
