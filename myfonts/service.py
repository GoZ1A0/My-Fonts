"""Offline desktop RPC service with transactional project and recoverable jobs."""
import base64
from concurrent.futures import ThreadPoolExecutor
from contextlib import closing
import io
import json
from pathlib import Path
import shutil
import sqlite3
import sys
import threading
import time
import uuid
import zipfile

import cv2
import numpy as np
from PIL import Image, ImageOps, ImageDraw, ImageFont

from .layout import load_manifest, write_json, geometry_digest, characters
from .template import generate, ASSETS
from .scan import import_scans, page_images
from .fontbuild import build_fonts
from .ownership import acquire, release
from .ai import AIMixin
from .assistance import AssistanceMixin, OPERATIONS
from .review import ReviewMixin
from .merge import MergeMixin, PRESETS
from .versions import VersionMixin
from .errors import ERROR_CODES
from .quality import inspect_ink
from .template_preview import preview


class Service(AssistanceMixin, AIMixin, ReviewMixin, MergeMixin, VersionMixin):
    def __init__(self):
        self.project_handle = None
        self.root = None
        self.state = None
        self.lock = threading.RLock()
        self.pool = ThreadPoolExecutor(max_workers=1)
        self.events = {}

    def __del__(self):
        release(getattr(self, "project_handle", None))

    def file(self, relative):
        path = (self.root / relative).resolve()
        if not path.is_relative_to(self.root):
            raise ValueError('路径超出项目目录。')
        return path

    def save(self):
        with self.lock, closing(sqlite3.connect(self.root / 'project.sqlite')) as db, db:
            db.execute('CREATE TABLE IF NOT EXISTS project (id INTEGER PRIMARY KEY, data TEXT NOT NULL)')
            db.execute('INSERT OR REPLACE INTO project VALUES (1, ?)', (json.dumps(self.state, ensure_ascii=False),))

    def snapshot(self):
        with self.lock:
            return json.loads(json.dumps(self.state)) if self.state else None

    def open(self, path, create=False, sample_mode="variants"):
        resolved = Path(path).resolve()
        if resolved == self.root:
            if create:
                raise ValueError('目录已有项目。')
            return self._open_project(path, create, sample_mode)
        handle = acquire(resolved)
        try:
            result = self._open_project(path, create, sample_mode)
        except Exception:
            release(handle)
            raise
        release(self.project_handle)
        self.project_handle = handle
        return result

    def _open_project(self, path, create=False, sample_mode="variants"):
        if sample_mode not in {"single", "variants"}:
            raise ValueError("工程模式无效。")
        if self.state and any(j['status'] in {'running','queued'} for j in self.state['jobs']):
            raise ValueError('请先暂停当前项目的任务。')
        root = Path(path).resolve()
        root.mkdir(parents=True, exist_ok=True)
        if create and (root / 'project.sqlite').exists():
            raise ValueError('目录已有项目。')
        if create:
            state = {'sample_mode': sample_mode, 'schema_version': 2, 'id': uuid.uuid4().hex, 'name': root.name, 'family': root.name,
                     'templates': [], 'characters': {}, 'samples': {}, 'jobs': [], 'fonts': [], 'exports': [], 'log': []}
        elif not (root / 'project.sqlite').exists() and (root / 'project.myfonts.json').exists():
            legacy=json.loads((root/'project.myfonts.json').read_text(encoding='utf-8'))
            state={'schema_version':2,'id':uuid.uuid4().hex,'name':root.name,'family':legacy.get('family',root.name),
                   'templates':[],'characters':{},'samples':{},'jobs':[],'fonts':[],'exports':[],'log':[]}
            for cp, paths in legacy['samples'].items():
                state['characters'][cp]=chr(int(cp))
                for slot, relative in enumerate(paths,1):
                    if relative:
                        if not (root/relative).resolve().is_relative_to(root):
                            raise ValueError('旧项目样本路径超出目录。')
                        state['samples'][f'{cp}:{slot}']=[{'id':uuid.uuid4().hex,'file':relative,
                            'approved':False,'flags':legacy.get('issues',{}).get(f'{cp}-{slot-1}',[]),'source':'legacy'}]
            if (root/'template.manifest.json').exists():
                manifest=load_manifest(root/'template.manifest.json')
                state['templates'].append({'id':manifest['template_id'],'pdf':'template.pdf',
                    'manifest':'template.manifest.json','pages':len(manifest['pages']),'mode':manifest['mode'],'created':time.time()})
        else:
            if not (root/'project.sqlite').exists():
                raise ValueError('所选目录没有 MyFonts 项目。')
            with closing(sqlite3.connect(root / 'project.sqlite')) as db:
                row = db.execute('SELECT data FROM project WHERE id=1').fetchone()
                if not row:
                    raise ValueError('项目数据缺失。')
                state = json.loads(row[0])
                if state['schema_version'] != 2:
                    raise ValueError('不支持的项目版本。')
        self.root, self.state = root, state
        self.migrate_scope()
        legacy_model = self.state["settings"].pop("model_config", None)
        if legacy_model:
            self.state["settings"]["legacy_model_config"] = legacy_model
            if not self.local_config().get("model_config"): self.local_config({"model_config":legacy_model})
        for job in state['jobs']:
            if job['status'] in {'running','queued'}:
                job['status'] = 'paused'
                job['message'] = '已恢复检查点，可继续任务'
        self.save()
        if not self.state.get('version_head'): self.version_commit('初始版本', 'initial')
        return self.snapshot()

    def log(self, message):
        with self.lock:
            self.state['log'].append({'time': time.time(), 'message': message})
            self.state['log'] = self.state['log'][-500:]
            self.save()

    def start(self, kind, payload):
        if kind == 'template' and payload.get('missing') and not payload.get('explicit_rewrite'):
            payload = {**payload, 'text': self.missing_text()}
        with self.lock:
            if any(j['status'] in {'running','queued'} for j in self.state['jobs']):
                raise ValueError('请等待或暂停当前任务。')
            job = {'id': uuid.uuid4().hex, 'kind': kind, 'payload': payload, 'status': 'queued',
                   'message': '等待处理', 'created': time.time()}
            self.state['jobs'].append(job)
            self.save()
            self.resume(job['id'])
            return job['id']

    def resume(self, identifier):
        job = next(j for j in self.state['jobs'] if j['id'] == identifier)
        if job.get('version_archived'): raise ValueError('该任务属于历史版本，请重新创建任务。')
        if job['status'] not in {'queued','paused','failed'}:
            raise ValueError('任务当前无法继续。')
        if any(j['id'] != identifier and j['status'] in {'running','queued'} for j in self.state['jobs']):
            raise ValueError('已有任务运行中。')
        self.events[identifier] = threading.Event()
        job['status'] = 'queued'
        self.save()
        self.pool.submit(self.run, job)

    def run(self, job):
        try:
            job['status'] = 'running'
            self.save()
            payload = job['payload']
            last_progress = [0.]
            def progress(message):
                if self.events[job['id']].is_set():
                    raise InterruptedError('任务已暂停')
                job['message'] = message
                if time.monotonic() - last_progress[0] > .15:
                    self.save()
                    last_progress[0] = time.monotonic()
            if job['kind'] == 'template':
                directory = self.root / 'templates' / job['id']
                directory.mkdir(parents=True, exist_ok=True)
                chars = payload['text']
                if not chars.strip():
                    raise ValueError('没有需要书写的字符。')
                progress('生成打印模板')
                pdf, manifest_path, manifest = generate(directory/'template', chars, paper=payload.get('paper','A4'),
                    rows=int(payload.get('rows',5)), cols=int(payload.get('cols',3)), mode=payload.get('mode','blank'),
                    margin=int(float(payload.get('margin',24))*1000),
                    font_path=ASSETS / payload.get('reference','NotoSansCJKsc-Regular.otf'), progress=progress,
                    charset=payload.get('preset','custom') if not payload.get('missing') else 'custom',
                    sample_count=self.sample_count())
                record = {'id': manifest['template_id'], 'pdf': str(pdf.relative_to(self.root)),
                          'manifest': str(manifest_path.relative_to(self.root)), 'pages': len(manifest['pages']),
                          'mode': manifest['mode'], 'created': time.time(), 'missing': payload.get('missing',False)}
                with self.lock:
                    self.state['templates'].append(record)
                    if not payload.get('missing'):
                        action = payload.get('scope_action', 'keep')
                        if not self.target_codes() or action in {'replace','append'}:
                            self.set_scope(chars, action if action != 'keep' else 'replace', payload.get('preset','custom'))
                        self.state['template_config'] = {k:v for k,v in payload.items() if k != 'missing'}
                    for page in manifest['pages']:
                        for ch in page['characters']:
                            self.state['characters'][str(ch['codepoint'])] = ch['text']
            elif job['kind'] == 'scan':
                template = next(t for t in self.state['templates'] if t['id']==payload['template'])
                manifest = load_manifest(self.file(template['manifest']))
                folder = self.root / 'scans' / job['id']
                sources = []
                for file_index, filename in enumerate(payload['files']):
                    path = Path(filename)
                    destination = self.root / 'sources' / job['id'] / f'{file_index:04d}-{path.name}'
                    destination.parent.mkdir(parents=True, exist_ok=True)
                    if not destination.exists():
                        if not path.is_file():
                            raise ValueError(f'源文件不存在：{path.name}')
                        temporary=destination.with_suffix(destination.suffix+'.tmp')
                        shutil.copyfile(path, temporary)
                        temporary.replace(destination)
                    sources.append(destination)
                corrections = {}
                for item in payload.get('corrections',[]):
                    corrections[f"{sources[item['file_index']].resolve()}::{item['source_page']}"] = item
                def page_done(row):
                    with self.lock:
                        for sample in row.get('samples',[]):
                            if not sample.get('mask'):
                                continue
                            key = f"{sample['codepoint']}:{sample['slot_no']}"
                            revision = {**sample, 'id': uuid.uuid4().hex, 'approved': False,
                                'file': str((folder/row['folder']/sample['mask']).relative_to(self.root)),
                                'raw_file': str((folder/row['folder']/sample['raw']).relative_to(self.root)),
                                'template': template['id'], 'source_page': row['source_page'], 'job': job['id'],
                                'scan_origin': True, 'geometry_passed': bool(row.get('geometry')),
                                'attribution_clear': row.get('page_match') != 'manual', 'manual_unreviewed': row.get('page_match') == 'manual'}
                            versions = self.state['samples'].setdefault(key, [])
                            if not any(v.get('file') == revision['file'] for v in versions):
                                current = self.active(key)
                                if template.get('imported') and current and current.get('approved') and payload.get('overlap_policy', 'keep') == 'keep':
                                    revision['deleted'] = True
                                    revision['preserved_import'] = True
                                versions.append(revision)
                            self.state['characters'][str(sample['codepoint'])] = sample['character']
                        progress(f"第 {row['source_page']} 页 · {row['status']}" + (' · '+row['message'] if row.get('message') else ''))
                job['report'] = str((folder/'scan-report.json').relative_to(self.root))
                if (folder/'scan-report.json').exists():
                    prior=json.loads((folder/'scan-report.json').read_text(encoding='utf-8'))
                    for row in prior['pages']:
                        if row.get('samples'):
                            page_done(row)
                report = import_scans(sources, manifest, folder, int(payload.get('dpi',300)), resume=True,
                    cancelled=self.events[job['id']].is_set, corrections=corrections, progress=page_done,
                    reference_pdf=self.file(template['pdf']))
                if self.state['settings'].get('auto_confirm'):
                    job['payload']['items'] = [item for item in self.confirmation_items(self.target_codes()) if (self.active(item['key']) or {}).get('job') == job['id']]
                    job['payload']['method'] = 'auto'
                    self.confirm_batch(job, progress)
                if self.local_config()['auto_check']:
                    self.run_assistance({'id':job['id'], 'payload':{'operation':'review_samples','keys':[k for k in self.state['samples'] if (self.active(k) or {}).get('job')==job['id']]}},progress)
                job['report'] = str((folder/'scan-report.json').relative_to(self.root))
                failures = [row for row in report['pages'] if row['status']=='failed']
                if failures:
                    raise ValueError('；'.join(row['message'] for row in failures))
            elif job['kind'] == 'confirm':
                result_message = self.confirm_batch(job, progress)
            elif job['kind'] == 'assist':
                self.run_assistance(job,progress)
            elif job['kind'] == 'sdt':
                self.run_sdt(job, progress)
            elif job['kind'] == 'font':
                snapshot = payload['snapshot']
                selected = {int(cp): [self.file(p) for p in paths] for cp, paths in snapshot.items()}
                directory = self.root / 'fonts' / job['id']
                files = build_fonts(selected, directory, payload['family'], author=payload.get('author',''),
                    version=payload.get('version','1.000'), smoothing=float(payload.get('smoothing',.45)),
                    formats=payload.get('formats',['ttf','otf','woff2']), static=payload.get('static',True), progress=progress,
                    baseline_shift=int(payload.get('baseline_shift',0)),width_scale=float(payload.get('width_scale',1)))
                write_json(directory/'build-manifest.json',{'family':payload['family'],'samples':snapshot,
                    'omitted_characters':payload.get('omitted',[]),'configuration':{k:v for k,v in payload.items() if k!='snapshot'}})
                self.state['family']=payload['family']
                self.state['fonts'].append({'id':job['id'], 'family':payload['family'], 'created':time.time(),
                    'snapshot':snapshot, 'sample_count':len(next(iter(snapshot.values()))), 'files':[str((directory/f).relative_to(self.root)) for f in files]})
            else:
                raise ValueError('未知任务类型。')
            job.update(status='complete', message=result_message if job['kind']=='confirm' else '已完成')
            self.version_commit({'template':'生成模板','scan':'导入扫描','confirm':'样本确认','font':'生成字体','sdt':'AI 字形候选','assist':'样本辅助检查'}[job['kind']],job['kind'])
        except InterruptedError:
            job.update(status='paused', message='已暂停，已完成页面已保存')
        except Exception as error:
            job.update(status='failed', message=str(error))
        finally:
            self.log(f"{job['kind']} · {job['message']}")
            self.save()

    def active(self, key):
        versions = self.state['samples'].get(key, [])
        if versions and versions[-1].get('tombstone'):
            return None
        last_deleted=next((i for i in range(len(versions)-1,-1,-1) if versions[i].get('tombstone')),-1)
        versions=versions[last_deleted+1:]
        valid = [v for v in versions if not v.get('deleted')]
        return valid[-1] if valid else None

    def sample(self, args):
        key = args['key']
        current = self.active(key)
        if args['action']=='approve':
            if not self.usable({**(current or {}), 'rejected': False}, True):
                raise ValueError('样本缺失或无有效笔迹，请编辑或补写。')
            self.approve_version(current, 'manual', uuid.uuid4().hex)
            codepoint = key.split(':')[0]
            if all((self.active(f'{codepoint}:{slot}') or {}).get('approved') for slot in range(1, self.sample_count()+1)):
                self.state['rewrite'] = self.state.get('rewrite', '').replace(chr(int(key.split(':')[0])), '')
        elif args['action']=='delete':
            self.state['samples'].setdefault(key,[]).append({'tombstone':True,'id':uuid.uuid4().hex})
        elif args['action']=='undo':
            versions = self.state['samples'].get(key,[])
            if versions:
                versions.pop()
        elif args['action']=='swap':
            other = args['other']
            if other.split(':')[0] != key.split(':')[0] or other.split(':')[-1] not in {'1','2','3','4','5'}:
                raise ValueError('只能交换同一字符的五个槽位。')
            self.state['samples'][key], self.state['samples'][other] = self.state['samples'].get(other,[]), self.state['samples'].get(key,[])
        elif args['action']=='edit':
            raw = base64.b64decode(args['data'].split(',')[-1], validate=True)
            if len(raw) > 8_000_000:
                raise ValueError('样本图片过大。')
            image = Image.open(io.BytesIO(raw)).convert('RGBA')
            if image.width*image.height > 4_000_000:
                raise ValueError('样本图片尺寸过大。')
            background = Image.new('RGBA',image.size,'white')
            image = Image.alpha_composite(background,image).convert('L')
            folder = self.root/'samples'
            folder.mkdir(exist_ok=True)
            path = folder/(uuid.uuid4().hex+'.png')
            image.save(path)
            evidence = inspect_ink(np.array(image))
            self.state['samples'].setdefault(key,[]).append({'id':uuid.uuid4().hex,'file':str(path.relative_to(self.root)),
                'approved':False,'flags':[e['flag'] for e in evidence], 'quality':evidence, 'rules':'image-quality-2','source':'editor','key':key,
                'scan_origin': bool(current and (current.get('template') or current.get('scan_origin'))),
                'template': (current or {}).get('template'), 'raw_file': (current or {}).get('raw_file'),
                'parent_version': (current or {}).get('id'), 'geometry_passed': False,
                'quality_history': (current or {}).get('quality', []), 'manual_unreviewed': True})
        else:
            raise ValueError('未知样本操作。')
        self.save()
        return self.snapshot()

    def asset(self, relative):
        path = self.file(relative)
        if path.suffix.lower() in {'.ttf','.otf','.woff2'}:
            return 'data:font/ttf;base64,'+base64.b64encode(path.read_bytes()).decode()
        with Image.open(path) as image:
            image.thumbnail((1600,1600))
            output = io.BytesIO()
            image.convert('RGB').save(output,format='PNG')
        return 'data:image/png;base64,'+base64.b64encode(output.getvalue()).decode()

    def export(self, args):
        destination = Path(args['destination']).resolve()
        if args['kind'] in {'project','samples'}:
            if destination.is_relative_to(self.root):
                raise ValueError('请选择项目目录以外的位置导出压缩包。')
            self.save()
            with zipfile.ZipFile(destination,'w',compression=zipfile.ZIP_DEFLATED) as archive:
                if args['kind']=='project':
                    for file in self.root.rglob('*'):
                        if file.is_file() and not file.name.endswith(('-wal','-shm','-journal')):
                            archive.write(file,file.relative_to(self.root))
                else:
                    index = {}
                    for key in self.state['samples']:
                        if key.split(':')[0] not in self.target_codes(): continue
                        current = self.active(key)
                        if current:
                            name = 'samples/'+key.replace(':','-')+'.png'
                            archive.write(self.file(current['file']),name)
                            index[key] = name
                    archive.writestr('index.json',json.dumps(index,ensure_ascii=False))
        else:
            source = self.file(args['source'])
            shutil.copyfile(source,destination)
        self.state['exports'].append({'kind':args['kind'],'path':str(destination),'time':time.time()})
        self.save()
        return str(destination)

    def dispatch(self, op, args=None):
        args = args or {}
        if op in OPERATIONS: return self.assistance_dispatch(op,args)
        if op == 'model_status': return self.ai_dispatch(op,args)
        if op in {"model_status", "mark_rewrite", "select_candidate", "reject_candidate", "get_project_status", "plan_samples", "generate_candidates", "get_job", "cancel_job", "list_review_items", "build_rewrite_list", "export_approved_font"}:
            if not self.state:
                raise ValueError("请先打开工程。")
            return self.ai_dispatch(op, args)
        if self.state and any(j['status'] in {'running','queued'} for j in self.state['jobs']) and op in {'sample','restore','create','open'}:
            raise ValueError('请先暂停或等待当前任务。')
        if op=='licenses': return '\n\n'.join(p.read_text(encoding='utf-8') for p in ASSETS.glob('OFL-*.txt'))
        if op == 'reference_glyph':
            char = args['character']
            if len(char) != 1:
                raise ValueError('请选择一个字符。')
            image = Image.new('L', (128,128), 255)
            font = ImageFont.truetype(str(ASSETS/'NotoSansCJKsc-Regular.otf'), 96)
            ImageDraw.Draw(image).text((64,64), char, font=font, anchor='mm', fill=0)
            stream = io.BytesIO()
            image.save(stream, format='PNG')
            return 'data:image/png;base64,' + base64.b64encode(stream.getvalue()).decode()
        if op=='text_file':
            path=Path(args['path'])
            if path.stat().st_size>4_000_000: raise ValueError('文本文件超过 4 MB。')
            return path.read_text(encoding='utf-8-sig')
        if op=='folder_files':
            from .scan import matched_files
            return [str(p) for p in matched_files([Path(args['path'])], True)]
        if op=='create':
            return self.open(args['path'],True,args.get('sample_mode','variants'))
        if op=='open':
            return self.open(args['path'])
        if op=='restore':
            root=Path(args['path']).resolve()
            root.mkdir(parents=True,exist_ok=True)
            if any(root.iterdir()):
                raise ValueError('请选择空目录。')
            with zipfile.ZipFile(args['archive']) as archive:
                if sum(i.file_size for i in archive.infolist())>20_000_000_000 or len(archive.infolist())>200000:
                    raise ValueError('项目包过大。')
                for name in archive.namelist():
                    if ':' in name or not (root/name).resolve().is_relative_to(root):
                        raise ValueError('项目包路径无效。')
                if 'project.sqlite' not in archive.namelist():
                    raise ValueError('缺少项目数据库。')
                archive.extractall(root)
            return self.open(root)
        if op=='preset':
            name=args['name']
            if name in {'3500','7000'}:
                return (ASSETS/(name+'.txt')).read_text(encoding='utf-8')
            if name=='gb2312':
                result=''
                for high in range(0xA1,0xF8):
                    for low in range(0xA1,0xFF):
                        try: result+=bytes([high,low]).decode('gb2312')
                        except UnicodeDecodeError: pass
                return result
            return ''.join(chr(i) for i in range(33,127)) if name=='ascii' else '0123456789' if name=='digits' else '，。！？；：“”‘’（）《》【】、…—,.!?;:()[]+-=/%'
        if op=='source_page':
            for index,image in page_images(Path(args['path']),150):
                if index==int(args.get('page',1)):
                    if isinstance(image,Exception): raise image
                    output=io.BytesIO()
                    Image.fromarray(image).save(output,format='PNG')
                    return {'data':'data:image/png;base64,'+base64.b64encode(output.getvalue()).decode(),
                            'width':image.shape[1], 'height':image.shape[0],
                            'scale_to_300':2 if Path(args['path']).suffix.lower()=='.pdf' else 1}
            raise ValueError('源文件没有该页。')
        if op=='template_info':
            template=next(t for t in self.state['templates'] if t['id']==args['id'])
            return load_manifest(self.file(template['manifest']))
        if op=='state': return {'project':self.snapshot(),'root':str(self.root) if self.root else ''}
        if not self.root:
            raise ValueError('请打开项目。')
        if op=='close':
            for event in self.events.values(): event.set()
            self.pool.shutdown(wait=True)
            self.save()
            release(self.project_handle)
            self.project_handle = None
            self.root = self.state = None
            self.pool = ThreadPoolExecutor(max_workers=1)
            self.events = {}
            return True
        if op=='versions': return self.version_list()
        if op=='version_commit':
            if any(j['status'] in {'running','queued'} for j in self.state['jobs']): raise ValueError('请等待或暂停当前任务。')
            return self.version_commit(args.get('label') or '保存版本')
        if op=='version_checkout': return self.version_checkout(args['id'])
        if op=='symbol_presets': return PRESETS
        if op=='merge_preview': return self.merge_preview(args)
        if op=='merge_apply': return self.merge_apply(args)
        if op=='review': return self.review_data()
        if op=='template_config':
            self.state['template_config'] = {k:v for k,v in args['config'].items() if k not in {'missing','page'}}
            self.save()
            return True
        if op=='template_preview':
            args = {**args, 'sample_count': self.sample_count()}
            config = dict(args)
            if config.get('missing'): config['text'] = self.missing_text()
            return preview(config)
        if op=='settings':
            if 'auto_confirm' in args:
                self.state['settings']['auto_confirm'] = bool(args['auto_confirm'])
            if 'model_config' in args:
                self.local_config({'model_config':str(Path(args['model_config']).resolve())})
            self.save()
            return self.snapshot()
        if op=='scope':
            if any(j['status'] in {'running','queued'} for j in self.state['jobs']): raise ValueError('请先暂停当前任务。')
            self.set_scope(args['text'], args.get('mode','replace'), args.get('preset','custom'))
            self.save()
            return self.snapshot()
        if op=='undo_batch': return self.undo_batch(args['id'])
        if op=='asset': return self.asset(args['path'])
        if op=='logs':
            write_json(Path(args['destination']),self.state['log'])
            return True
        if op=='sample': return self.sample(args)
        if op=='export':
            if any(j['status'] in {'running','queued'} for j in self.state['jobs']):
                raise ValueError('请等待任务结束后导出。')
            return self.export(args)
        if op=='start':
            if args['kind']=='confirm':
                args['payload']['items'] = self.confirmation_items(args['payload'].get('codes',[]))
            if args['kind']=='template':
                p = args['payload']
                text = self.missing_text() if p.get('missing') else p['text']
                preview({**p, 'text':text, 'metadata_only':True, 'sample_count':self.sample_count()})
                chars, _ = characters(text)
                if not chars: raise ValueError('没有需要书写的字符。')
                if self.target_codes() and not p.get('missing') and p.get('scope_action','keep') == 'keep' and any(str(ord(c)) not in self.target_codes() for c in chars):
                    raise ValueError('包含工程范围外字符，请选择替换或追加目标字集。')
            if args['kind']=='font':
                selected={}
                missing=[]
                for cp in self.target_codes():
                    slots=[self.active(f'{cp}:{i}') for i in range(1,self.sample_count()+1)]
                    if args['payload'].get('single'):
                        slots=next(([v] for v in slots if self.usable(v, True) and v.get('approved')), [None])
                    if any(not self.usable(v, True) or not v.get('approved') for v in slots): missing.append(cp)
                    else: selected[cp]=[v['file'] for v in slots]
                if missing and not args['payload'].get('subset'):
                    raise ValueError(f'{len(missing)} 个字符尚未补齐并确认所需样本。')
                if not selected: raise ValueError('没有已确认的完整字符可生成字体。')
                if self.sample_count()==1 or args['payload'].get('single'):
                    args['payload']['static']=False
                args['payload']['snapshot']=selected
                args['payload']['omitted']=missing
            return self.start(args['kind'],args['payload'])
        if op=='resume':
            self.resume(args['id']); return True
        if op=='pause':
            self.events[args['id']].set(); return True
        raise ValueError('未知请求。')


def main():
    if "--broker" in sys.argv:
        from .broker import serve
        serve()
        return
    if "--mcp" in sys.argv:
        from .mcp import main as mcp_main
        mcp_main()
        return
    if hasattr(sys.stdin,'reconfigure'):
        sys.stdin.reconfigure(encoding='utf-8')
        sys.stdout.reconfigure(encoding='utf-8')
    service=Service()
    for line in sys.stdin:
        try:
            request=json.loads(line)
            result=service.dispatch(request['op'],request.get('args',{}))
            response={'id':request['id'],'result':result}
        except Exception as error:
            response={'id':request.get('id') if 'request' in locals() else None,'error':str(error),'error_code':getattr(error,'code',ERROR_CODES.get(str(error),'operation_failed'))}
        print(json.dumps(response,ensure_ascii=False),flush=True)
    for event in service.events.values(): event.set()
    service.pool.shutdown(wait=True)
