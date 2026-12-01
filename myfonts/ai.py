"""Versioned sampling plans and reviewable SDT candidates."""
import hashlib
import json
from pathlib import Path
import subprocess
import time
import uuid

from PIL import Image

from .template import ASSETS


def load_model_config(filename):
    path = Path(filename).resolve()
    config = json.loads(path.read_text(encoding='utf-8'))
    for field in ['python', 'repository', 'checkpoint', 'content_file']:
        value = Path(config[field])
        config[field] = str(value if value.is_absolute() else (path.parent / value).resolve())
    return config


class AIMixin:
    def ai_dispatch(self, operation, args):
        if operation == 'model_status':
            filename=args.get('model_config') or self.local_config().get('model_config')
            if not filename:return {'ready':False,'missing':['model_config']}
            config = load_model_config(filename)
            required = ['python', 'repository', 'checkpoint', 'content_file']
            missing = [key for key in required if not Path(config.get(key, '')).exists()]
            if missing:
                return {'ready': False, 'missing': missing}
            actual = hashlib.sha256(Path(config['checkpoint']).read_bytes()).hexdigest()
            if actual != config.get('checkpoint_sha256'):
                raise ValueError('权重 SHA256 校验失败。')
            probe = subprocess.run([config['python'], '-c', 'import torch,json;print(json.dumps({"torch":torch.__version__,"cuda":torch.cuda.is_available()}))'], capture_output=True, text=True, timeout=30,
                                   creationflags=getattr(subprocess, 'CREATE_NO_WINDOW', 0))
            if probe.returncode:
                raise ValueError(probe.stderr[-1000:])
            device=self.local_config()['device']
            if device=='cuda' and not json.loads(probe.stdout)['cuda']:return {'ready':False,'missing':['CUDA device'],'device':device}
            return {'ready': True, 'device': device, 'runtime': json.loads(probe.stdout), 'checkpoint_sha256': actual}
        if operation == 'get_project_status':
            return {'project_id': self.state['id'], 'version': self.state['version_head'],
                    'sample_mode': self.state['sample_mode'], 'model_config': self.local_config().get('model_config'), 'review': self.review_data(),
                    'jobs': self.state['jobs'], 'experiment': self.state.get('experiment', {})}
        if operation == 'list_review_items':
            items = []
            for key in self.state['samples']:
                sample = self.active(key)
                if sample:
                    items.append({'key': key, **sample})
            for key,group in self.state.get('candidates',{}).items():
                for candidate in group:
                    if not candidate.get('rejected') and candidate.get('id')!=(self.active(key) or {}).get('id'):items.append({'key':key,**candidate,'staged':True})
            offset = max(0, int(args.get('offset', 0)))
            return {'total': len(items), 'items': items[offset:offset + 100]}
        if operation in {'get_job', 'cancel_job'}:
            job = next(j for j in self.state['jobs'] if j['id'] == args['job_id'])
            if operation == 'cancel_job':
                self.events[job['id']].set()
            return job
        if operation == 'generate_candidates' and args.get('idempotency_key'):
            fingerprint = hashlib.sha256(json.dumps(args, sort_keys=True).encode()).hexdigest()
            for job in self.state['jobs']:
                if job.get('payload', {}).get('idempotency_key') == args['idempotency_key']:
                    if job['payload']['fingerprint'] != fingerprint:
                        raise ValueError('幂等标识已用于不同请求。')
                    return {'job_id': job['id'], 'accepted': job['payload']['text']}
        if args.get('project_id') != self.state['id'] or args.get('version') != self.state['version_head']:
            raise ValueError('工程版本已变化，请重新读取工程状态。')
        if operation == 'mark_rewrite':
            key = args['key']
            sample = self.active(key)
            if sample:
                sample.update(approved=False, rejected=True)
            character = chr(int(key.split(':')[0]))
            self.state['rewrite'] = ''.join(dict.fromkeys(self.state.get('rewrite', '') + character))
            self.save()
            self.version_commit('加入补写清单', 'review')
            return self.snapshot()
        if operation == 'reject_candidate':
            candidate=next(c for c in self.state.get('candidates',{}).get(args['key'],[]) if c['id']==args['candidate_id'])
            candidate['rejected']=True
            self.state['rewrite']=''.join(dict.fromkeys(self.state.get('rewrite','')+chr(int(args['key'].split(':')[0]))))
            self.save();self.version_commit('拒绝候选','review');return self.snapshot()
        if operation == 'select_candidate':
            key = args['key']
            candidate = next(v for v in self.state.get('candidates', {}).get(key, []) if v['id'] == args['candidate_id'])
            if candidate.get('rejected'): raise ValueError('该候选已拒绝。')
            if candidate.get('parent_version') and (self.active(key) or {}).get('id')!=candidate['parent_version']:raise ValueError('原样本已变化，请重新生成处理候选。')
            if (self.active(key) or {}).get('id') != candidate['id']:
                self.state['samples'].setdefault(key, []).append(candidate)
            self.state['candidates'][key]=[c for c in self.state['candidates'][key] if c['id']!=candidate['id']]
            self.save()
            self.version_commit('选择 AI 候选', 'review')
            return self.snapshot()
        if operation == 'plan_samples':
            return self.reference_plan(args)
        if operation == 'build_rewrite_list':
            text = self.missing_text()
            for character in self.state.get('rewrite', ''):
                if character not in text:
                    text += character
            if not text:
                return {'text': '', 'job_id': None}
            identifier = self.dispatch('start', {'kind': 'template', 'payload': {'text': text, 'missing': True, 'explicit_rewrite': True}})
            return {'text': text, 'job_id': identifier}
        if operation == 'export_approved_font':
            identifier = self.dispatch('start', {'kind': 'font', 'payload': {
                'family': args.get('family', self.state['family']), 'formats': args.get('formats', ['ttf']),
                'single': True, 'subset': bool(args.get('subset', False)), 'static': False}})
            return {'job_id': identifier}
        if operation == 'generate_candidates':
            token = args.get('idempotency_key')
            if not token:
                raise ValueError('需要幂等标识。')
            fingerprint = hashlib.sha256(json.dumps(args, sort_keys=True).encode()).hexdigest()
            for job in self.state['jobs']:
                if job.get('payload', {}).get('idempotency_key') == token:
                    if job['payload']['fingerprint'] != fingerprint:
                        raise ValueError('幂等标识已用于不同请求。')
                    return {'job_id': job['id'], 'accepted': job['payload']['text']}
            model_file = args.get('model_config') or self.local_config().get('model_config')
            if not model_file:
                raise ValueError('请先在设置的 AI 辅助中导入模型配置。')
            config = load_model_config(model_file)
            config['device'] = self.local_config()['device']
            config['local_config_revision'] = self.local_config()['revision']
            for field in ['python', 'repository', 'checkpoint', 'content_file']:
                if not Path(config[field]).exists():
                    raise ValueError('模型文件缺失：' + field)
            expected = config.get('checkpoint_sha256')
            actual = hashlib.sha256(Path(config['checkpoint']).read_bytes()).hexdigest()
            content_hash = hashlib.sha256(Path(config['content_file']).read_bytes()).hexdigest()
            if content_hash != config.get('content_sha256'):
                raise ValueError('模型内容字库 SHA256 校验失败。')
            if not expected or actual != expected:
                raise ValueError('权重 SHA256 校验失败。')
            experiment = self.state.get('experiment', {})
            references = experiment.get('references', [])
            holdout = set(experiment.get('holdout', ''))
            valid = []
            for item in references:
                sample = self.active(item.get('key',f'{ord(item["character"])}:1'))
                if item['character'] in holdout or not sample or not sample.get('approved') or sample['id'] != item['sample_id'] or not self.genuine(sample):
                    raise ValueError('参考真迹已变化或包含留出样本，请重新选字。')
                if item.get('sha256') and hashlib.sha256(self.file(sample['file']).read_bytes()).hexdigest()!=item['sha256']:raise ValueError('参考图片已变化。')
                valid.append(str(self.file(sample['file'])))
            if not valid:
                raise ValueError('请先确认参考真迹并生成选字计划。')
            requested = ''.join(dict.fromkeys(args.get('text', self.state['target']['text'])))
            result = subprocess.run([config['python'], '-c', "import pickle,json,sys;print(json.dumps(list(pickle.load(open(sys.argv[1],'rb')))))",config['content_file']],capture_output=True,text=True,timeout=60,creationflags=getattr(subprocess,'CREATE_NO_WINDOW',0))
            if result.returncode: raise ValueError('模型内容字库读取失败。')
            coverage = set(json.loads(result.stdout))
            supported = [c for c in requested if c in coverage]
            frozen = self.root/'ai'/'references'/uuid.uuid4().hex
            frozen.mkdir(parents=True)
            from PIL import ImageOps
            copied=[]
            for index,file in enumerate(valid):
                image=Image.open(file).convert('L');image.thumbnail((56,56))
                canvas=Image.new('L',(64,64),255);canvas.paste(image,((64-image.width)//2,(64-image.height)//2))
                destination=frozen/f'{index}.png';canvas.save(destination);copied.append(str(destination))
            valid=copied
            config['preprocessing_version']='fit-56-pad-64-v1'
            text = ''.join(supported)
            if not text:
                raise ValueError('没有模型支持的目标汉字。')
            payload = {'text': text, 'config': config, 'references': valid, 'reference_versions': references,
                       'idempotency_key': token, 'fingerprint': fingerprint, 'base_version': self.state['version_head']}
            identifier = self.start('sdt', payload)
            return {'job_id': identifier, 'accepted': text, 'unsupported': ''.join(c for c in requested if c not in text)}
        raise ValueError('未知 AI 操作。')

    def run_sdt(self, job, progress):
        payload = job['payload']
        folder = self.root / 'ai' / job['id']
        folder.mkdir(parents=True, exist_ok=True)
        config = payload['config']
        request = {**config, 'references': payload['references'], 'characters': payload['text'],
                   'reference_font': str(ASSETS / 'NotoSansCJKsc-Regular.otf'), 'output': str(folder)}
        request_file = folder / 'request.json'
        request_file.write_text(json.dumps(request, ensure_ascii=False), encoding='utf-8')
        worker = Path(__file__).with_name('sdt_worker.py')
        errors = folder / 'stderr.txt'
        with errors.open('w', encoding='utf-8') as stderr:
            process = subprocess.Popen([config['python'], str(worker), str(request_file)],
                                       stdout=subprocess.DEVNULL, stderr=stderr,
                                       creationflags=getattr(subprocess, 'CREATE_NO_WINDOW', 0))
            try:
                while process.poll() is None:
                    if self.events[job['id']].wait(.2):
                        process.terminate()
                        process.wait(timeout=20)
                        raise InterruptedError()
                    count = len(list(folder.glob('U*.png')))
                    progress(f'生成候选 {count}/{len(payload["text"])}')
                if process.returncode:
                    raise ValueError(errors.read_text(encoding='utf-8')[-2000:])
            finally:
                if process.poll() is None:
                    process.kill()
                    process.wait()
        with self.lock:
            for char in payload['text']:
                image_path = folder / f'U{ord(char):06X}.png'
                with Image.open(image_path) as image:
                    image.verify()
                key = f'{ord(char)}:1'
                versions = self.state['samples'].setdefault(key, [])
                if any(v.get('generation_job') == job['id'] for v in versions + self.state.get('candidates',{}).get(key,[])):
                    continue
                candidate = {'id': uuid.uuid4().hex, 'file': str(image_path.relative_to(self.root)),
                             'approved': False, 'source': 'sdt', 'generation_job': job['id'],
                             'reference_versions': payload['reference_versions'], 'model':payload['config'], 'flags': [], 'created': time.time()}
                current = self.active(key)
                if current:
                    self.state.setdefault('candidates', {}).setdefault(key, []).append(candidate)
                else:
                    versions.append(candidate)
            job['result'] = {'generated': len(payload['text']), 'folder': str(folder.relative_to(self.root))}
