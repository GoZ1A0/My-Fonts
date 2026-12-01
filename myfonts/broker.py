"""Authenticated loopback transport shared by desktop and local agents."""
import json
import os
from pathlib import Path
import secrets
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
import threading
import urllib.request


def endpoint_path():
    profile = os.environ.get('MYFONTS_PROFILE') or str(Path(os.environ.get('APPDATA', Path.home())) / 'myfonts-v1.5')
    profile=Path(profile)
    if not os.environ.get('MYFONTS_PROFILE') and not (profile/'ai-settings.json').exists():
        old=profile.parent/'myfonts'/'ai-settings.json'
        if old.exists():
            import shutil
            profile.mkdir(parents=True,exist_ok=True);shutil.copy2(old,profile/'ai-settings.json')
    return profile / 'engine-endpoint.json'


def request(operation, arguments=None):
    endpoint = json.loads(endpoint_path().read_text(encoding='utf-8'))
    payload = json.dumps({'op': operation, 'args': arguments or {}}).encode()
    message = urllib.request.Request(f'http://127.0.0.1:{endpoint["port"]}/rpc', data=payload,
                                     headers={'Authorization': 'Bearer ' + endpoint['token']})
    with urllib.request.urlopen(message, timeout=120) as response:
        result = json.load(response)
    if 'error' in result:
        raise ValueError(result['error'])
    return result['result']


def serve():
    from .service import Service
    path = endpoint_path()
    path.parent.mkdir(parents=True, exist_ok=True)
    startup_lock = (path.parent / "engine-owner.lock").open("a+b")
    startup_lock.seek(0)
    startup_lock.write(b"0")
    startup_lock.flush()
    startup_lock.seek(0)
    if os.name == "nt":
        import msvcrt
        try:
            msvcrt.locking(startup_lock.fileno(), msvcrt.LK_NBLCK, 1)
        except OSError:
            startup_lock.close()
            return
    service = Service()
    token = secrets.token_urlsafe(32)
    dispatch_lock = threading.Lock()

    class Handler(BaseHTTPRequestHandler):
        def log_message(self, *args):
            pass

        def do_POST(self):
            if self.headers.get('Authorization') != 'Bearer ' + token:
                self.send_error(403)
                return
            length = int(self.headers.get('Content-Length', 0))
            if length <= 0 or length > 16_000_000:
                self.send_error(413)
                return
            try:
                data = json.loads(self.rfile.read(length))
                with dispatch_lock:
                    result = service.dispatch(data['op'], data.get('args', {}))
                body = {'result': result}
            except Exception as error:
                body = {'error': str(error)}
            encoded = json.dumps(body, ensure_ascii=False).encode('utf-8')
            self.send_response(200)
            self.send_header('Content-Type', 'application/json; charset=utf-8')
            self.send_header('Content-Length', str(len(encoded)))
            self.end_headers()
            self.wfile.write(encoded)

    server = ThreadingHTTPServer(('127.0.0.1', 0), Handler)
    path = endpoint_path()
    path.parent.mkdir(parents=True, exist_ok=True)
    temporary = path.with_suffix('.tmp')
    temporary.write_text(json.dumps({'port': server.server_port, 'token': token}), encoding='utf-8')
    temporary.replace(path)
    server.serve_forever()
