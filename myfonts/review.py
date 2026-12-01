"""Project scope, review accounting and version-bound confirmation."""
import time
import uuid
import numpy as np
from PIL import Image
from .layout import characters, load_manifest

RULE_VERSION = 'image-quality-2'

class ReviewMixin:
    def migrate_scope(self):
        s = self.state
        if 'target' not in s:
            candidates = []
            for t in s['templates']:
                try:
                    m = load_manifest(self.file(t['manifest']))
                    text = ''.join(e['text'] for p in m['pages'] for e in p['characters'])
                    candidates.append({'id': t['id'], 'text': text, 'missing': t.get('missing', False)})
                except (OSError, ValueError):
                    continue
            ordered = list(dict.fromkeys(''.join(c['text'] for c in candidates) + ''.join(s['characters'].values())))
            s['target'] = {'order': [str(ord(c)) for c in ordered], 'preset': 'legacy', 'text': ''.join(ordered),
                           'count': len(ordered), 'version': 1 if ordered else 0, 'needs_review': bool(ordered), 'candidates': candidates}
        s.setdefault('sample_mode', 'variants')
        s.setdefault('settings', {'auto_confirm': False})
        s.setdefault('confirmation_batches', [])
        s.setdefault('scope_history', [])
        s.setdefault('template_config', {})
        self._read_cache = {}

    def sample_count(self):
        return 1 if self.state.get("sample_mode") == "single" else 5

    def target_codes(self):
        return self.state['target']['order']

    def set_scope(self, text, mode='replace', preset='custom'):
        chars, _ = characters(text)
        if mode not in {'replace', 'append'}:
            raise ValueError('请选择替换或追加工程字符。')
        old = self.state['target']
        order = list(dict.fromkeys((old['order'] if mode == 'append' else []) + [str(ord(c)) for c in chars]))
        if not order:
            raise ValueError('工程字集不能为空。')
        self.state['scope_history'].append(dict(old))
        self.state['target'] = {'order': order, 'preset': preset, 'text': ''.join(chr(int(cp)) for cp in order),
                                'count': len(order), 'version': old['version'] + 1, 'needs_review': False}
        self.state['characters'].update({cp: chr(int(cp)) for cp in order})

    def usable(self, sample, ink=False):
        if not sample or not sample.get('file') or sample.get('deleted') or sample.get('tombstone') or sample.get('rejected'):
            return False
        try:
            path = self.file(sample['file'])
            stat = path.stat()
            key = (str(path), stat.st_mtime_ns, stat.st_size)
            if key not in self._read_cache:
                with Image.open(path) as image:
                    pixels = np.array(image.convert('L'))
                self._read_cache[key] = int(np.count_nonzero(pixels < 180)) >= max(4, round(pixels.size * .000025))
            return self._read_cache[key] if ink else True
        except (OSError, ValueError, KeyError):
            return False

    def review_data(self):
        rows = []
        totals = dict(characters=len(self.target_codes()), scanned=0, approved=0, pending=0, missing=0, slots=len(self.target_codes())*self.sample_count())
        for cp in self.target_codes():
            slots = [self.active(f'{cp}:{i}') for i in range(1,self.sample_count()+1)]
            usable = [self.usable(v) for v in slots]
            approved = sum(bool(ok and v.get('approved')) for ok,v in zip(usable, slots))
            pending = sum(bool(ok and not v.get('approved')) for ok,v in zip(usable, slots))
            scanned = any(ok and (v.get('template') or v.get('scan_origin')) for ok,v in zip(usable, slots))
            issues = sum(bool(ok and v.get('flags') and not v.get('quality_accepted')) for ok,v in zip(usable, slots))
            confirmable = sum(bool(ok and not v.get('approved') and self.usable(v, True)) for ok,v in zip(usable, slots))
            missing = [i+1 for i,ok in enumerate(usable) if not ok]
            rows.append(dict(cp=cp, text=chr(int(cp)), scanned=bool(scanned), approved=approved, pending=pending,
                             missing=missing, issues=issues, confirmable=confirmable,
                             ai_pending=any(v and v.get('source')=='sdt' and not v.get('approved') for v in slots) or any(not c.get('rejected') for i in range(1,self.sample_count()+1) for c in self.state.get('candidates',{}).get(f'{cp}:{i}',[])),
                             rewrite=any(v and v.get('rejected') for v in slots),
                             genuine=any(self.genuine(v) for v in slots)))
            totals['scanned'] += bool(scanned)
            totals['approved'] += approved
            totals['pending'] += pending
            totals['missing'] += len(missing)
        target_set = set(self.target_codes())
        outside = [cp for cp in self.state['characters'] if cp not in target_set
                   and any(self.usable(self.active(f'{cp}:{i}')) for i in range(1,self.sample_count()+1))]
        return dict(rows=rows, totals=totals, outside=outside)

    def missing_text(self):
        return ''.join(chr(int(cp)) for cp in self.target_codes()
                       if any(not self.usable(self.active(f'{cp}:{i}'), True) for i in range(1,self.sample_count()+1)))

    def confirmation_items(self, codes):
        allowed = set(self.target_codes())
        return [{'key': f'{cp}:{i}', 'version': (self.active(f'{cp}:{i}') or {}).get('id')}
                for cp in dict.fromkeys(codes) if cp in allowed for i in range(1,self.sample_count()+1)]

    def approve_version(self, sample, method, batch):
        sample.update(approved=True, rejected=False, confirmation={'method': method, 'time': time.time(), 'version': sample['id'],
                       'rules': RULE_VERSION, 'batch': batch})
        if method != 'auto' and sample.get('flags'):
            sample['quality_accepted'] = {'time': time.time(), 'version': sample['id'], 'flags': list(sample['flags'])}

    def confirm_batch(self, job, progress):
        payload = job['payload']
        batch = next((b for b in self.state['confirmation_batches'] if b['id'] == job['id']), None)
        if batch is None:
            batch = dict(id=job['id'], method=payload.get('method','batch'), changed=[], skipped={}, cursor=0)
            self.state['confirmation_batches'].append(batch)
        items = payload['items']
        allowed = set(self.target_codes())
        for index in range(batch['cursor'], len(items)):
            progress(f"确认 {index} / {len(items)} · 已确认 {len(batch['changed'])}")
            item = items[index]
            with self.lock:
                v = self.active(item['key'])
                reason = None
                if item['key'].split(':')[0] not in allowed: reason = '已移出工程范围'
                elif not v or v['id'] != item['version']: reason = '缺失或版本已变化'
                elif payload.get('method') == 'auto' and not self.genuine(v) and v.get('generation_job'): reason = 'AI 候选待人工确认'
                elif v.get('approved'): reason = '已确认'
                elif not self.usable(v): reason = '文件损坏或缺失'
                elif not self.usable(v, True): reason = '无有效笔迹'
                elif batch['method']=='auto' and (v.get('flags') or not v.get('geometry_passed') or not v.get('attribution_clear') or v.get('manual_unreviewed')):
                    reason = '质量或定位待复核'
                if reason:
                    batch['skipped'][reason] = batch['skipped'].get(reason,0)+1
                else:
                    batch['changed'].append({'key': item['key'], 'version': v['id'], 'previous_accepted': v.get('quality_accepted')})
                    self.approve_version(v, batch['method'], batch['id'])
                batch['cursor'] = index+1
                if index % 25 == 0: self.save()
        self.save()
        job['result'] = {'approved': len(batch['changed']), 'skipped': sum(batch['skipped'].values()), 'reasons': batch['skipped']}
        return f"已确认 {len(batch['changed'])} · 跳过 {sum(batch['skipped'].values())}"

    def undo_batch(self, identifier):
        batch = next(b for b in self.state['confirmation_batches'] if b['id']==identifier)
        if batch.get('undone'): return 0
        if any(j['id']==identifier and j['status'] in {'running','queued','paused'} for j in self.state['jobs']):
            raise ValueError('请先完成该批次，再撤销。')
        count = 0
        for item in batch['changed']:
            for v in self.state['samples'].get(item['key'], []):
                if v.get('id')==item['version'] and v.get('confirmation',{}).get('batch')==identifier:
                    v['approved'] = False
                    v.pop('confirmation', None)
                    v['quality_accepted'] = item.get('previous_accepted')
                    count += 1
        batch['undone'] = True
        self.save()
        return count
