"""Test settings: SQLite + fast password hasher + isolated MEDIA_ROOT."""
import tempfile

from core.settings import *  # noqa: F401,F403

DATABASES = {
    'default': {
        'ENGINE': 'django.db.backends.sqlite3',
        'NAME': ':memory:',
    }
}

PASSWORD_HASHERS = [
    'django.contrib.auth.hashers.MD5PasswordHasher',
]

MEDIA_ROOT = tempfile.mkdtemp(prefix='billboard_test_media_')
EMAIL_BACKEND = 'django.core.mail.backends.locmem.EmailBackend'

# Keep URL tests independent of a developer's production-like .env prefix.
BASE_SITE_URL = ''
FORCE_SCRIPT_NAME = None
STATIC_URL = '/static/'
MEDIA_URL = '/upload/'
