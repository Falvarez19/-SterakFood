from django.conf import settings

def branding(request):
    return {
        'restaurant_name': settings.RESTAURANT_NAME,
    }
