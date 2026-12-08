from ipaddress import ip_address
from datetime import datetime,timedelta,timezone
from uuid import uuid4
from .database import transaction
from .security import normalize_email, NORMALIZATION_VERSION, otp

class Rejected(Exception):
    def __init__(self,code,status,retry_after=None):
        self.code=code;self.status=status;self.retry_after=retry_after
        super().__init__(code)

class Challenges:
    def __init__(self,secrets,adapter,clock=None,*,network_sends_per_minute=60):
        if type(network_sends_per_minute) is not int or network_sends_per_minute < 1:
            raise ValueError('Positive synthetic network budget required')
        self.network_sends_per_minute = network_sends_per_minute
        self.secrets=secrets;self.adapter=adapter
        self.clock=clock or (lambda:datetime.now(timezone.utc))

    def _guards(self,c,target,purpose):
        for purpose_key in ['__all__',purpose]:
            c.execute('INSERT INTO auth_target_guards(target_digest,purpose,normalization_version) VALUES(%s,%s,%s) ON CONFLICT(target_digest,purpose) DO NOTHING',(target,purpose_key,NORMALIZATION_VERSION))
            c.execute('SELECT id FROM auth_target_guards WHERE target_digest=%s AND purpose=%s FOR UPDATE',(target,purpose_key)).fetchone()

    def issue(self,payload,key,*,peer=None):
        try:
            address = ip_address(peer)
            peer_key = str(getattr(address, 'ipv4_mapped', None) or address)
        except ValueError:
            # In-process transports without a socket address share one bucket.
            peer_key = 'local-transport'
        bucket = self.secrets.digest('target', ['issue-network-v1', peer_key])
        if payload.get('purpose')!='registration' or payload.get('channel')!='email':
            raise Rejected('FEATURE_NOT_READY',503)
        if not isinstance(key,str) or not 1<=len(key)<=128:
            raise Rejected('VALIDATION_FAILED',422)
        try:normalized=normalize_email(payload['target'])
        except (ValueError,KeyError,TypeError):raise Rejected('VALIDATION_FAILED',422) from None
        target=self.secrets.digest('target',[NORMALIZATION_VERSION,normalized]);purpose='registration'
        request_hash=self.secrets.digest('command',{'target':normalized,'purpose':purpose,'channel':'email'})
        code=None; challenge_id=None
        with transaction() as c:
            self._guards(c,target,purpose)
            # Serialize reservations across different targets sharing a network.
            c.execute('SELECT pg_advisory_xact_lock(%s::bigint)', (int.from_bytes(bucket[:8], 'big', signed=True),))
            now=self.clock()
            provider=c.execute("SELECT v.id FROM auth_providers p JOIN auth_provider_versions v ON v.provider_id=p.id AND v.version=p.active_version WHERE p.provider_key='email_otp' AND p.status='active' AND v.readiness='test_ready'").fetchone()
            if not provider or self.adapter.healthy is not True:raise Rejected('FEATURE_NOT_READY',503)
            policy = self._policy(c)
            receipt=c.execute('SELECT * FROM preauth_issue_receipts WHERE target_digest=%s AND purpose=%s AND idempotency_key=%s',(target,purpose,key)).fetchone()
            if receipt:
                if not self.secrets.equal(receipt['request_hash'],request_hash):raise Rejected('IDEMPOTENCY_MISMATCH',409)
                return self._projection(c,receipt['challenge_id'])
            network = c.execute(
                "SELECT count(*) AS n, min(occurred_at) AS first FROM auth_rate_attempts "
                "WHERE target_digest=%s AND kind='network_issue' AND occurred_at>%s AND occurred_at<=%s",
                (bucket, now - timedelta(seconds=60), now)
            ).fetchone()
            if network['n'] >= self.network_sends_per_minute:
                from math import ceil
                remaining = (network['first'] + timedelta(seconds=60) - now).total_seconds()
                raise Rejected('RATE_LIMITED', 429, max(1, ceil(remaining)))
            attempts=c.execute("SELECT occurred_at FROM auth_rate_attempts WHERE target_digest=%s AND kind='issue' AND occurred_at>%s AND occurred_at<=%s ORDER BY occurred_at DESC",(target,now-timedelta(days=1),now)).fetchall()
            if attempts and now-attempts[0]['occurred_at']<timedelta(seconds=60):raise Rejected('RATE_LIMITED',429,60)
            if len(attempts)>=10 or sum(a['occurred_at']>now-timedelta(hours=1) for a in attempts)>=5:raise Rejected('RATE_LIMITED',429,3600)
            challenge_id=uuid4();code=otp();expires=now+timedelta(seconds=300)
            digest=self.secrets.digest('otp',[str(challenge_id),target.hex(),purpose,policy,code])
            c.execute("INSERT INTO verification_challenges(id,purpose,channel_key,target_digest,challenge_digest,status,attempts,policy_version,issued_at,expires_at,normalization_version) VALUES(%s,%s,'email',%s,%s,'issued',0,%s,%s,%s,%s)",(challenge_id,purpose,target,digest,policy,now,expires,NORMALIZATION_VERSION))
            c.execute("INSERT INTO verification_deliveries(challenge_id,provider_version_id,attempt_no,status,requested_at) VALUES(%s,%s,1,'delivery_pending',%s)",(challenge_id,provider['id'],now))
            c.execute("INSERT INTO auth_rate_attempts(target_digest,purpose,challenge_id,kind,occurred_at) VALUES(%s,%s,%s,'issue',%s)",(target,purpose,challenge_id,now))
            c.execute("INSERT INTO auth_rate_attempts(target_digest,purpose,challenge_id,kind,occurred_at) VALUES(%s,%s,%s,'network_issue',%s)",(bucket,purpose,challenge_id,now))
            c.execute('UPDATE auth_target_guards SET active_challenge_id=%s WHERE target_digest=%s AND purpose=%s',(challenge_id,target,purpose))
            c.execute('INSERT INTO preauth_issue_receipts(target_digest,purpose,idempotency_key,request_hash,challenge_id,expires_at) VALUES(%s,%s,%s,%s,%s,%s)',(target,purpose,key,request_hash,challenge_id,expires))
        # The send intent and reservation are committed before the process-only callback.
        try:
            self.adapter.send(str(challenge_id),normalized,code)
            state='delivered'
        except Exception:
            state='delivery_unknown'
        finally:
            code=None
        with transaction() as c:
            c.execute('UPDATE verification_deliveries SET status=%s,delivered_at=%s WHERE challenge_id=%s',(state,self.clock() if state=='delivered' else None,challenge_id))
            return self._projection(c,challenge_id)

    @staticmethod
    def _policy(connection):
        row = connection.execute(
            'SELECT current_policy_version,registration_open FROM auth_registration_policy_guard FOR SHARE'
        ).fetchone()
        if not row or not row['registration_open']:
            raise Rejected('FEATURE_NOT_READY', 503)
        return row['current_policy_version']

    def _projection(self,c,challenge_id):
        r=c.execute('SELECT c.id,c.expires_at,d.status FROM verification_challenges c JOIN verification_deliveries d ON d.challenge_id=c.id WHERE c.id=%s ORDER BY d.attempt_no DESC LIMIT 1',(challenge_id,)).fetchone()
        return {'challenge_id':str(r['id']),'expires_at':r['expires_at'].isoformat(),'state':r['status']}

    def verify(self,challenge_id,proof):
        from .security import secret
        if not isinstance(proof,str) or len(proof)!=6 or not proof.isascii() or not proof.isdigit():
            raise Rejected('VALIDATION_FAILED',422)
        error=None;result=None
        with transaction() as c:
            row=c.execute('SELECT * FROM verification_challenges WHERE id=%s FOR UPDATE',(challenge_id,)).fetchone()
            if not row:raise Rejected('AUTH_REQUIRED',401)
            self._guards(c,row['target_digest'],row['purpose']);now=self.clock()
            active=c.execute('SELECT active_challenge_id FROM auth_target_guards WHERE target_digest=%s AND purpose=%s',(row['target_digest'],row['purpose'])).fetchone()
            if row['expires_at']<=now:raise Rejected('PROOF_EXPIRED',410)
            if active['active_challenge_id']!=row['id'] or row['status']!='issued':raise Rejected('STATE_CONFLICT',409)
            if row['purpose']!='registration' or row['policy_version']!=self._policy(c):raise Rejected('STATE_CONFLICT',409)
            count=c.execute("SELECT count(*) AS n FROM auth_rate_attempts WHERE target_digest=%s AND purpose=%s AND kind='wrong' AND occurred_at>%s AND occurred_at<=%s",(row['target_digest'],row['purpose'],now-timedelta(minutes=15),now)).fetchone()['n']
            if count>=5:raise Rejected('RATE_LIMITED',429,900)
            digest=self.secrets.digest('otp',[str(row['id']),bytes(row['target_digest']).hex(),row['purpose'],row['policy_version'],proof])
            if not self.secrets.equal(row['challenge_digest'],digest):
                c.execute("INSERT INTO auth_rate_attempts(target_digest,purpose,challenge_id,kind,occurred_at) VALUES(%s,%s,%s,'wrong',%s)",(row['target_digest'],row['purpose'],row['id'],now))
                c.execute("UPDATE verification_challenges SET attempts=attempts+1,status=CASE WHEN attempts+1>=5 THEN 'locked' ELSE status END WHERE id=%s",(row['id'],))
                error=Rejected('AUTH_REQUIRED',401)
            else:
                token=secret();expires=min(now+timedelta(seconds=300),row['expires_at'])
                binding=[str(row['id']),bytes(row['target_digest']).hex(),row['policy_version'],'user']
                c.execute("INSERT INTO purpose_tickets(ticket_digest,purpose,challenge_id,verified_identity_digest,audience,issued_at,expires_at,policy_version,binding_hash) VALUES(%s,'registration_verify',%s,%s,'user',%s,%s,%s,%s)",(self.secrets.digest('ticket',token),row['id'],row['target_digest'],now,expires,row['policy_version'],self.secrets.digest('ticket',binding)))
                c.execute("UPDATE verification_challenges SET status='verified',verified_at=%s WHERE id=%s",(now,row['id']))
                result={'verification_ticket':token,'expires_at':expires.isoformat()}
        # A business rejection is raised only after the failure-budget transaction commits.
        if error:raise error
        return result
