"""Web validates owner credentials; Desktop retains only a local verifier.

No password/hash is downloaded, no auth session is created on the server.
The device bearer alone never grants owner privileges.
"""
import json
import hashlib
import time
import uuid
from datetime import timedelta
import requests
from cryptography.fernet import InvalidToken
from django.conf import settings
from django.contrib.auth import get_user_model
from django.contrib.auth.backends import ModelBackend
from django.contrib.auth.hashers import check_password, make_password
from django.core.cache import cache
from django.db import transaction
from django.http import JsonResponse
from django.utils import timezone
from django.views.decorators.cache import never_cache
from django.views.decorators.csrf import csrf_exempt
from django.views.decorators.http import require_POST
from django.views.decorators.debug import sensitive_variables, sensitive_post_parameters
from .api import _authenticate
from .models import DesktopLink, DesktopRegisteredDevice, WebInstallation, OwnerOfflineIdentity
from .security import clean_server_url, decrypt_token, TOKEN_RE

OFFLINE_DAYS = 7


def reply(status, **fields):
    return JsonResponse(fields, status=status, headers={
        'Cache-Control': 'private, no-store', 'X-Content-Type-Options': 'nosniff'})


def device_identity():
    from desktop6e.models import Desktop6eDevice
    return Desktop6eDevice.objects.filter(pk=1).values_list('uid', flat=True).first()


def valid_input(username, password):
    return (isinstance(username, str) and 0 < len(username) <= 150
            and isinstance(password, str) and 0 < len(password) <= 4096)


