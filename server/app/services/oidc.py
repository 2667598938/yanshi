"""Shared OIDC verification using server-owned provider policies."""
import secrets
import time
import re

import httpx
import jwt

from ..errors import ApiError

async def profile(request, code, redirect_uri, verifier, nonce, policy):
    try:
        if not isinstance(nonce, str) or not nonce or not verifier:
            raise ValueError('Missing proof context')
        async with httpx.AsyncClient(timeout=15, follow_redirects=False) as client:
            response = await client.post(policy['token_url'], data={
                'client_id': policy['client_id'], 'client_secret': policy['client_secret'],
                'grant_type': 'authorization_code', 'code': code, 'redirect_uri': redirect_uri,
                'code_verifier': verifier})
            response.raise_for_status()
            result = response.json()
            token = result.get('id_token') if isinstance(result, dict) else None
            if not isinstance(token, str) or not token or len(token) > 16384:
                raise ValueError('Invalid ID token')
            header = jwt.get_unverified_header(token)
            kid = header.get('kid')
            if (header.get('alg') != 'RS256' or not isinstance(kid, str) or not kid or len(kid) > 200
                    or any(field in header for field in ('jku', 'jwk', 'x5u', 'crit'))):
                raise ValueError('Unsupported signing header')
            caches = getattr(request.app.state, 'oidc_public_keys', {})
            cache = caches.get(policy['cache_key'])
            if not cache or cache['expires'] <= time.time() or not any(key.get('kid') == kid for key in cache['keys']):
                keys_response = await client.get(policy['jwks_url'])
                keys_response.raise_for_status()
                if len(keys_response.content) > 1024 * 1024:
                    raise ValueError('Oversized JWKS')
                jwks = keys_response.json()
                keys = jwks.get('keys') if isinstance(jwks, dict) else None
                if not isinstance(keys, list) or not keys or len(keys) > 100 or any(not isinstance(key, dict) for key in keys):
                    raise ValueError('Invalid JWKS')
                cache_policy = keys_response.headers.get('cache-control', '').lower()
                age = re.search(r'(?:^|,)\s*max-age=(\d+)', cache_policy)
                ttl = min(int(age.group(1)), 86400) if age else 300
                if 'no-store' in cache_policy or 'no-cache' in cache_policy: ttl = 0
                cache = {'keys': keys, 'expires': time.time() + ttl}
                caches[policy['cache_key']] = cache
                request.app.state.oidc_public_keys = caches
            matches = [key for key in cache['keys'] if key.get('kid') == kid and key.get('kty') == 'RSA'
                       and key.get('use', 'sig') == 'sig' and key.get('alg', 'RS256') == 'RS256'
                       and policy['key_allowed'](key, token)]
            if len(matches) != 1:
                raise ValueError('Unknown or ambiguous signing key')
            key = jwt.PyJWK.from_dict(matches[0], algorithm='RS256').key
            if key.key_size < 2048:
                raise ValueError('Weak signing key')
            claims = jwt.decode(token, key, algorithms=['RS256'], audience=policy['client_id'],
                                options={'verify_iss': False, 'require': ['exp', 'iat', 'iss', 'aud', 'sub', 'nonce']})
            policy['validate_claims'](claims)
            audience = claims['aud']
            if (claims.get('azp', policy['client_id']) != policy['client_id']
                    or isinstance(audience, list) and len(audience) > 1 and claims.get('azp') != policy['client_id']):
                raise ValueError('Invalid authorized party')
            if any(type(claims[field]) is not int for field in ('iat', 'exp')) or claims['exp'] <= claims['iat']:
                raise ValueError('Invalid lifetime')
            if not isinstance(claims['nonce'], str) or not secrets.compare_digest(claims['nonce'], nonce):
                raise ValueError('Nonce mismatch')
            subject = claims['sub']
            if not isinstance(subject, str) or not 1 <= len(subject) <= 255 or any(not 33 <= ord(c) <= 126 for c in subject):
                raise ValueError('Invalid subject')
            name = claims.get('name')
            avatar = claims.get('picture')
            return policy['identity_key'](claims), name[:40] if isinstance(name, str) else policy['label']+'研友', avatar[:500] if isinstance(avatar, str) else '', None
    except (httpx.HTTPError, jwt.PyJWTError, ValueError, KeyError, TypeError, AttributeError, OverflowError):
        # Never echo codes, ID/access tokens, credentials or provider payloads.
        raise ApiError(502, 50201, policy['label']+' 登录暂时不可用，请稍后重试') from None
