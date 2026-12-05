"""Microsoft v2 identity, including tenant-scoped signing keys and subjects."""
import hashlib
import re
import httpx  # Shared transport module, also used by isolated fixtures.
import jwt
from . import oidc

HOST = 'https://login.microsoftonline.com'
PERSONAL_TENANT = '9188040d-6c67-4c5b-b112-36a304b66dad'
GUID = re.compile(r'^[0-9a-fA-F]{8}-[0-9a-fA-F]{4}-[0-9a-fA-F]{4}-[0-9a-fA-F]{4}-[0-9a-fA-F]{12}$')


def authorization_url(tenant):
    return HOST + '/' + tenant + '/oauth2/v2.0/authorize'


def issuer(claims, authority):
    tid = claims.get('tid')
    if not isinstance(tid, str) or not GUID.fullmatch(tid) or claims.get('ver') != '2.0':
        raise ValueError('Invalid Microsoft tenant/version')
    expected = HOST + '/' + tid + '/v2.0'
    if claims.get('iss') != expected:
        raise ValueError('Tenant does not match issuer')
    normalized = tid.lower()
    if (authority == 'organizations' and normalized == PERSONAL_TENANT
            or authority == 'consumers' and normalized != PERSONAL_TENANT
            or authority not in ('common','organizations','consumers') and authority != normalized):
        raise ValueError('Tenant not allowed by configured authority')
    return expected


def identity_key(tenant, client_id, subject):
    return hashlib.sha256((HOST+'/'+tenant.lower()+'/v2.0\0'+client_id+'\0'+subject).encode()).hexdigest()


async def profile(request, code, redirect_uri, verifier, nonce):
    settings = request.app.state.settings
    authority, client_id = settings.microsoft_tenant, settings.microsoft_client_id
    def validate(claims): issuer(claims, authority)
    def key_allowed(key, token):
        # Unverified claims only narrow a key's scope; authorization still
        # requires its signature and all validated claims in the shared verifier.
        claims = jwt.decode(token, options={'verify_signature':False})
        expected = issuer(claims, authority)
        source = key.get('issuer')
        return isinstance(source, str) and re.sub(r'\{tenantid\}', claims['tid'], source, flags=re.IGNORECASE) == expected
    return await oidc.profile(request, code, redirect_uri, verifier, nonce, {
        'label':'Microsoft', 'token_url':HOST+'/'+authority+'/oauth2/v2.0/token',
        'jwks_url':HOST+'/'+authority+'/discovery/v2.0/keys',
        'client_id':client_id, 'client_secret':settings.microsoft_client_secret,
        'cache_key':'microsoft:'+authority, 'key_allowed':key_allowed, 'validate_claims':validate,
        'identity_key':lambda claims:identity_key(claims['tid'],client_id,claims['sub'])})
