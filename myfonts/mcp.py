"""Local MCP stdio entry point for the shared MyFonts engine."""
import json
import os
from pathlib import Path
import subprocess
import sys
import time

from .broker import request

TOOLS = {
    'reference_pool': {'project_id':{'type':'string'},'version':{'type':'string'},'holdout':{'type':'string'}},
    'review_samples': {'project_id':{'type':'string'},'version':{'type':'string'},'keys':{'type':'array','items':{'type':'string'}},'idempotency_key':{'type':'string'},'sample_versions':{'type':'object'}},
    'repair_sample': {'project_id':{'type':'string'},'version':{'type':'string'},'keys':{'type':'array','items':{'type':'string'}},'idempotency_key':{'type':'string'},'sample_versions':{'type':'object'},'method':{'enum':['threshold','background','bridge']},'threshold':{'type':'integer'}},
    'assistant_config': {},
    'model_status': {'model_config': {'type': 'string'}},
    'open_project': {'path': {'type': 'string'}},
    'get_project_status': {},
    'plan_samples': {'project_id': {'type': 'string'}, 'version': {'type': 'string'},
                     'count': {'type': 'integer', 'minimum': 1, 'maximum': 128}, 'holdout': {'type': 'string'}},
    'generate_candidates': {'project_id': {'type': 'string'}, 'version': {'type': 'string'},
                            'text': {'type': 'string'}, 'model_config': {'type': 'string'},
                            'idempotency_key': {'type': 'string'}},
    'resume_job': {'job_id': {'type': 'string'}},
    'get_job': {'job_id': {'type': 'string'}},
    'cancel_job': {'job_id': {'type': 'string'}},
    'list_review_items': {'offset': {'type': 'integer', 'minimum': 0}},
    'build_rewrite_list': {'project_id': {'type': 'string'}, 'version': {'type': 'string'}},
    'export_approved_font': {'project_id': {'type': 'string'}, 'version': {'type': 'string'},
                             'family': {'type': 'string'}, 'subset': {'type': 'boolean'},
                             'formats': {'type': 'array', 'items': {'enum': ['ttf', 'otf', 'woff2']}}},
}


def ensure_engine():
    try:
        request('state')
        return
    except (OSError, ValueError):
        command = [sys.executable, '--broker'] if getattr(sys, 'frozen', False) else [sys.executable, str(Path(__file__).parents[1] / 'worker.py'), '--broker']
        subprocess.Popen(command, stdin=subprocess.DEVNULL, stdout=subprocess.DEVNULL,
                         stderr=subprocess.DEVNULL, creationflags=getattr(subprocess, 'CREATE_NO_WINDOW', 0))
    for _ in range(100):
        try:
            request('state')
            return
        except (OSError, ValueError):
            time.sleep(.1)
    raise RuntimeError('工程引擎启动超时。')


def handle(message):
    method = message['method']
    if method == 'initialize':
        version = message.get('params', {}).get('protocolVersion', '2025-03-26')
        if version not in {'2024-11-05', '2025-03-26', '2025-06-18', '2025-11-25'}:
            version = '2025-03-26'
        return {'protocolVersion': version, 'capabilities': {'tools': {}},
                'serverInfo': {'name': 'myfonts-local', 'version': '1.5.0'}}
    if method == 'ping':
        return {}
    if method == 'tools/list':
        return {'tools': [{'name': name, 'description': 'MyFonts ' + name,
                           'inputSchema': {'type': 'object', 'properties': fields,
                                           'additionalProperties': False}}
                          for name, fields in TOOLS.items()]}
    if method == 'tools/call':
        params = message['params']
        name = params['name']
        if name not in TOOLS:
            raise ValueError('未知工具。')
        args = params.get('arguments', {})
        if not isinstance(args, dict) or set(args) - set(TOOLS[name]):
            raise ValueError('工具参数无效。')
        try:
            ensure_engine()
            result = request('resume', {'id':args['job_id']}) if name == 'resume_job' else request('open' if name == 'open_project' else name, args)
            return {'content': [{'type': 'text', 'text': json.dumps(result, ensure_ascii=False)}],
                    'structuredContent': result if isinstance(result, dict) else {'result': result}, 'isError': False}
        except Exception as error:
            return {'content': [{'type': 'text', 'text': str(error)}], 'isError': True}
    raise ValueError('未知 MCP 方法。')


def main():
    sys.stdin.reconfigure(encoding='utf-8')
    sys.stdout.reconfigure(encoding='utf-8')
    for line in sys.stdin:
        identifier = None
        try:
            message = json.loads(line)
            if 'id' not in message:
                continue
            identifier = message['id']
            response = {'jsonrpc': '2.0', 'id': identifier, 'result': handle(message)}
        except Exception as error:
            response = {'jsonrpc': '2.0', 'id': identifier, 'error': {'code': -32602, 'message': str(error)}}
        print(json.dumps(response, ensure_ascii=False), flush=True)
