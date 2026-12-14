"""Sign in with Google (OpenID Connect) via Authlib, which handles state, nonce, PKCE and ID-token checks."""
from authlib.integrations.django_client import OAuth
from django.conf import settings

oauth = OAuth()

if settings.GOOGLE_CLIENT_ID and settings.GOOGLE_CLIENT_SECRET:
    oauth.register(
        'google',
        client_id=settings.GOOGLE_CLIENT_ID,
        client_secret=settings.GOOGLE_CLIENT_SECRET,
        server_metadata_url='https://accounts.google.com/.well-known/openid-configuration',
        client_kwargs={'scope': 'openid email profile', 'code_challenge_method': 'S256'},
    )


def enabled():
    return 'google' in oauth._registry
