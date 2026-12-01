"""Project checkpoints form a persistent DAG; checkout never deletes physical assets."""
from contextlib import closing
import copy
import json
import sqlite3
import time
import uuid

VERSION_FIELDS = ('experiment','candidates','rewrite','sample_mode','target','characters','samples','template_config','settings','confirmation_batches','family')

class VersionMixin:
    def version_commit(self, label, kind='manual'):
        with self.lock, closing(sqlite3.connect(self.root/'project.sqlite')) as db, db:
            db.execute('CREATE TABLE IF NOT EXISTS versions (id TEXT PRIMARY KEY, data TEXT NOT NULL)')
            identifier = uuid.uuid4().hex
            snapshot = {k:copy.deepcopy(self.state[k]) for k in VERSION_FIELDS if k in self.state}
            parent = self.state.get('version_head')
            row = dict(id=identifier, parent=parent, label=label[:120], kind=kind, created=time.time(),
                characters=len(self.target_codes()), approved=sum(bool(self.active(k) and self.active(k).get('approved')) for k in self.state['samples']),
                templates=[t['id'] for t in self.state['templates']], fonts=[f['id'] for f in self.state['fonts']], snapshot=snapshot)
            db.execute('INSERT INTO versions VALUES (?,?)',(identifier,json.dumps(row,ensure_ascii=False)))
            self.state['version_head'] = identifier
            db.execute('INSERT OR REPLACE INTO project VALUES (1,?)',(json.dumps(self.state,ensure_ascii=False),))
            return {k:v for k,v in row.items() if k!='snapshot'}

    def version_list(self):
        with closing(sqlite3.connect(self.root/'project.sqlite')) as db:
            db.execute('CREATE TABLE IF NOT EXISTS versions (id TEXT PRIMARY KEY, data TEXT NOT NULL)')
            rows = [json.loads(r[0]) for r in db.execute('SELECT data FROM versions ORDER BY rowid DESC')]
        return dict(head=self.state.get('version_head'), nodes=[{k:v for k,v in row.items() if k!='snapshot'} for row in rows])

    def version_checkout(self, identifier):
        with self.lock:
            if any(j['status'] in {'queued','running'} for j in self.state['jobs']):
                raise ValueError('请等待或暂停当前任务。')
            with closing(sqlite3.connect(self.root/'project.sqlite')) as db:
                record=db.execute('SELECT data FROM versions WHERE id=?',(identifier,)).fetchone()
            if not record: raise ValueError('版本不存在。')
            selected=json.loads(record[0])
            # Save even uncommitted review/edit state before moving HEAD.
            self.version_commit('切换前自动保存', 'checkpoint')
            before=copy.deepcopy(self.state)
            try:
                for key in VERSION_FIELDS:
                    if key in selected['snapshot']: self.state[key]=copy.deepcopy(selected['snapshot'][key])
                    elif key in self.state: self.state.pop(key)
                self.state.setdefault('sample_mode', 'variants')
                self.state['version_head']=identifier
                for job in self.state['jobs']:
                    if job['status'] in {'paused','failed'}:
                        job['version_archived']=True
                self.save()
            except Exception:
                self.state=before
                raise
            return self.snapshot()
