from datetime import timedelta
from uuid import uuid4
import psycopg
from psycopg.types.json import Jsonb
from .database import SYNTHETIC_DSN, transaction
from .security import KDFBusy, normalize_email,NORMALIZATION_VERSION,secret
from .challenges import Rejected

# Shared by all login workers using this synthetic database. Production capacity
# requires the separate benchmark in the identity contract.
LOGIN_KDF_LOCK_NAMESPACE = 173628902
LOGIN_KDF_SLOTS = 2

class Sessions:
    def __init__(self,secrets,kdf,clock,*,password_failures_per_window=5):
        if type(password_failures_per_window) is not int or password_failures_per_window < 1:
            raise ValueError('Positive synthetic login budget required')
        self.password_failures_per_window = password_failures_per_window
        self.secrets=secrets;self.kdf=kdf;self.clock=clock
        self.dummy=kdf.hash('synthetic unknown account password')
    def _deadline(self,s):return min(s['expires_at'],s['last_activity_at']+timedelta(days=7))
    def _check(self,p,s,now):
        if p['kind']!='user' or p['status']!='active' or s['audience']!='user' or s['status']!='active' or s['revoked_at'] or self._deadline(s)<=now or s['auth_epoch']!=p['auth_epoch'] or s['permission_epoch']!=p['permission_epoch']:raise Rejected('AUTH_REQUIRED',401)
    def _tokens(self,c,p,s,now,parent=None,family=None):
        access=secret();refresh=secret();csrf=secret();deadline=self._deadline(s);expires=min(now+timedelta(seconds=600),deadline)
        c.execute("INSERT INTO access_credentials(principal_id,session_id,token_digest,issued_at,expires_at,auth_epoch,permission_epoch,audience) VALUES(%s,%s,%s,%s,%s,%s,%s,'user')",(p['id'],s['id'],self.secrets.digest('access',access),now,expires,p['auth_epoch'],p['permission_epoch']))
        csrf_digest = self.secrets.digest('csrf', [str(s['id']), refresh, csrf])
        c.execute("""
            INSERT INTO refresh_credentials
                (principal_id,session_id,family_id,token_digest,parent_id,issued_at,expires_at,csrf_digest)
            VALUES (%s,%s,%s,%s,%s,%s,%s,%s)
        """, (p['id'], s['id'], family or uuid4(), self.secrets.digest('refresh', refresh),
              parent, now, deadline, csrf_digest))
        c.execute('UPDATE auth_sessions SET csrf_digest=%s WHERE id=%s',(csrf_digest,s['id']))
        return {'session_id':str(s['id']),'access_token':access,'expires_at':expires.isoformat()},refresh,csrf
    def _login_guard(self, connection, target):
        connection.execute("INSERT INTO auth_target_guards(target_digest,purpose,normalization_version) "
                           "VALUES(%s,'password_login',%s) ON CONFLICT(target_digest,purpose) DO NOTHING",
                           (target, NORMALIZATION_VERSION))
        connection.execute("SELECT id FROM auth_target_guards WHERE target_digest=%s AND purpose='password_login' FOR UPDATE",
                           (target,)).fetchone()
        active = connection.execute("SELECT v.id FROM auth_providers p JOIN auth_provider_versions v "
                                    "ON (v.provider_id,v.version)=(p.id,p.active_version) WHERE p.provider_key='email_password' "
                                    "AND p.status='active' AND v.readiness='test_ready' FOR SHARE OF p,v").fetchone()
        if not active:
            raise Rejected('FEATURE_NOT_READY',503)
        now = self.clock()
        failures = connection.execute("SELECT count(*) AS n FROM auth_rate_attempts WHERE target_digest=%s "
                                      "AND kind='password_failed' AND occurred_at>%s AND occurred_at<=%s",
                                      (target, now-timedelta(minutes=15), now)).fetchone()['n']
        if failures >= self.password_failures_per_window:
            raise Rejected('RATE_LIMITED',429,900)
        return now

    def _verify_password(self, digest, password):
        # A session-level slot leaves all identity transactions closed during KDF.
        # Closing this dedicated connection releases the slot even if verification raises.
        with psycopg.connect(SYNTHETIC_DSN, autocommit=True) as connection:
            for slot in range(LOGIN_KDF_SLOTS):
                acquired, = connection.execute(
                    'SELECT pg_try_advisory_lock(%s, %s)',
                    (LOGIN_KDF_LOCK_NAMESPACE, slot),
                ).fetchone()
                if acquired:
                    return self.kdf.verify(digest, password)
        raise KDFBusy('Login KDF capacity exhausted')

    def login(self,identifier,password):
        try:normalized=normalize_email(identifier)
        except ValueError:normalized=None
        target=self.secrets.digest('target',[NORMALIZATION_VERSION,normalized])
        with transaction() as c:
            self._login_guard(c,target)
            credential=c.execute("SELECT cr.* FROM auth_credentials cr JOIN auth_identities i ON i.id=cr.identity_id WHERE i.issuer='email' AND i.app_namespace='synthetic' AND i.subject_digest=%s AND i.status='active' AND cr.status='active' AND cr.kind='password'",(target,)).fetchone()
        verified=self._verify_password(credential['secret_digest'] if credential else self.dummy,password)
        if not verified or not credential or normalized is None:
            with transaction() as c:
                now = self._login_guard(c, target)
                c.execute("INSERT INTO auth_rate_attempts(target_digest,purpose,kind,occurred_at) "
                          "VALUES (%s,'password_login','password_failed',%s)", (target,now))
            raise Rejected('AUTH_REQUIRED', 401)
        with transaction() as c:
            self._login_guard(c,target)
            p=c.execute('SELECT * FROM principals WHERE id=%s FOR UPDATE',(credential['principal_id'],)).fetchone()
            current=c.execute('SELECT * FROM auth_credentials WHERE id=%s FOR UPDATE',(credential['id'],)).fetchone()
            identity=c.execute('SELECT * FROM auth_identities WHERE id=%s FOR UPDATE',(credential['identity_id'],)).fetchone()
            if not current or not p or not identity or p['kind']!='user' or p['status']!='active' or identity['status']!='active' or current['status']!='active' or current['revision']!=credential['revision'] or bytes(current['secret_digest'])!=bytes(credential['secret_digest']):raise Rejected('AUTH_REQUIRED',401)
            now=self.clock()
            device=c.execute("INSERT INTO devices(principal_id,device_key,label,platform,last_seen_at) VALUES(%s,%s,'此设备','web',%s) RETURNING id",(p['id'],secret(),now)).fetchone()['id']
            session=c.execute("INSERT INTO auth_sessions(principal_id,device_id,audience,identity_id,auth_epoch,permission_epoch,authenticated_at,expires_at,status,last_activity_at) VALUES(%s,%s,'user',%s,%s,%s,%s,%s,'active',%s) RETURNING *",(p['id'],device,identity['id'],p['auth_epoch'],p['permission_epoch'],now,now+timedelta(days=30),now)).fetchone()
            return self._tokens(c,p,session,now)
    def _access(self,c,token):
        digest=self.secrets.digest('access',token)
        locator=c.execute('SELECT principal_id,session_id FROM access_credentials WHERE token_digest=%s',(digest,)).fetchone()
        if not locator:raise Rejected('AUTH_REQUIRED',401)
        p=c.execute('SELECT * FROM principals WHERE id=%s FOR UPDATE',(locator['principal_id'],)).fetchone()
        s=c.execute('SELECT * FROM auth_sessions WHERE id=%s FOR UPDATE',(locator['session_id'],)).fetchone()
        a=c.execute('SELECT * FROM access_credentials WHERE token_digest=%s',(digest,)).fetchone();now=self.clock();self._check(p,s,now)
        if a['revoked_at'] or a['expires_at']<=now or a['audience']!='user' or a['auth_epoch']!=p['auth_epoch'] or a['permission_epoch']!=p['permission_epoch']:raise Rejected('AUTH_REQUIRED',401)
        c.execute('UPDATE auth_sessions SET last_activity_at=GREATEST(last_activity_at,%s) WHERE id=%s',(now,s['id']))
        return p,s,now
    def list(self,token):
        with transaction() as c:
            p,s,now=self._access(c,token)
            rows=c.execute('SELECT * FROM auth_sessions WHERE principal_id=%s ORDER BY id',(p['id'],)).fetchall()
            return {'items':[{'id':str(r['id']),'authenticated_at':r['authenticated_at'].isoformat(),'expires_at':self._deadline(r).isoformat(),'status':'revoked' if r['status']=='revoked' else 'expired' if self._deadline(r)<=now else r['status'],'revision':str(r['revision'])} for r in rows]}
    def refresh(self,refresh,csrf,cookie_csrf):
        if not csrf or not cookie_csrf or not self.secrets.equal(csrf.encode(),cookie_csrf.encode()):raise Rejected('AUTH_REQUIRED',401)
        error=None;result=None
        with transaction() as c:
            digest=self.secrets.digest('refresh',refresh)
            locator=c.execute('SELECT principal_id,session_id FROM refresh_credentials WHERE token_digest=%s',(digest,)).fetchone()
            if not locator:raise Rejected('AUTH_REQUIRED',401)
            p=c.execute('SELECT * FROM principals WHERE id=%s FOR UPDATE',(locator['principal_id'],)).fetchone()
            s=c.execute('SELECT * FROM auth_sessions WHERE id=%s FOR UPDATE',(locator['session_id'],)).fetchone()
            r=c.execute('SELECT * FROM refresh_credentials WHERE token_digest=%s FOR UPDATE',(digest,)).fetchone();now=self.clock();self._check(p,s,now)
            binding = self.secrets.digest('csrf', [str(s['id']), refresh, csrf])
            if r['revoked_at'] or not self.secrets.equal(r['csrf_digest'], binding):
                raise Rejected('AUTH_REQUIRED', 401)
            if r['consumed_at']:
                self._revoke(c, p, s, now, str(uuid4()))
                error = Rejected('AUTH_REQUIRED', 401)
            elif r['expires_at'] <= now or not s['csrf_digest'] or not self.secrets.equal(s['csrf_digest'], binding):
                raise Rejected('AUTH_REQUIRED', 401)
            else:
                c.execute('UPDATE refresh_credentials SET consumed_at=%s WHERE id=%s',(now,r['id']))
                c.execute('UPDATE auth_sessions SET last_activity_at=GREATEST(last_activity_at,%s) WHERE id=%s',(now,s['id']))
                s['last_activity_at']=max(s['last_activity_at'],now)
                result=self._tokens(c,p,s,now,r['id'],r['family_id'])
        if error:raise error
        return result
    def _revoke(self,c,p,s,now,key):
        c.execute("UPDATE auth_sessions SET status='revoked',revoked_at=%s,csrf_digest=NULL,revision=revision+1 WHERE id=%s",(now,s['id']))
        c.execute('UPDATE refresh_credentials SET revoked_at=%s WHERE session_id=%s AND revoked_at IS NULL',(now,s['id']))
        c.execute('UPDATE access_credentials SET revoked_at=%s WHERE session_id=%s AND revoked_at IS NULL',(now,s['id']))
        receipt=c.execute("INSERT INTO command_receipts(actor_id,command_key,idempotency_key,request_hash,result_state,aggregate_ref,new_revision,completed_at) VALUES(%s,'identity.session.revoke',%s,%s,'completed',%s,%s,%s) RETURNING id",(p['id'],key,self.secrets.digest('command',[str(s['id']),str(s['revision'])]),s['id'],s['revision']+1,now)).fetchone()['id']
        event=uuid4()
        c.execute("INSERT INTO domain_outbox(event_id,producer_domain,event_type,schema_version,aggregate_kind,aggregate_id,aggregate_revision,owner_scope_ref,receipt_id,payload,occurred_at,publish_state) VALUES(%s,'identity','SessionRevoked',1,'session',%s,%s,%s,%s,%s,%s,'pending')",(event,s['id'],s['revision']+1,p['id'],receipt,Jsonb({'session_id':str(s['id']),'auth_epoch':str(p['auth_epoch'])}),now))
        return {'receipt':{'receipt_id':str(receipt),'result_state':'completed','new_revision':str(s['revision']+1),'event_ids':[str(event)]},'data':{'revoked':True}}
    def revoke(self,token,target,revision,key):
        result, _ = self.revoke_for_client(token, target, revision, key)
        return result

    def revoke_for_client(self,token,target,revision,key,*,refresh_cookie=None):
        if not isinstance(key, str) or not 1 <= len(key) <= 128:
            raise Rejected('VALIDATION_FAILED', 422)
        with transaction() as c:
            # Principal guard serializes all this subject's security operations.
            p,caller,now=self._access(c,token)
            s=c.execute('SELECT * FROM auth_sessions WHERE id=%s AND principal_id=%s FOR UPDATE',(target,p['id'])).fetchone()
            if not s:raise Rejected('RESOURCE_NOT_FOUND',404)
            # A different tab can log into another session after this tab obtained its access token.
            clear_cookies = False
            if s['id'] == caller['id'] and refresh_cookie:
                digest = self.secrets.digest('refresh', refresh_cookie)
                clear_cookies = c.execute(
                    'SELECT 1 FROM refresh_credentials WHERE session_id=%s AND token_digest=%s',
                    (s['id'], digest),
                ).fetchone() is not None
            receipt = c.execute("SELECT id,request_hash,new_revision FROM command_receipts WHERE actor_id=%s AND command_key='identity.session.revoke' AND idempotency_key=%s",
                                (p['id'], key)).fetchone()
            if receipt:
                request_hash = self.secrets.digest('command', [str(s['id']), str(revision)])
                if not self.secrets.equal(receipt['request_hash'], request_hash):
                    raise Rejected('IDEMPOTENCY_MISMATCH', 409)
                events = c.execute('SELECT event_id FROM domain_outbox WHERE receipt_id=%s ORDER BY id',
                                   (receipt['id'],)).fetchall()
                return {'receipt': {'receipt_id': str(receipt['id']), 'result_state': 'completed',
                                    'new_revision': str(receipt['new_revision']),
                                    'event_ids': [str(row['event_id']) for row in events]},
                        'data': {'revoked': True}}, clear_cookies
            if str(s['revision'])!=str(revision):raise Rejected('REVISION_CONFLICT',409)
            if s['status']=='revoked':raise Rejected('STATE_CONFLICT',409)
            return self._revoke(c,p,s,now,key), clear_cookies
