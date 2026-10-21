from django.conf import settings


def modo_local(request):
    return {'sm_local_mode': bool(getattr(settings, 'SM_LOCAL_MODE', False))}
