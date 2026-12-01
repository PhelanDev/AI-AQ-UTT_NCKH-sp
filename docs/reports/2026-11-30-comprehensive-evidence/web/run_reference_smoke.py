import json
import os
from pathlib import Path
import runpy
import sys
import urllib.request

ROOT = Path(__file__).resolve().parent
os.environ['TEMP'] = os.environ['TMP'] = str(ROOT)
sys.dont_write_bytecode = True
sys.path.insert(0, r'D:\AQ')
blocked = []

def check_path(raw):
    if raw is None or isinstance(raw, int) or str(raw) == ':memory:':
        return
    path = Path(raw).resolve()
    if path != ROOT and ROOT not in path.parents:
        blocked.append(str(path))
        raise PermissionError('Read-only audit blocked write outside evidence: ' + str(path))

def audit(event, args):
    if event == 'open':
        path, mode, flags = args
        if (mode and any(c in mode for c in 'wax+')) or flags & (os.O_WRONLY | os.O_RDWR | os.O_CREAT | os.O_TRUNC):
            check_path(path)
    elif event in ('os.mkdir', 'os.remove', 'os.rmdir', 'sqlite3.connect'):
        check_path(args[0])
    elif event in ('os.rename', 'os.replace'):
        check_path(args[0])
        check_path(args[1])

sys.addaudithook(audit)
from pi import web_server

real_start = web_server.run_server_in_thread
real_stop = web_server.stop_server
captures = {}

def capture(port, phase):
    captures[phase] = {}
    for route in ('telemetry', 'status', 'forecast', 'map'):
        try:
            with urllib.request.urlopen(f'http://127.0.0.1:{port}/api/{route}', timeout=15) as response:
                captures[phase][route] = json.load(response)
        except Exception as exc:
            captures[phase][route] = {'capture_error': repr(exc)}
    (ROOT / 'api-contract-captures.json').write_text(json.dumps(captures, ensure_ascii=False, indent=2), encoding='utf-8')

def start(*args, **kwargs):
    server, port = real_start(*args, **kwargs)
    server.audit_port = port
    capture(port, 'initial')
    return server, port

def stop(server):
    capture(server.audit_port, 'after_smoke')
    real_stop(server)

web_server.run_server_in_thread = start
web_server.stop_server = stop
try:
    runpy.run_path(r'D:\AQ\tests\dashboard_browser_smoke.py', run_name='__main__')
finally:
    (ROOT / 'blocked-writes.json').write_text(json.dumps(blocked, indent=2), encoding='utf-8')