@csrf_exempt
@never_cache
@require_POST
@sensitive_post_parameters()
@sensitive_variables('data', 'user')
def verify_owner(request):
    if getattr(settings, 'STERAK_DESKTOP_MODE', False) or not request.is_secure():
        return reply(403, error='Acceso no autorizado.')
    token = _authenticate(request)
    try:
        device = uuid.UUID(request.headers.get('X-Sterak-Device', ''))
        installation = uuid.UUID(request.headers.get('X-Sterak-Installation', ''))
    except (ValueError, TypeError, AttributeError):
        return reply(403, error='Equipo no autorizado.')
    if (not token or not WebInstallation.objects.filter(pk=1, instance_id=installation).exists()
            or not DesktopRegisteredDevice.objects.filter(token=token, device_uid=device,
                installation_id=installation, revoked_at__isnull=True).exists()):
        return reply(403, error='Equipo no autorizado.')
    # Limit per registered device as well as the existing IP middleware.
    key = 'sf-owner-device:' + hashlib.sha256(device.bytes).hexdigest() + ':' + str(int(time.time()) // 300)
    if cache.add(key, 1, timeout=305):
        count = 1
    else:
        try:
            count = cache.incr(key)
        except ValueError:
            return reply(429, error='Demasiados intentos.')
    if count > 10:
        return reply(429, error='Demasiados intentos.')
    try:
        if request.content_type != 'application/json' or not 0 < int(request.META.get('CONTENT_LENGTH', '0')) <= 32000:
            raise ValueError()
        data = json.loads(request.body)
        if not isinstance(data, dict) or set(data) != {'username', 'password'}:
            raise ValueError()
        if not valid_input(data['username'], data['password']):
            raise ValueError()
    except (ValueError, TypeError, UnicodeDecodeError):
        return reply(400, error='Solicitud inválida.')
    user = ModelBackend().authenticate(request, username=data['username'], password=data['password'])
    if not user or not user.is_active or not user.is_superuser:
        return reply(401, error='Credenciales incorrectas.')
    return reply(200, schema=1, installation=str(installation), device=str(device),
                 owner_id=str(user.pk), username=user.get_username())


class OfflineNetwork(Exception):
    pass


class RemoteDenied(Exception):
    def __init__(self, status=0):
        self.status = status


@sensitive_variables('password', 'token', 'headers', 'raw', 'data')
def validate_remote(link, device, username, password):
    try:
        base = clean_server_url(link.server_url)
    except ValueError as exc:
        if str(exc) == 'No se pudo resolver el dominio del sitio.':
            raise OfflineNetwork() from None
        raise RemoteDenied() from None
    try:
        token = decrypt_token(link.token_ciphertext)
        if not TOKEN_RE.fullmatch(token):
            raise RemoteDenied()
    except (ValueError, InvalidToken, UnicodeError):
        raise RemoteDenied() from None
    headers = {'Authorization': 'Bearer ' + token, 'X-Sterak-Device': str(device),
               'X-Sterak-Installation': str(link.web_instance_id)}
    try:
        with requests.Session() as session:
            session.trust_env = False
            with session.post(base + '/desktop/api/v1/propietario/verificar/', headers=headers,
                              json={'username': username, 'password': password},
                              timeout=(5, 15), allow_redirects=False, stream=True) as response:
                if response.status_code != 200:
                    raise RemoteDenied(response.status_code)
                raw = bytearray()
                for chunk in response.iter_content(4096):
                    raw.extend(chunk)
                    if len(raw) > 4096:
                        raise RemoteDenied()
                data = json.loads(raw)
    except requests.exceptions.SSLError:
        # Never fall back on certificate errors or suspicious protocol responses.
        raise RemoteDenied() from None
    except (requests.exceptions.ConnectionError, requests.exceptions.Timeout):
        raise OfflineNetwork() from None
    except (requests.exceptions.RequestException, ValueError, UnicodeError):
        raise RemoteDenied() from None
    if (not isinstance(data, dict) or data.get('schema') != 1
            or data.get('installation') != str(link.web_instance_id)
            or data.get('device') != str(device)
            or data.get('username') != username
            or not isinstance(data.get('owner_id'), str)
            or not 0 < len(data['owner_id']) <= 100):
        raise RemoteDenied()
    return data


def current_identity(link, device):
    return OwnerOfflineIdentity.objects.filter(pk=1, installation=link.web_instance_id,
                                               device=device).select_related('local_user').first()


def usable(identity):
    if not identity or not identity.verified_at or not identity.verifier:
        return False
    age = timezone.now() - identity.verified_at
    return timedelta(0) <= age <= timedelta(days=OFFLINE_DAYS)


def disable_identity(identity):
    if identity:
        OwnerOfflineIdentity.objects.filter(pk=identity.pk, verifier=identity.verifier,
            verified_at=identity.verified_at).update(verifier='', verified_at=None)


@sensitive_variables('password', 'verifier')
def cache_owner(link, device, data, password):
    # Use a dedicated local principal, not an existing employee/bootstrap user.
    with transaction.atomic():
        row = OwnerOfflineIdentity.objects.select_for_update().filter(pk=1).first()
        same = bool(row and row.installation == link.web_instance_id and row.device == device
                    and row.remote_owner_id == data['owner_id'])
        User = get_user_model()
        if same:
            user = row.local_user
        else:
            if row:
                User.objects.filter(pk=row.local_user_id).update(is_active=False)
            user = User(username='sf_owner_' + uuid.uuid4().hex)
            user.set_unusable_password()
        changed = not same or not row.verifier or not check_password(password, row.verifier)
        if changed:
            # Rotate Django session hash when the central password changes.
            user.set_unusable_password()
        user.is_active = True
        user.is_staff = True
        user.is_superuser = True
        user.first_name = data['username'][:150]
        user.save()
        verifier = make_password(password, hasher='pbkdf2_sha256') if changed else row.verifier
        OwnerOfflineIdentity.objects.update_or_create(pk=1, defaults={
            'installation': link.web_instance_id, 'device': device,
            'remote_owner_id': data['owner_id'], 'username': data['username'],
            'local_user': user, 'verifier': verifier, 'verified_at': timezone.now()})
        return user


class DesktopOwnerBackend(ModelBackend):
    """Only linked owner credentials can grant the local superuser session."""
    @sensitive_variables('password')
    def authenticate(self, request, username=None, password=None, **kwargs):
        username = username if username is not None else kwargs.get(get_user_model().USERNAME_FIELD)
        link = DesktopLink.objects.first()
        if not link:
            # Retain local bootstrap for initial installation/pairing only.
            user = super().authenticate(request, username=username, password=password, **kwargs)
            if user and OwnerOfflineIdentity.objects.filter(local_user=user).exists():
                return None
            return user
        device = device_identity()
        if not device or not valid_input(username, password):
            return None
        row = current_identity(link, device)
        try:
            data = validate_remote(link, device, username, password)
        except OfflineNetwork:
            if (usable(row) and row.username == username and row.local_user.is_active
                    and row.local_user.is_superuser and check_password(password, row.verifier)):
                return row.local_user
            return None
        except RemoteDenied as exc:
            # An explicit denial never permits offline fallback. Revoke old
            # verified credentials when the server rejects those very credentials.
            if exc.status == 403 or (exc.status == 401 and usable(row) and row.username == username
                                     and check_password(password, row.verifier)):
                disable_identity(row)
            return None
        return cache_owner(link, device, data, password)

    def get_user(self, user_id):
        user = super().get_user(user_id)
        if not user:
            return None
        link = DesktopLink.objects.first()
        if not link:
            return None if OwnerOfflineIdentity.objects.filter(local_user=user).exists() else user
        device = device_identity()
        if not device:
            return None
        row = current_identity(link, device)
        if usable(row) and row.local_user_id == user.pk and user.is_superuser:
            return user
        return None
