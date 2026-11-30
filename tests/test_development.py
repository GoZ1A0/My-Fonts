from pathlib import Path
import base64
import io
import json
import tempfile
import time
import unittest
import uuid
from PIL import Image, ImageDraw
import numpy as np
from myfonts.service import Service
from myfonts.template import generate
from myfonts.template_preview import preview, render_page
from myfonts.layout import make_manifest, load_manifest
from myfonts.quality import inspect_ink

TEXT='永人山水火木中你我手写字体国好A7。，'

class DevelopmentTests(unittest.TestCase):
    def setUp(self):
        self.temp=tempfile.TemporaryDirectory();self.root=Path(self.temp.name)
        self.s=Service();self.s.open(self.root/'project',True)
        self.addCleanup(self.cleanup)
    def cleanup(self):
        self.s.pool.shutdown(wait=True);self.temp.cleanup()
    def wait(self,kind,payload):
        identifier=self.s.dispatch('start',{'kind':kind,'payload':payload})
        for _ in range(1000):
            job=next(j for j in self.s.state['jobs'] if j['id']==identifier)
            if job['status'] in {'complete','failed','paused'}:break
            time.sleep(.01)
        self.assertEqual(job['status'],'complete',job)
        return job
    def sample(self,cp,slot,blank=False,**values):
        image=Image.new('L',(100,100),255)
        if not blank:ImageDraw.Draw(image).line([(25,25),(70,70),(30,70)],fill=0,width=6)
        file=uuid.uuid4().hex+'.png';image.save(self.s.root/file)
        revision=dict(id=uuid.uuid4().hex,file=file,approved=False,flags=[],template='template',geometry_passed=True,attribution_clear=True,**values)
        self.s.state['samples'].setdefault(f'{ord(cp)}:{slot}',[]).append(revision)
        self.s.state['characters'][str(ord(cp))]=cp
        return revision
    def test_N01_N03_scope_reopen_and_empty_accounting(self):
        self.wait('template',{'text':TEXT})
        self.assertEqual(len(self.s.target_codes()),19)
        self.s.dispatch('close');self.s.open(self.root/'project')
        self.assertEqual(self.s.state['template_config']['text'],TEXT)
        d=self.s.review_data();self.assertEqual(d['totals'],dict(characters=19,scanned=0,approved=0,pending=0,missing=95,slots=95))
        self.assertEqual(''.join(r['text'] for r in d['rows']),TEXT)
    def test_N02_N11_replace_and_supplement_preserve_history(self):
        self.wait('template',{'text':'ABC'+TEXT})
        self.wait('template',{'text':TEXT,'scope_action':'replace'})
        self.assertEqual(self.s.state['target']['text'],TEXT)
        self.assertIn('66',self.s.state['characters'])
        self.wait('template',{'text':'','missing':True})
        self.assertEqual(self.s.state['target']['count'],19)
        self.sample('B',1)
        self.assertEqual(self.s.review_data()['outside'],['66'])
        self.assertEqual(self.s.review_data()['totals']['scanned'],0)
        self.s.dispatch('scope',{'text':'B','mode':'append'})
        self.assertEqual(self.s.review_data()['totals']['scanned'],1)
        self.assertEqual(len(self.s.state['templates']),3)
    def test_N04_N06_batch_skip_undo_restart(self):
        self.s.set_scope('AB')
        original=self.sample('A',1);self.s.approve_version(original,'manual','original')
        changed=self.sample('A',2);blank=self.sample('A',3,blank=True)
        corrupt=self.sample('A',4);(self.s.root/corrupt['file']).write_bytes(b'broken')
        outside=self.sample('B',1)
        d=self.s.review_data();self.assertEqual(d['totals']['scanned'],2);self.assertEqual(d['totals']['pending'],3)
        job=self.wait('confirm',{'codes':['65'],'method':'batch'})
        self.assertEqual(job['result']['approved'],1);self.assertEqual(job['result']['skipped'],4)
        self.assertFalse(blank['approved']);self.assertFalse(outside['approved'])
        self.assertEqual(self.s.undo_batch(job['id']),1);self.assertTrue(original['approved']);self.assertFalse(changed['approved'])
        self.s.open(self.s.root);self.assertFalse(self.s.active('65:2')['approved']);self.assertTrue(self.s.active('65:1')['approved'])
    def test_N05_over_600_in_order(self):
        text=''.join(chr(i) for i in range(0x4e00,0x4e00+701));self.s.set_scope(text)
        self.sample(text[-1],1)
        rows=self.s.review_data()['rows'];self.assertEqual(len(rows),701);self.assertEqual(rows[-1]['text'],text[-1])
        job=self.wait('confirm',{'codes':[str(ord(text[-1]))],'method':'batch'});self.assertEqual(job['result']['approved'],1)
        self.assertEqual(len(self.s.confirmation_items([r['cp'] for r in rows])),3505)
    def test_N07_auto_confirm_rules_and_idempotence(self):
        self.s.set_scope('A')
        good=self.sample('A',1);bad=self.sample('A',2);bad['flags']=['possible_ink_break']
        manual=self.sample('A',3);manual['manual_unreviewed']=True
        self.sample('A',4,blank=True);missing_geometry=self.sample('A',5);missing_geometry['geometry_passed']=False
        job=self.wait('confirm',{'codes':['65'],'method':'auto'});self.assertEqual(job['result']['approved'],1)
        self.assertTrue(good['approved']);self.assertFalse(bad['approved']);self.assertFalse(manual['approved'])
        job=self.wait('confirm',{'codes':['65'],'method':'auto'});self.assertEqual(job['result']['approved'],0)
        self.s.dispatch('settings',{'auto_confirm':True});self.s.open(self.s.root);self.assertTrue(self.s.state['settings']['auto_confirm'])
    def test_N07_pause_resume_version_bound(self):
        self.s.set_scope('A');first=self.sample('A',1)
        items=self.s.confirmation_items(['65']);new=self.sample('A',1)
        job=dict(id='stable',kind='confirm',payload=dict(method='batch',items=items),status='running')
        self.s.state['jobs'].append(job)
        def cancelled(message):raise InterruptedError()
        with self.assertRaises(InterruptedError):self.s.confirm_batch(job,cancelled)
        self.assertEqual(self.s.state['confirmation_batches'][-1]['cursor'],0)
        self.s.confirm_batch(job,lambda message:None)
        self.assertFalse(new['approved']);self.assertFalse(first['approved'])
        self.assertEqual(job['result']['approved'],0)
    def test_N08_edit_rescan_delete_slots(self):
        self.s.set_scope('A');old=self.sample('A',1);self.s.approve_version(old,'manual','old')
        latest=self.sample('A',1);self.assertIs(self.s.active('65:1'),latest);self.assertFalse(latest['approved'])
        data=base64.b64encode((self.s.root/latest['file']).read_bytes()).decode()
        self.s.sample({'key':'65:1','action':'edit','data':data})
        edited=self.s.active('65:1');self.assertTrue(edited['scan_origin']);self.assertFalse(edited['approved'])
        self.assertEqual(self.s.review_data()['totals']['slots'],5)
        self.s.sample({'key':'65:1','action':'delete'});self.assertEqual(self.s.review_data()['totals']['scanned'],0)
        self.s.sample({'key':'65:1','action':'undo'});self.assertEqual(self.s.review_data()['totals']['scanned'],1)
    def test_N10_quality_noise_edges_gaps_acceptance(self):
        raw=np.full((150,150),255,np.uint8);raw[40:110,60:65]=0;raw[0,0]=0
        self.assertNotIn('touches_writing_edge',[e['flag'] for e in inspect_ink(raw)])
        raw[20:80,0:6]=0
        evidence=inspect_ink(raw);edge=next(e for e in evidence if e['flag']=='touches_writing_edge');self.assertIn('左',edge['sides'])
        natural=np.full((150,150),255,np.uint8);natural[20:80,30:36]=0;natural[90:100,80:110]=0
        self.assertNotIn('possible_ink_break',[e['flag'] for e in inspect_ink(natural)])
        gap=np.full((150,150),255,np.uint8);gap[40:48,25:75]=0;gap[40:48,77:125]=0
        self.assertIn('possible_ink_break',[e['flag'] for e in inspect_ink(gap)])
        self.s.set_scope('A');v=self.sample('A',1);v['flags']=['touches_writing_edge'];self.s.sample({'key':'65:1','action':'approve'})
        self.assertTrue(v['quality_accepted']);self.assertEqual(v['flags'],['touches_writing_edge'])
    def test_N11_legacy_candidates_not_last_supplement(self):
        self.wait('template',{'text':'ABC'});self.wait('template',{'text':'A'})
        del self.s.state['target'];self.s.save();self.s.open(self.s.root)
        self.assertEqual(self.s.state['target']['text'],'ABC');self.assertTrue(self.s.state['target']['needs_review'])
        self.assertEqual(len(self.s.state['target']['candidates']),2)
    def test_N13_N14_N15_preview_geometry_and_no_mutation(self):
        before=self.s.snapshot();result=self.s.dispatch('template_preview',{'text':TEXT,'page':2})
        self.assertEqual(result['pages'],2);self.assertEqual(result['page'],2);self.assertEqual(result['capacity'],15)
        self.assertTrue(result['image'].startswith('data:image/png;base64,'));self.assertEqual(before,self.s.snapshot())
        full=make_manifest(TEXT,'A4',5,3,24000,'blank',{})
        single=make_manifest(TEXT,'A4',5,3,24000,'blank',{},preview_page=2)
        self.assertEqual(full['pages'][1],single['pages'][0]);self.assertEqual(len(single['pages'][0]['characters']),4)
        for entry in single['pages'][0]['characters']:self.assertEqual(len(entry['cells']),5)
    def test_N16_N17_preview_invalid_large_lazy_cache(self):
        with self.assertRaises(ValueError):preview({'text':TEXT,'rows':15,'cols':10,'margin':50})
        text=self.s.dispatch('preset',{'name':'7000'})
        start=time.monotonic();first=preview({'text':text,'page':467});elapsed=time.monotonic()-start
        second=preview({'text':text,'page':467});self.assertEqual(first,second);self.assertGreater(render_page.cache_info().hits,0)
        self.assertEqual(first['pages'],467);self.assertLess(elapsed,10)
        self.assertEqual(preview({'text':'A','page':99})['page'],1)
        self.assertEqual(preview({'text':''})['pages'],0)
    def test_N18_missing_preview_and_generation(self):
        self.s.set_scope('AB')
        for i in range(1,6):self.sample('A',i)
        result=self.s.dispatch('template_preview',{'text':'ignored','missing':True});self.assertEqual(result['count'],1)
        self.wait('template',{'text':'ignored','missing':True})
        m=load_manifest(self.s.file(self.s.state['templates'][-1]['manifest']))
        self.assertEqual(m['pages'][0]['characters'][0]['text'],'B');self.assertEqual(self.s.state['target']['text'],'AB')
    def test_font_export_uses_only_target(self):
        self.s.set_scope('A')
        for c in 'AB':
            for i in range(1,6):
                v=self.sample(c,i);self.s.approve_version(v,'manual','test')
        job=self.wait('font',{'family':'ScopeAcceptance','formats':['ttf','otf','woff2'],'static':True})
        self.assertEqual(list(job['payload']['snapshot']),['65']);self.assertGreater(len(self.s.state['fonts'][-1]['files']),3)
        self.s.dispatch('export',{'kind':'project','destination':str(self.root/'project.myfonts')});self.assertTrue((self.root/'project.myfonts').exists())

if __name__=='__main__':unittest.main()
