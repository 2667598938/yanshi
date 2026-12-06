"""HTTP interface for the isolated synthetic identity service."""
import json
from pathlib import Path
from uuid import UUID, uuid4
from fastapi import FastAPI,Request
from fastapi.responses import JSONResponse
from fastapi.exceptions import RequestValidationError
from jsonschema import Draft202012Validator,FormatChecker
from .challenges import Rejected
from .database import transaction
from .sessions import Sessions
from .security import PasswordKDF, KDFBusy
from starlette.concurrency import run_in_threadpool

def create_app(challenges,registration,origin,environment='synthetic'):
    if environment!='synthetic' or not origin.startswith('https://'):
        raise RuntimeError('Synthetic HTTPS origin required')
    spec=Path(__file__).resolve().parents[3] / 'docs/specification-baseline/review-archives/R1-01A-admission/contracts/ten-operation-contracts.candidate.json'
    contracts={r['operation_id']:r for r in json.loads(spec.read_text())['operations']}
    kdf = PasswordKDF()
    sessions = Sessions(challenges.secrets, kdf, challenges.clock)
    app=FastAPI(docs_url=None,redoc_url=None,openapi_url=None)
    @app.middleware('http')
    async def boundary(request,call_next):
        if request.method not in ['GET','HEAD']:
            if request.headers.get('origin')!=origin:
                return problem('AUTH_REQUIRED',401)
            if request.headers.get('content-type','').split(';')[0].strip()!='application/json':
                return problem('VALIDATION_FAILED',422)
        response=await call_next(request)
        response.headers['Cache-Control']='no-store'
        response.headers['Referrer-Policy']='no-referrer'
        response.headers['X-Content-Type-Options']='nosniff'
        return response
    def problem(code,status,retry_after=None):
        headers={'Cache-Control':'no-store','Referrer-Policy':'no-referrer'}
        if retry_after:headers['Retry-After']=str(retry_after)
        return JSONResponse({'type':'urn:yanshi:problem:'+code.lower(),'title':code,'status':status,'code':code,'trace_id':str(uuid4()),'retryable':code in {'RATE_LIMITED','SERVICE_UNAVAILABLE'}},status_code=status,media_type='application/problem+json',headers=headers)
    @app.exception_handler(RequestValidationError)
    async def invalid_request(request, error):
        return problem('VALIDATION_FAILED', 422)
    @app.exception_handler(KDFBusy)
    async def capacity_exhausted(request, error):
        return problem('SERVICE_UNAVAILABLE', 503, 1)
    @app.exception_handler(Rejected)
    async def rejected(request,error):return problem(error.code,error.status,error.retry_after)
    async def payload(request,operation):
        try:
            if int(request.headers.get('content-length','0'))>16384:raise ValueError()
            raw = bytearray()
            async for chunk in request.stream():
                if len(raw) + len(chunk) > 16384:
                    raise ValueError()
                raw.extend(chunk)
            data=json.loads(raw)
            Draft202012Validator(contracts[operation]['request_json_schema'],format_checker=FormatChecker()).validate(data)
            return data
        except Exception:raise Rejected('VALIDATION_FAILED',422) from None
    def response(operation,data):
        Draft202012Validator(contracts[operation]['response_200_json_schema'],format_checker=FormatChecker()).validate(data)
        return data
    @app.get('/api/v1/auth/providers')
    def providers():
        with transaction() as c:
            rows=c.execute('SELECT p.provider_key,p.status,v.readiness FROM auth_providers p LEFT JOIN auth_provider_versions v ON v.provider_id=p.id AND v.version=p.active_version ORDER BY p.provider_key').fetchall()
        items = []
        for row in rows:
            ready = (row['status'] == 'active' and row['readiness'] == 'test_ready'
                     and row['provider_key'] in {'email_otp', 'email_password'})
            if row['provider_key'] == 'email_otp':
                ready = ready and challenges.adapter.healthy is True
            items.append({'provider_key': row['provider_key'], 'readiness': 'test_ready' if ready else 'disabled'})
        return response('identity.providers.list', {'items': items})
    @app.post('/api/v1/auth/challenges')
    async def issue(request:Request):
        data=await payload(request,'identity.challenge.issue')
        return response('identity.challenge.issue',await run_in_threadpool(challenges.issue,data,request.headers.get('idempotency-key'),peer=request.client.host if request.client else None))
    @app.post('/api/v1/auth/challenges/{challenge_id}/verify')
    async def verify(challenge_id:UUID,request:Request):
        data=await payload(request,'identity.challenge.verify')
        return response('identity.challenge.verify',await run_in_threadpool(challenges.verify,challenge_id,data['proof']))
    @app.post('/api/v1/auth/registration-intents')
    async def intent(request:Request):
        data=await payload(request,'identity.registration.intent')
        return response('identity.registration.intent',await run_in_threadpool(registration.intent,data['verification_ticket']))
    @app.post('/api/v1/auth/registration-intents/{intent_id}/confirm')
    async def confirm(intent_id: UUID, request: Request):
        operation = 'identity.registration.confirm'
        data = await payload(request, operation)
        confirmed = await run_in_threadpool(registration.confirm, intent_id, data,
                                            request.headers.get('idempotency-key'), kdf)
        return response(operation, confirmed)
    @app.get('/api/v1/auth/legal-documents')
    def legal(request: Request):
        params = request.query_params
        if set(params) - {'limit', 'cursor'} or len(params.multi_items()) != len(params):
            raise Rejected('VALIDATION_FAILED', 422)
        limit = params.get('limit', '50')
        if not limit.isascii() or not limit.isdecimal() or len(limit) > 3 or not 1 <= int(limit) <= 100:
            raise Rejected('VALIDATION_FAILED', 422)
        return response('identity.legal.list', registration.legal(int(limit), params.get('cursor')))

    refresh_cookie = '__Host-yanshi-refresh'
    csrf_cookie = '__Host-yanshi-csrf'

    def bearer(request):
        scheme, _, value = request.headers.get('authorization', '').partition(' ')
        if scheme.lower() != 'bearer' or not 43 <= len(value) <= 128 or not value.isascii():
            raise Rejected('AUTH_REQUIRED', 401)
        return value

    def token_response(operation, result):
        data, refresh, csrf = result
        outgoing = JSONResponse(response(operation, data))
        outgoing.set_cookie(refresh_cookie, refresh, httponly=True, secure=True, samesite='strict', path='/')
        outgoing.set_cookie(csrf_cookie, csrf, httponly=False, secure=True, samesite='strict', path='/')
        return outgoing

    @app.post('/api/v1/auth/login')
    async def login(request: Request):
        operation = 'identity.login'
        data = await payload(request, operation)
        if 'verification_ticket' in data:
            raise Rejected('FEATURE_NOT_READY', 503)
        return token_response(operation, await run_in_threadpool(sessions.login, data['identifier'], data['password']))

    @app.post('/api/v1/auth/refresh')
    async def refresh(request: Request):
        operation = 'identity.session.refresh'
        await payload(request, operation)
        token = request.cookies.get(refresh_cookie)
        csrf = request.cookies.get(csrf_cookie)
        header = request.headers.get('X-CSRF-Token')
        if not all(isinstance(v,str) and v.isascii() and 43 <= len(v) <= 128 for v in (token, csrf, header)):
            raise Rejected('AUTH_REQUIRED', 401)
        return token_response(operation, await run_in_threadpool(sessions.refresh, token, header, csrf))

    @app.get('/api/v1/me/sessions')
    def list_sessions(request: Request):
        return response('identity.sessions.list', sessions.list(bearer(request)))

    @app.post('/api/v1/me/sessions/{session_id}/revoke')
    async def revoke(session_id: UUID, request: Request):
        operation = 'identity.session.revoke'
        data = await payload(request, operation)
        cookie = request.cookies.get(refresh_cookie)
        if not (cookie and cookie.isascii() and 43 <= len(cookie) <= 128):
            cookie = None
        result, clear_cookies = await run_in_threadpool(sessions.revoke_for_client, bearer(request),
            session_id, data['expected_revision'], request.headers.get('Idempotency-Key'),
            refresh_cookie=cookie)
        outgoing = JSONResponse(response(operation, result))
        if clear_cookies:
            for name, http_only in ((refresh_cookie, True), (csrf_cookie, False)):
                outgoing.delete_cookie(name, path='/', secure=True, httponly=http_only, samesite='strict')
        return outgoing

    return app
