import sys
from pathlib import Path
import pytest
sys.path.insert(0,str(Path(__file__).resolve().parents[1]))
from backend.security import normalize_email,password,Secrets,otp,PasswordKDF,SyntheticDelivery

def test_email_preserves_local_semantics():
    assert normalize_email(' Student+tag@EXAMPLE.INVALID ')=='Student+tag@example.invalid'
    assert normalize_email('student@example.invalid')!='Student@example.invalid'
    assert normalize_email('a.b@example.invalid')!='ab@example.invalid'

@pytest.mark.parametrize('value',['a@@example.invalid','.a@example.invalid','a..b@example.invalid','a@-example.invalid','a@example','a b@example.invalid'])
def test_invalid_email(value):
    with pytest.raises(ValueError):normalize_email(value)

def test_password_normalization_preserves_spaces():
    assert password('  long synthetic password  ')=='  long synthetic password  '
    assert password('e\u0301' * 15)=='é'*15
    for value in ['short','passwordpassword','x'*129]:
        with pytest.raises(ValueError):password(value)

def test_otp_leading_zeros(monkeypatch):
    monkeypatch.setattr('backend.security.secrets.randbelow',lambda _:42)
    assert otp()=='000042'

def test_secrets_context_binding():
    s=Secrets('synthetic')
    assert s.digest('otp',{'challenge':'a','otp':'000042'})!=s.digest('otp',{'challenge':'b','otp':'000042'})
    assert s.digest('ticket','x')!=s.digest('access','x')
    with pytest.raises(RuntimeError):Secrets('production')
    with pytest.raises(RuntimeError):SyntheticDelivery('production',lambda *_:None)

def test_kdf_and_capacity():
    kdf=PasswordKDF(capacity=1); value='strong synthetic password'
    encoded=kdf.hash(value)
    assert encoded.startswith(b'$argon2id$v=19$m=65536,t=3,p=1$')
    assert kdf.verify(encoded,value)
    assert not kdf.verify(encoded,'other synthetic password')
    assert kdf.gate.acquire(blocking=False)
    try:
        with pytest.raises(RuntimeError):kdf.hash(value)
    finally:kdf.gate.release()
