import os, pathlib, tempfile, subprocess, sys, json
ROOT=pathlib.Path('/workspace/yanshi-live-fixes')
state=pathlib.Path(tempfile.mkdtemp(prefix='yanshi-live-loop-'))
os.environ.update(DATABASE_URL='sqlite:///'+str(state/'synthetic.sqlite'), JWT_SECRET='synthetic-loop-jwt-'+'x'*64, AI_KEY_ENC_SECRET='synthetic-loop-ai-'+'y'*64, ENVIRONMENT='test', ADMIN_EMAIL='operator@example.invalid', ADMIN_PASSWORD='SyntheticOperator2028', MAIL_CONSOLE='true', MAIL_DIRECTORY=str(state/'mail'), IMAGE_DIRECTORY=str(state/'uploads'), PUBLIC_ORIGIN='http://127.0.0.1:3100', CORS_ORIGINS='http://127.0.0.1:3100', VOLC_API_KEY='', SMTP_PASSWORD='', QINIU_ACCESS_KEY='', QINIU_SECRET_KEY='', AUTH_PASSWORD_ONLY='true', REGISTRATION_OPEN='false')
os.chdir(ROOT/'server')
assert not pathlib.Path('.env').exists(), 'Unexpected local env file'
sys.path.insert(0,str(ROOT/'server'))
subprocess.run([sys.executable,'-m','alembic','upgrade','head'],check=True)
from app.main import create_app
from app.config import Settings
from app.seed import seed
from app.models import User
from app.services.security import hash_password
from starlette.staticfiles import StaticFiles
from starlette.exceptions import HTTPException
from starlette.responses import FileResponse
app=create_app(Settings(_env_file=None))
with app.state.session_factory() as db:
 seed(db,app.state.settings,echo=lambda *a:None)
 for name in ['alpha','beta']:
  db.add(User(email=name+'@example.invalid',password_hash=hash_password('SyntheticMember2028'),nickname='验收'+name,role='member',exam_date='2027-12-25',target_school='fudan',onboarding_state='done'))
 db.commit()
class SPA(StaticFiles):
 async def get_response(self,path,scope):
  try:return await super().get_response(path,scope)
  except HTTPException as e:
   if e.status_code==404 and not path.startswith(('api/','health')):return FileResponse(ROOT/'web/dist/index.html')
   raise
app.mount('/',SPA(directory=ROOT/'web/dist',html=True))
pathlib.Path('/tmp/yanshi-live-loop-state.json').write_text(json.dumps({'state':str(state),'url':'http://127.0.0.1:3100','source':subprocess.check_output(['git','rev-parse','HEAD'],cwd=ROOT,text=True).strip()}))
import uvicorn
uvicorn.run(app,host='127.0.0.1',port=3100,log_level='warning',access_log=False)
