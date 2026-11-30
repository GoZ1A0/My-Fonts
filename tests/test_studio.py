from pathlib import Path
import copy
import hashlib
import tempfile
import time
import unittest
from unittest.mock import patch
import numpy as np
from PIL import Image, ImageDraw
from fontTools.ttLib import TTFont
from myfonts.service import Service
from myfonts.template import generate, ASSETS
from myfonts.layout import load_manifest
from myfonts.quality import inspect_ink

class StudioTests(unittest.TestCase):
    def setUp(self):
        self.temp=tempfile.TemporaryDirectory();self.root=Path(self.temp.name)
        self.s=Service();self.s.open(self.root/'project',True)
    def tearDown(self):
        self.s.pool.shutdown(wait=True);self.temp.cleanup()
    def wait(self,kind,payload):
        id=self.s.dispatch('start',dict(kind=kind,payload=payload))
        for _ in range(2000):
            j=next(j for j in self.s.state['jobs'] if j['id']==id)
            if j['status'] in {'complete','failed','paused'}:break
            time.sleep(.01)
        self.assertEqual(j['status'],'complete',j)
        self.s.pool.submit(lambda:None).result()
        return j
    def test_3500_append_preview_and_idempotency(self):
        text=(ASSETS/'3500.txt').read_text(encoding='utf-8');self.s.set_scope(text)
        old=copy.deepcopy(self.s.state)
        result=self.s.merge_preview({'text':'ABC−-+永'})
        self.assertEqual(self.s.state,old)
        self.assertEqual(result['added'],'ABC−-+')
        self.s.merge_apply({'text':'ABC−-+永'})
        self.assertEqual(self.s.target_codes()[:3500],old['target']['order'])
        self.assertEqual(len(self.s.target_codes()),3506)
        self.assertEqual(self.s.state['template_config']['text'],'ABC−-+')
        count=len(self.s.version_list()['nodes']);self.s.merge_apply({'text':'ABC−-+永'})
        self.assertEqual(len(self.s.version_list()['nodes']),count)
        self.assertEqual(self.s.review_data()['totals']['slots'],3506*5)
        self.wait('template',self.s.state['template_config'])
        m=load_manifest(self.s.file(self.s.state['templates'][-1]['manifest']))
        self.assertEqual(''.join(c['text'] for p in m['pages'] for c in p['characters']),'ABC−-+')
    def test_external_identity_validation_dedup(self):
        pdf,manifest,m=generate(self.root/'external','A−-=')
        args=dict(pdf=str(pdf),manifest=str(manifest))
        self.s.merge_apply(args);self.s.merge_apply(args)
        self.assertEqual(len(self.s.state['templates']),1)
        self.assertEqual(self.s.state['templates'][0]['id'],m['template_id'])
        self.assertEqual(self.s.dispatch('template_info',{'id':m['template_id']}),m)
        before=copy.deepcopy(self.s.state);pdf.write_bytes(pdf.read_bytes()+b'bad')
        with self.assertRaises(ValueError):self.s.merge_apply(args)
        self.assertEqual(self.s.state,before)
    def test_copy_failure_atomic(self):
        pdf,manifest,m=generate(self.root/'external','A')
        before=copy.deepcopy(self.s.state)
        with patch('myfonts.merge.shutil.copyfile',side_effect=OSError('disk failure')):
            with self.assertRaises(OSError):self.s.merge_apply(dict(pdf=str(pdf),manifest=str(manifest)))
        self.assertEqual(self.s.state,before)
        self.s.dispatch('close');self.s.open(self.root/'project');self.assertEqual(self.s.target_codes(),[])
    def test_missing_reference_and_unicode(self):
        result=self.s.merge_preview({'text':'-−\U0001f9d1'})
        self.assertEqual(result['added_count'],3);self.assertIn('\U0001f9d1',result['missing_reference'])
    def test_graph_checkout_fork_and_archive(self):
        initial=self.s.state['version_head'];self.s.merge_apply({'text':'A'});first=self.s.state['version_head']
        self.s.merge_apply({'text':'B'});second=self.s.state['version_head']
        self.s.version_checkout(first);self.assertEqual(self.s.state['target']['text'],'A')
        self.s.merge_apply({'text':'C'});third=self.s.state['version_head']
        nodes={n['id']:n for n in self.s.version_list()['nodes']}
        self.assertEqual(nodes[second]['parent'],first);self.assertEqual(nodes[third]['parent'],first)
        self.assertIn(initial,nodes)
        self.s.export({'kind':'project','destination':str(self.root/'backup.myfonts')})
        self.s.dispatch('close');self.s.dispatch('restore',{'archive':str(self.root/'backup.myfonts'),'path':str(self.root/'restored')})
        self.assertEqual(self.s.state['version_head'],third);self.assertEqual(len(self.s.version_list()['nodes']),len(nodes))
        self.s.version_checkout(second);self.assertEqual(self.s.state['target']['text'],'AB')
    def test_small_dots_and_equal_are_usable_and_exported(self):
        self.s.merge_apply({'text':'.:=−-A永'})
        for c in '.:=−-A永':
            for slot in range(1,6):
                im=Image.new('L',(480,480),255);d=ImageDraw.Draw(im)
                if c in '.:':
                    d.ellipse((235,290,240,295),fill=0)
                    if c==':':d.ellipse((235,180,240,185),fill=0)
                else:
                    d.line((140,230,340,230),fill=0,width=3)
                    if c=='=':d.line((140,290,340,290),fill=0,width=3)
                name=f'{ord(c)}-{slot}.png';im.save(self.s.root/name)
                sample=dict(id=name,file=name,approved=True,flags=[])
                self.s.state['samples'][f'{ord(c)}:{slot}']=[sample]
                self.assertTrue(self.s.usable(sample,True),c)
                self.assertNotIn('blank_or_very_pale',[e['flag'] for e in inspect_ink(np.array(im))],c)
        self.wait('font',dict(family='SymbolsTest',formats=['ttf','otf','woff2'],static=True))
        font=self.s.state['fonts'][-1]
        with TTFont(self.s.file(next(f for f in font['files'] if f.endswith('.ttf')))) as ft:
            for c in '.:=−-A永':self.assertIn(ord(c),ft.getBestCmap())
        head=self.s.state['version_head'];self.s.version_checkout(self.s.version_list()['nodes'][-1]['id'])
        self.assertEqual(self.s.state['samples'],{})
        self.s.version_checkout(head);self.assertEqual(len(self.s.state['samples']),35)
