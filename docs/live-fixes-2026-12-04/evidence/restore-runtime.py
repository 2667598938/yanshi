import sys,os,json,pathlib
ROOT=pathlib.Path('/workspace/yanshi-live-fixes');state=pathlib.Path(json.loads(pathlib.Path('/tmp/yanshi-live-loop-state.json').read_text())['state']);assert state.parent==pathlib.Path('/tmp') and state.name.startswith('yanshi-live-loop-')
path=state/'restored/database.sqlite';assert path.is_file()
os.environ.update(DATABASE_URL='sqlite:///'+str(path),JWT_SECRET='synthetic-loop-jwt-'+'x'*64,AI_KEY_ENC_SECRET='synthetic-loop-ai-'+'y'*64,ENVIRONMENT='test',MAIL_CONSOLE='true',MAIL_DIRECTORY=str(state/'restored-mail'),IMAGE_DIRECTORY=str(state/'restored/uploads'),PUBLIC_ORIGIN='http://127.0.0.1:3101',CORS_ORIGINS='http://127.0.0.1:3101',AUTH_PASSWORD_ONLY='true',VOLC_API_KEY='',SMTP_PASSWORD='',QINIU_ACCESS_KEY='',QINIU_SECRET_KEY='')
os.chdir(ROOT/'server');assert not pathlib.Path('.env').exists();sys.path.insert(0,str(ROOT/'server'))
from app.main import create_app
from app.config import Settings
from starlette.staticfiles import StaticFiles
from starlette.exceptions import HTTPException
from starlette.responses import FileResponse
app=create_app(Settings(_env_file=None));dist=pathlib.Path(os.environ.get('SYNTHETIC_WEB_DIST',str(ROOT/'web/dist')))
class SPA(StaticFiles):
 async def get_response(self,path,scope):
  try:return await super().get_response(path,scope)
  except HTTPException as e:
   if e.status_code==404 and not path.startswith(('api/','health')):return FileResponse(dist/'index.html')
   raise
app.mount('/',SPA(directory=dist,html=True))
import uvicorn
uvicorn.run(app,host='127.0.0.1',port=3101,log_level='warning',access_log=False)
