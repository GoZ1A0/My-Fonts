"""Local assistance configuration, provenance and reviewable image processing."""
import hashlib
import json
import time
import uuid
from pathlib import Path
import numpy as np
from PIL import Image, ImageOps, ImageFilter
from .broker import endpoint_path
from .quality import inspect_ink

OPERATIONS = {'assistant_config', 'review_samples', 'repair_sample', 'reference_pool'}

class AssistanceMixin:
    def local_config(self, values=None):
        path = endpoint_path().parent / 'ai-settings.json'
        data = json.loads(path.read_text(encoding='utf-8')) if path.exists() else {}
        data = {'revision': 0, 'device': 'cpu', 'auto_check': True, 'reference_count': 15, **data}
        if values is not None:
            data.update({k:v for k,v in values.items() if k in {'model_config','device','auto_check','reference_count'}})
            if data['device'] not in {'cpu','cuda'}: raise ValueError('设备无效。')
            data['reference_count'] = max(1,min(128,int(data['reference_count'])))
            data['revision'] += 1
            path.parent.mkdir(parents=True,exist_ok=True)
            temporary=path.with_suffix('.tmp');temporary.write_text(json.dumps(data,ensure_ascii=False),encoding='utf-8');temporary.replace(path)
        return data

    def genuine(self, sample, seen=None):
        if not sample: return False
        if sample.get('source') in {'sdt','ai_repair'} or (sample.get('generation_job') and sample.get('source')!='cleanup'): return False
        parent=sample.get('parent_version')
        if parent:
            seen=set(seen or ())
            if parent in seen:return False
            seen.add(parent)
            ancestor=next((s for group in self.state['samples'].values() for s in group if s.get('id')==parent),None)
            return self.genuine(ancestor,seen)
        return bool(sample.get('scan_origin') or sample.get('template') or sample.get('source')=='genuine_crop')

    def reference_pool(self, holdout=''):
        result=[]
        for cp in self.target_codes():
            if chr(int(cp)) in holdout:continue
            choices=[]
            for slot in range(1,self.sample_count()+1):
                s=self.active(f'{cp}:{slot}')
                if s and s.get('approved') and self.genuine(s) and self.usable(s,True):
                    choices.append((len(s.get('flags',[])),slot,s))
            if choices:
                _,slot,s=min(choices,key=lambda x:(x[0],x[1]))
                result.append({'character':chr(int(cp)),'key':f'{cp}:{slot}','sample_id':s['id'],'file':s['file'],
                               'sha256':hashlib.sha256(self.file(s['file']).read_bytes()).hexdigest(),'project_version':self.state['version_head']})
        return result

    def reference_plan(self,args):
        count=max(1,min(128,int(args.get('count',self.local_config()['reference_count']))))
        holdout=''.join(dict.fromkeys(args.get('holdout','')))
        preferred='一人木水日回中心上下左右口手言走门女禾火目耳'
        rank={c:i for i,c in enumerate(preferred)}
        pool=sorted(self.reference_pool(holdout),key=lambda r:rank.get(r['character'],999))
        selected=pool[:count];existing={r['character'] for r in pool}
        needed=''.join(c for c in dict.fromkeys(preferred+self.state['target']['text']) if c in self.state['target']['text'] and c not in existing and c not in holdout)[:max(0,count-len(selected))]
        plan={'id':uuid.uuid4().hex,'references':selected,'to_write':needed,'holdout':holdout,'available':len(pool),
              'version':self.state['version_head'],'rule':'已确认真迹；每字选质量优先的一个槽位；排除留出字和AI来源链'}
        self.state['experiment']=plan;self.save();return plan

    def assistance_dispatch(self,op,args):
        if op=='assistant_config':
            return self.local_config(args.get('values'))
        if args.get('project_id')!=self.state['id']:raise ValueError('工程不匹配。')
        token=args.get('idempotency_key')
        signature=hashlib.sha256(json.dumps(args,sort_keys=True).encode()).hexdigest()
        if token:
            for j in self.state['jobs']:
                if j.get('payload',{}).get('idempotency_key')==token:
                    if j['payload'].get('signature')!=signature: raise ValueError('幂等标识冲突。')
                    return {'job_id':j['id']}
        if args.get('version')!=self.state['version_head']:raise ValueError('工程版本已变化，请重新读取工程状态。')
        if op=='reference_pool':return {'items':self.reference_pool(args.get('holdout',''))}
        versions={k:(self.active(k) or {}).get('id') for k in args.get('keys',self.state['samples'])}
        return {'job_id':self.start('assist',{'operation':op,**args,'sample_versions':args.get('sample_versions',versions),'signature':signature})}

    def run_assistance(self,job,progress):
        args=job['payload'];records=job.setdefault('result',{}).setdefault('items',[])
        keys=args.get('keys') or list(self.state['samples'])
        expected=args.get('sample_versions',{})
        for key in keys:
            progress('检查样本 '+key)
            if any(r['key']==key for r in records):continue
            with self.lock:
                sample=self.active(key)
                if not sample:continue
                if expected.get(key,sample['id'])!=sample['id']:raise ValueError('样本版本已变化。')
                source=dict(sample)
            raw=np.array(Image.open(self.file(source['file'])).convert('L'))
            evidence=inspect_ink(raw)
            if args['operation']=='repair_sample':
                method=args.get('method','threshold')
                origin=self.file(source.get('raw_file') or source['file'])
                image=Image.open(origin).convert('L')
                if method=='threshold':image=image.point(lambda p:0 if p<int(args.get('threshold',180)) else 255)
                elif method=='background':image=ImageOps.autocontrast(image)
                elif method=='bridge':image=image.filter(ImageFilter.MinFilter(3)).filter(ImageFilter.MaxFilter(3))
                else:raise ValueError('未知处理方式。')
                folder=self.root/'assistance'/job['id'];folder.mkdir(parents=True,exist_ok=True)
                file=folder/(key.replace(':','-')+'.png');image.save(file)
                candidate={'id':uuid.uuid4().hex,'file':str(file.relative_to(self.root)),'approved':False,'source':'ai_repair' if method=='bridge' else 'cleanup',
                           'parent_version':source['id'],'scan_origin':self.genuine(source),'raw_file':source.get('raw_file') or source['file'],'template':source.get('template'),'processing':{'method':method,'threshold':args.get('threshold',180),'version':'cleanup-1'},
                           'flags':[r['flag'] for r in inspect_ink(np.array(image))],'generation_job':job['id']}
                with self.lock:
                    group=self.state.setdefault('candidates',{}).setdefault(key,[])
                    if not any(c.get('generation_job')==job['id'] for c in group):group.append(candidate)
                records.append({'key':key,'candidate_id':candidate['id']})
            else:
                review={'id':uuid.uuid4().hex,'time':time.time(),'sample_id':source['id'],'rules':'image-quality-2',
                        'evidence':evidence,'image_quality':'issues' if evidence else 'no_issue_detected',
                        'character_correctness':'not_evaluated','personal_style':'requires_user','status':'checked'}
                with self.lock:
                    if (self.active(key) or {}).get('id')!=source['id']:raise ValueError('样本版本已变化。')
                    sample['assessment']=review;sample['quality']=evidence;sample['flags']=[r['flag'] for r in evidence]
                records.append({'key':key,**review})
            self.save()
        job['result']={'items':records,'count':len(records)}
