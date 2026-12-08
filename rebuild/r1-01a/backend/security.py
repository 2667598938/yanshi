"""Local synthetic authentication primitives; secrets never enter logs."""
import hashlib
import hmac
import json
import re
import secrets
import threading
import unicodedata
from argon2 import PasswordHasher
from argon2.exceptions import VerifyMismatchError, InvalidHashError, VerificationError

NORMALIZATION_VERSION='email-v1'
WEAK_FIXTURE_VERSION='synthetic-weak-v1'
WEAK_FIXTURE={'synthetic weak password', 'passwordpassword', '123456789012345'}

def normalize_email(value):
    value=value.strip()
    if len(value)>254 or value.count('@')!=1:
        raise ValueError('Invalid email')
    local,domain=value.rsplit('@',1)
    if not 1<=len(local)<=64 or not re.fullmatch(r"[A-Za-z0-9.!#$%&'*+/=?^_`{|}~-]+",local) or local.startswith('.') or local.endswith('.') or '..' in local:
        raise ValueError('Invalid email')
    try:
        domain=domain.encode('idna').decode('ascii').lower()
    except UnicodeError:
        raise ValueError('Invalid email') from None
    if len(domain)>253 or not all(re.fullmatch(r'[a-z0-9](?:[a-z0-9-]{0,61}[a-z0-9])?',label) for label in domain.split('.')) or '.' not in domain:
        raise ValueError('Invalid email')
    result=local+'@'+domain
    if len(result)>254:
        raise ValueError('Invalid email')
    return result

def canonical(value):
    return json.dumps(value,sort_keys=True,separators=(',',':'),ensure_ascii=False).encode()

class Secrets:
    def __init__(self,environment):
        if environment!='synthetic':
            raise RuntimeError('Synthetic authentication is restricted to synthetic environment')
        self.keys={purpose:secrets.token_bytes(32) for purpose in ['target','otp','command','ticket','access','refresh','csrf']}
    def digest(self,purpose,value):
        return hmac.digest(self.keys[purpose],purpose.encode()+b'\0'+canonical(value),'sha256')
    def equal(self,a,b):
        return hmac.compare_digest(bytes(a),bytes(b))

def secret():
    return secrets.token_urlsafe(32)

def otp():
    return f'{secrets.randbelow(1000000):06d}'

def password(value):
    result=unicodedata.normalize('NFC',value)
    if not 15<=len(result)<=128 or result in WEAK_FIXTURE:
        raise ValueError('Password policy rejected')
    return result

class KDFBusy(RuntimeError):
    """The bounded KDF worker pool is full."""


class PasswordKDF:
    def __init__(self,capacity=2):
        self.gate=threading.BoundedSemaphore(capacity)
        self.hasher=PasswordHasher(time_cost=3,memory_cost=65536,parallelism=1)
    def hash(self,value):
        if not self.gate.acquire(blocking=False):
            raise KDFBusy('KDF capacity exhausted')
        try:
            return self.hasher.hash(password(value)).encode()
        finally:
            self.gate.release()
    def verify(self,encoded,value):
        if not self.gate.acquire(blocking=False):
            raise KDFBusy('KDF capacity exhausted')
        try:
            try:
                return self.hasher.verify(bytes(encoded).decode(),unicodedata.normalize('NFC',value))
            except (VerifyMismatchError,InvalidHashError,VerificationError):
                return False
        finally:
            self.gate.release()

class SyntheticDelivery:
    """Process-only callback. No network, database, log, or outbox plaintext."""
    def __init__(self,environment,receiver):
        if environment!='synthetic':
            raise RuntimeError('Synthetic adapter cannot start outside synthetic environment')
        self.receiver=receiver
        self.healthy = callable(receiver)
    def send(self,challenge_id,target,code):
        self.receiver(challenge_id,target,code)
