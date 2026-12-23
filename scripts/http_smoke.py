"""Run a fresh Uvicorn instance and exercise HTTP routes (no browser dependency)."""
import os, socket, subprocess, sys, tempfile, time
from pathlib import Path
import httpx


def run():
    with tempfile.TemporaryDirectory() as tmp:
        with socket.socket() as sock:
            sock.bind(('127.0.0.1',0)); port=sock.getsockname()[1]
        env={**os.environ,'INFRAPLAN_MODE':'offline','INFRAPLAN_DB':str(Path(tmp)/'http.sqlite')}
        with open(Path(tmp)/'server.log','w+') as log:
            server=subprocess.Popen([sys.executable,'-m','uvicorn','infraplan.api:app','--host','127.0.0.1','--port',str(port)],env=env,stdout=log,stderr=log)
            try:
                with httpx.Client(base_url=f'http://127.0.0.1:{port}',timeout=60,trust_env=False) as c:
                    for _ in range(100):
                        try:
                            if c.get('/health').status_code==200: break
                        except httpx.HTTPError: time.sleep(.1)
                    else:
                        log.seek(0);raise RuntimeError(log.read())
                    assert 'InfraPlan' in c.get('/').text
                    assert c.get('/static/app.js').status_code==200
                    r=c.post('/api/plans',json={});r.raise_for_status();data=r.json();assert len(data['result']['plans'])==4
                    id=data['id']; assert c.get(f'/api/plans/{id}').json()['hash']==data['hash']
                    report=c.get(f'/api/plans/{id}/balanced/report.xlsx');assert report.status_code==200 and report.content.startswith(b'PK')
                    vendor=next(iter(data['result']['plans']['balanced']['vendors']));r=c.post(f'/api/plans/{id}/balanced/simulate',json={'unavailable':vendor});assert r.json()['shortage']>0
                    r=c.post('/api/replan',json={'previous_id':id,'request':data['request']});r.raise_for_status();assert r.json()['result']['plans']['replan']['changes']==0
            finally:
                server.terminate()
                try:server.wait(timeout=5)
                except subprocess.TimeoutExpired:server.kill();server.wait()
    print('HTTP smoke passed (FastAPI)')

if __name__=='__main__': run()
