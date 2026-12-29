from django.contrib import admin
from django.urls import path, include, re_path
from django.conf import settings
from django.views.static import serve

from pedidos.media_segura_r24 import media_imagen
from desktop6e import mesas_6f12 as _sf12_mesas


urlpatterns = [
    path(settings.STERAK_ADMIN_PATH + '/', admin.site.urls),
    path('mi-negocio/', include('marca.urls')),
    path('', include('sterak_modules.urls')),
    path('gestion/', include('pedidos.gestion.urls')),
    path('', include('pedidos.urls')),
]

# STERAKFOOD_APPSEC_R24_MEDIA
urlpatterns += [
    re_path(r'^media/(?P<path>.*)$', media_imagen),
]

# STERAKFOOD_DESKTOP_6C_URLS
urlpatterns.append(path('desktop/', include('desktop6c.urls')))

# STERAKFOOD_6F12A_MESAS_ROUTES
urlpatterns += [
    path(
        'desktop/api/v1/mesas-6f12/',
        _sf12_mesas.recibir_mesas,
        name='sf12_recibir',
    ),
    path(
        'salon/api/mesas-desktop-6f12/',
        _sf12_mesas.estado_mesas_web,
        name='sf12_estado_web',
    ),
]

# SF_NEON_MEDIA_R4_START
if 'sf_neon_media.apps.SfNeonMediaConfig' in settings.INSTALLED_APPS:
    from sf_neon_media.views import serve_catalogo as _sf_neon_media

    urlpatterns.insert(
        0,
        re_path(
            r'^media/(?P<path>productos_img/.*)$',
            _sf_neon_media,
            name='sf_neon_media',
        ),
    )
# SF_NEON_MEDIA_R4_END

# STERAK_DESKTOP_ASSETS_URL_FALLBACK_R1
if getattr(settings, 'STERAK_DESKTOP_MODE', False):
    urlpatterns.append(
        re_path(
            r'^desktop-assets/(?P<path>.*)$',
            serve,
            {
                'document_root': settings.STATIC_ROOT,
                'show_indexes': False,
            },
        )
    )
