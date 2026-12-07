import re
from datetime import timedelta
from .challenges import Rejected
from .database import transaction
from .security import secret

class Registration:
    def __init__(self,challenges):
        self.challenges=challenges;self.secrets=challenges.secrets;self.clock=challenges.clock
    def _lineage(self,c,ticket,expected):
        locator=c.execute('SELECT challenge_id,intent_id FROM purpose_tickets WHERE ticket_digest=%s',(self.secrets.digest('ticket',ticket),)).fetchone()
        if not locator:raise Rejected('AUTH_REQUIRED',401)
        # Proof rows precede target and policy guards in the contract lock order.
        if locator['intent_id']:
            c.execute('SELECT id FROM registration_intents WHERE id=%s FOR UPDATE',(locator['intent_id'],)).fetchone()
        challenge=c.execute('SELECT * FROM verification_challenges WHERE id=%s FOR UPDATE',(locator['challenge_id'],)).fetchone()
        row=c.execute('SELECT * FROM purpose_tickets WHERE ticket_digest=%s FOR UPDATE',(self.secrets.digest('ticket',ticket),)).fetchone()
        self.challenges._guards(c,challenge['target_digest'],challenge['purpose'])
        now=self.clock()
        active=c.execute('SELECT active_challenge_id FROM auth_target_guards WHERE target_digest=%s AND purpose=%s',(challenge['target_digest'],challenge['purpose'])).fetchone()
        if now>=row['expires_at'] or now>=challenge['expires_at']:raise Rejected('PROOF_EXPIRED',410)
        if row['purpose']!=expected or row['revoked_at'] or row['audience']!='user' or active['active_challenge_id']!=challenge['id'] or challenge['status']!='verified':raise Rejected('STATE_CONFLICT',409)
        if bytes(row['verified_identity_digest'])!=bytes(challenge['target_digest']) or row['policy_version']!=challenge['policy_version']:raise Rejected('STATE_CONFLICT',409)
        binding = [str(challenge['id'])]
        if row['intent_id']:
            binding.append(str(row['intent_id']))
        binding.extend([bytes(challenge['target_digest']).hex(), row['policy_version'], 'user'])
        if not self.secrets.equal(row['binding_hash'], self.secrets.digest('ticket', binding)):
            raise Rejected('AUTH_REQUIRED', 401)
        policy=c.execute('SELECT * FROM auth_registration_policy_guard FOR UPDATE').fetchone()
        if not policy or not policy['registration_open'] or policy['current_policy_version']!=row['policy_version']:raise Rejected('FEATURE_NOT_READY',503)
        return row,challenge,policy,now
    def intent(self,ticket):
        with transaction() as c:
            row,challenge,policy,now=self._lineage(c,ticket,'registration_verify')
            if row['consumed_at']:raise Rejected('STATE_CONFLICT',409)
            if c.execute("SELECT id FROM auth_identities WHERE issuer='email' AND app_namespace='synthetic' AND subject_digest=%s",(row['verified_identity_digest'],)).fetchone():raise Rejected('STATE_CONFLICT',409)
            expires=min(now+timedelta(seconds=600),challenge['expires_at'])
            intent=c.execute("INSERT INTO registration_intents(challenge_id,verified_identity_digest,policy_version,status,expires_at) VALUES(%s,%s,%s,'challenge_verified',%s) RETURNING id",(row['challenge_id'],row['verified_identity_digest'],row['policy_version'],expires)).fetchone()['id']
            proof=secret();binding=[str(challenge['id']),str(intent),bytes(row['verified_identity_digest']).hex(),row['policy_version'],'user']
            c.execute("INSERT INTO purpose_tickets(ticket_digest,purpose,challenge_id,intent_id,verified_identity_digest,audience,issued_at,expires_at,policy_version,binding_hash) VALUES(%s,'registration_confirm',%s,%s,%s,'user',%s,%s,%s,%s)",(self.secrets.digest('ticket',proof),row['challenge_id'],intent,row['verified_identity_digest'],now,expires,row['policy_version'],self.secrets.digest('ticket',binding)))
            c.execute('UPDATE purpose_tickets SET consumed_at=%s WHERE id=%s',(now,row['id']))
            return {'intent_id':str(intent),'state':'challenge_verified','expires_at':expires.isoformat(),'intent_ticket':proof}
    def legal(self, limit=50, cursor=None):
        if not 1 <= limit <= 100 or (cursor is not None and not re.fullmatch(r'[0-9a-f-]{36}\.[a-f0-9]{64}', cursor)):
            raise Rejected('VALIDATION_FAILED', 422)
        with transaction() as connection:
            # The policy guard and its published set share a single statement snapshot.
            rows = connection.execute("""
                SELECT p.id AS policy_id, p.active_legal_set_version AS set_version,
                       d.id, d.document_key, d.version, d.content_ref, d.published_at
                FROM auth_registration_policy_guard p
                LEFT JOIN legal_documents d ON p.active_legal_ids ? d.id::text
                    AND d.status='published' AND d.published_at IS NOT NULL
                ORDER BY d.document_key,d.id
            """).fetchall()
        if not rows:
            raise Rejected('FEATURE_NOT_READY', 503)
        docs = [row for row in rows if row['id'] is not None]
        ids = [str(row['id']) for row in docs]
        snapshot = self.secrets.digest('command', ['legal-set', str(rows[0]['policy_id']),
                                       rows[0]['set_version'], ids]).hex()
        offset = 0
        if cursor is not None:
            previous, signature = cursor.split('.')
            expected = self.secrets.digest('command', ['legal-page', snapshot, previous]).hex()
            if not self.secrets.equal(signature.encode(), expected.encode()) or previous not in ids:
                raise Rejected('VALIDATION_FAILED', 422)
            offset = ids.index(previous) + 1
        items = []
        for row in docs[offset:offset + limit]:
            ref = row['content_ref']
            if not re.fullmatch(r'(?:/legal/[A-Za-z0-9_-]+|synthetic:[A-Za-z0-9_-]+:[0-9]+)', ref):
                raise Rejected('FEATURE_NOT_READY', 503)
            items.append({'id': str(row['id']), 'document_key': row['document_key'],
                          'version': str(row['version']), 'content_ref': ref,
                          'published_at': row['published_at'].isoformat()})
        following = None
        if offset + limit < len(docs):
            previous = items[-1]['id']
            following = previous + '.' + self.secrets.digest('command', ['legal-page', snapshot, previous]).hex()
        return {'items': items, 'next_cursor': following}

    def confirm(self,intent_id,payload,key,kdf):
        from .security import password,secret
        from uuid import uuid4
        from psycopg.types.json import Jsonb
        if 'invite_code' in payload:raise Rejected('FEATURE_NOT_READY',503)
        if not key or len(key)>128:raise Rejected('VALIDATION_FAILED',422)
        try:
            normalized=password(payload['new_password'])
            documents=payload['accepted_document_ids']
            if not documents or len(set(documents))!=len(documents):raise ValueError()
            encoded=kdf.hash(normalized)
        except (ValueError,KeyError,TypeError):raise Rejected('VALIDATION_FAILED',422) from None
        with transaction() as c:
            proof,challenge,policy,now=self._lineage(c,payload['intent_ticket'],'registration_confirm')
            request_hash=self.secrets.digest('command',{'intent':str(intent_id),'password':normalized,'documents':sorted(documents),'policy':policy['current_policy_version']})
            if str(proof['intent_id'])!=str(intent_id):raise Rejected('AUTH_REQUIRED',401)
            intent=c.execute('SELECT * FROM registration_intents WHERE id=%s',(intent_id,)).fetchone()
            if intent['expires_at']<=now:raise Rejected('PROOF_EXPIRED',410)
            if intent['status']=='created':
                if intent['confirm_key']!=key or not self.secrets.equal(intent['confirm_hash'],request_hash):raise Rejected('IDEMPOTENCY_MISMATCH',409)
                principal=c.execute('SELECT p.* FROM principals p JOIN accounts a ON a.principal_id=p.id WHERE a.id=%s FOR UPDATE OF p',(intent['account_id'],)).fetchone()
                if not principal or principal['status']!='active':raise Rejected('AUTH_REQUIRED',401)
                return {'account_id':str(intent['account_id']),'login_required':True}
            if proof['consumed_at'] or intent['status']!='challenge_verified':raise Rejected('STATE_CONFLICT',409)
            if set(documents)!=set(policy['active_legal_ids']):raise Rejected('STATE_CONFLICT',409)
            valid=c.execute("SELECT id FROM legal_documents WHERE id=ANY(%s::uuid[]) AND status='published' AND published_at IS NOT NULL",(documents,)).fetchall()
            if len(valid)!=len(documents):raise Rejected('STATE_CONFLICT',409)
            if c.execute("SELECT id FROM auth_identities WHERE issuer='email' AND app_namespace='synthetic' AND subject_digest=%s",(proof['verified_identity_digest'],)).fetchone():raise Rejected('STATE_CONFLICT',409)
            principal=c.execute("INSERT INTO principals(kind,status,auth_epoch,permission_epoch) VALUES('user','active',0,0) RETURNING id").fetchone()['id']
            account=c.execute("INSERT INTO accounts(principal_id,public_handle,status,registered_at,deletion_state) VALUES(%s,%s,'active',%s,'none') RETURNING id",(principal,'u_'+secret()[:20],now)).fetchone()['id']
            identity=c.execute("INSERT INTO auth_identities(principal_id,provider_key,issuer,app_namespace,subject_digest,status,verified_at,normalization_version) VALUES(%s,'email_password','email','synthetic',%s,'active',%s,%s) RETURNING id",(principal,proof['verified_identity_digest'],now,challenge['normalization_version'])).fetchone()['id']
            c.execute("INSERT INTO auth_credentials(principal_id,identity_id,kind,secret_digest,status,metadata) VALUES(%s,%s,'password',%s,'active',%s)",(principal,identity,encoded,Jsonb({'kdf_version':'argon2id-v1'})))
            for doc in documents:c.execute("INSERT INTO legal_acceptances(principal_id,document_id,accepted_at,method,intent_id) VALUES(%s,%s,%s,'explicit',%s)",(principal,doc,now,intent_id))
            receipt=c.execute("INSERT INTO command_receipts(actor_id,command_key,idempotency_key,request_hash,result_state,aggregate_ref,new_revision,receipt_payload,completed_at) VALUES(%s,'identity.registration.confirm',%s,%s,'completed',%s,0,%s,%s) RETURNING id",(principal,key,request_hash,account,Jsonb({'account_id':str(account),'login_required':True}),now)).fetchone()['id']
            c.execute("UPDATE registration_intents SET status='created',account_id=%s,confirmed_at=%s,confirmation_receipt_id=%s,confirm_key=%s,confirm_hash=%s WHERE id=%s",(account,now,receipt,key,request_hash,intent_id))
            c.execute('UPDATE purpose_tickets SET consumed_at=%s WHERE id=%s',(now,proof['id']))
            c.execute("INSERT INTO domain_outbox(event_id,producer_domain,event_type,schema_version,aggregate_kind,aggregate_id,aggregate_revision,owner_scope_ref,receipt_id,payload,occurred_at,publish_state) VALUES(%s,'identity','AccountCreated',1,'account',%s,0,%s,%s,%s,%s,'pending')",(uuid4(),account,principal,receipt,Jsonb({'account_id':str(account),'registration_policy_version':str(policy['current_policy_version'])}),now))
            return {'account_id':str(account),'login_required':True}
