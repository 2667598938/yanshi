"""Google's issuer policy for the common OIDC verifier."""
import hashlib
import httpx  # Shared module retained for the existing transport fixtures.
from . import oidc

AUTHORIZATION_URL = 'https://accounts.google.com/o/oauth2/v2/auth'
TOKEN_URL = 'https://oauth2.googleapis.com/token'
JWKS_URL = 'https://www.googleapis.com/oauth2/v3/certs'
ISSUERS = ('https://accounts.google.com', 'accounts.google.com')


def identity_key(subject):
    return hashlib.sha256(('https://accounts.google.com\0' + subject).encode()).hexdigest()


def validate_claims(claims):
    if claims['iss'] not in ISSUERS:
        raise ValueError('Invalid Google issuer')


async def profile(request, code, redirect_uri, verifier, nonce):
    settings = request.app.state.settings
    return await oidc.profile(request, code, redirect_uri, verifier, nonce, {
        'label': 'Google', 'token_url': TOKEN_URL, 'jwks_url': JWKS_URL,
        'client_id': settings.google_client_id, 'client_secret': settings.google_client_secret,
        'cache_key': 'google', 'validate_claims': validate_claims,
        'key_allowed': lambda key, token: True, 'identity_key': lambda claims: identity_key(claims['sub'])})
