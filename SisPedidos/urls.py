"""
URL configuration for PedidosSM project.

The `urlpatterns` list routes URLs to views. For more information please see:
    https://docs.djangoproject.com/en/5.1/topics/http/urls/
Examples:
Function views
    1. Add an import:  from my_app import views
    2. Add a URL to urlpatterns:  path('', views.home, name='home')
Class-based views
    1. Add an import:  from other_app.views import Home
    2. Add a URL to urlpatterns:  path('', Home.as_view(), name='home')
Including another URLconf
    1. Import the include() function: from django.urls import include, path
    2. Add a URL to urlpatterns:  path('blog/', include('blog.urls'))
"""
from django.contrib import admin
from django.urls import path, include
from django.conf import settings
from django.urls import re_path
from django.views.static import serve

urlpatterns = [
    path(settings.STERAK_ADMIN_PATH + '/', admin.site.urls),
    # Tu app de pedidos
    path('mi-negocio/', include('marca.urls')),
    path('', include('pedidos.urls')), 
]

#  Fuerza a Django a mostrar fotos aunque estemos en un servidor de Producción
from pedidos.media_segura_r24 import media_imagen
urlpatterns += [
    re_path(r'^media/(?P<path>.*)

# STERAKFOOD_DESKTOP_6C_URLS
urlpatterns.append(path('desktop/', include('desktop6c.urls')))

# STERAKFOOD_6F12A_MESAS_ROUTES
from desktop6e import mesas_6f12 as _sf12_mesas
urlpatterns += [
    path('desktop/api/v1/mesas-6f12/', _sf12_mesas.recibir_mesas, name='sf12_recibir'),
    path('salon/api/mesas-desktop-6f12/', _sf12_mesas.estado_mesas_web, name='sf12_estado_web'),
]

# SF_NEON_MEDIA_R4_START
# Prioridad sobre la ruta /media/ por archivos: en web Neon las fotos del
# catálogo salen de PostgreSQL. Desktop conserva su sistema original.
if 'sf_neon_media.apps.SfNeonMediaConfig' in settings.INSTALLED_APPS:
    from sf_neon_media.views import serve_catalogo as _sf_neon_media
    urlpatterns.insert(0, re_path(r'^media/(?P<path>productos_img/.*)
# SF_NEON_MEDIA_R4_END


# STERAK_DESKTOP_ASSETS_URL_FALLBACK_R1
# Ruta de recuperación de recursos SOLO para el servidor local Desktop.
# Django sirve únicamente los archivos de STATIC_ROOT; las URL de Render no cambian.
if getattr(settings, 'STERAK_DESKTOP_MODE', False):
    urlpatterns.append(re_path(
        r'^desktop-assets/(?P<path>.*)$', serve,
        {'document_root': settings.STATIC_ROOT, 'show_indexes': False},
    ))
, media_imagen),
]

# STERAKFOOD_DESKTOP_6C_URLS
urlpatterns.append(path('desktop/', include('desktop6c.urls')))

# STERAKFOOD_6F12A_MESAS_ROUTES
from desktop6e import mesas_6f12 as _sf12_mesas
urlpatterns += [
    path('desktop/api/v1/mesas-6f12/', _sf12_mesas.recibir_mesas, name='sf12_recibir'),
    path('salon/api/mesas-desktop-6f12/', _sf12_mesas.estado_mesas_web, name='sf12_estado_web'),
]

# SF_NEON_MEDIA_R4_START
# Prioridad sobre la ruta /media/ por archivos: en web Neon las fotos del
# catálogo salen de PostgreSQL. Desktop conserva su sistema original.
if 'sf_neon_media.apps.SfNeonMediaConfig' in settings.INSTALLED_APPS:
    from sf_neon_media.views import serve_catalogo as _sf_neon_media
    urlpatterns.insert(0, re_path(r'^media/(?P<path>.*)$', _sf_neon_media, name='sf_neon_media'))
# SF_NEON_MEDIA_R4_END


# STERAK_DESKTOP_ASSETS_URL_FALLBACK_R1
# Ruta de recuperación de recursos SOLO para el servidor local Desktop.
# Django sirve únicamente los archivos de STATIC_ROOT; las URL de Render no cambian.
if getattr(settings, 'STERAK_DESKTOP_MODE', False):
    urlpatterns.append(re_path(
        r'^desktop-assets/(?P<path>.*)$', serve,
        {'document_root': settings.STATIC_ROOT, 'show_indexes': False},
    ))
, _sf_neon_media, name='sf_neon_media'))
# SF_NEON_MEDIA_R4_END


# STERAK_DESKTOP_ASSETS_URL_FALLBACK_R1
# Ruta de recuperación de recursos SOLO para el servidor local Desktop.
# Django sirve únicamente los archivos de STATIC_ROOT; las URL de Render no cambian.
if getattr(settings, 'STERAK_DESKTOP_MODE', False):
    urlpatterns.append(re_path(
        r'^desktop-assets/(?P<path>.*)$', serve,
        {'document_root': settings.STATIC_ROOT, 'show_indexes': False},
    ))
, media_imagen),
]

# STERAKFOOD_DESKTOP_6C_URLS
urlpatterns.append(path('desktop/', include('desktop6c.urls')))

# STERAKFOOD_6F12A_MESAS_ROUTES
from desktop6e import mesas_6f12 as _sf12_mesas
urlpatterns += [
    path('desktop/api/v1/mesas-6f12/', _sf12_mesas.recibir_mesas, name='sf12_recibir'),
    path('salon/api/mesas-desktop-6f12/', _sf12_mesas.estado_mesas_web, name='sf12_estado_web'),
]

# SF_NEON_MEDIA_R4_START
# Prioridad sobre la ruta /media/ por archivos: en web Neon las fotos del
# catálogo salen de PostgreSQL. Desktop conserva su sistema original.
if 'sf_neon_media.apps.SfNeonMediaConfig' in settings.INSTALLED_APPS:
    from sf_neon_media.views import serve_catalogo as _sf_neon_media
    urlpatterns.insert(0, re_path(r'^media/(?P<path>.*)$', _sf_neon_media, name='sf_neon_media'))
# SF_NEON_MEDIA_R4_END


# STERAK_DESKTOP_ASSETS_URL_FALLBACK_R1
# Ruta de recuperación de recursos SOLO para el servidor local Desktop.
# Django sirve únicamente los archivos de STATIC_ROOT; las URL de Render no cambian.
if getattr(settings, 'STERAK_DESKTOP_MODE', False):
    urlpatterns.append(re_path(
        r'^desktop-assets/(?P<path>.*)$', serve,
        {'document_root': settings.STATIC_ROOT, 'show_indexes': False},
    ))
