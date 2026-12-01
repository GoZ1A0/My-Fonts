import os
import tempfile
import time
import unittest
from pathlib import Path
from PIL import Image, ImageDraw
from myfonts.service import Service

class AssistanceTests(unittest.TestCase):
    def setUp(self):
        self.tmp=tempfile.TemporaryDirectory();self.previous=os.environ.get('MYFONTS_PROFILE');os.environ['MYFONTS_PROFILE']=self.tmp.name+'/profile'
        self.s=Service();self.s.open(self.tmp.name+'/project',True,'variants');self.s.set_scope('未末土士日目.−')
        image=Image.new('L',(80,80),255);ImageDraw.Draw(image).rectangle((20,15,55,65),outline=0,width=3)
        image.save(self.s.root/'ink.png')
        self.s.state['samples']['26410:3']=[{'id':'real','approved':True,'file':'ink.png','scan_origin':True}];self.s.save()
    def tearDown(self):
        self.s.pool.shutdown(wait=True);self.s.dispatch('close')
        if self.previous is None:os.environ.pop('MYFONTS_PROFILE',None)
        else:os.environ['MYFONTS_PROFILE']=self.previous
        self.tmp.cleanup()
    def bound(self):return {'project_id':self.s.state['id'],'version':self.s.state['version_head']}
    def finish(self,result):
        job=next(j for j in self.s.state['jobs'] if j['id']==result['job_id'])
        for _ in range(200):
            if job['status'] in {'complete','failed'}:break
            time.sleep(.02)
        self.assertEqual(job['status'],'complete',job.get('message'));return job
    def test_all_slots_and_ai_ancestry(self):
        self.assertEqual(self.s.reference_pool()[0]['key'],'26410:3')
        self.s.state['samples']['26411:1']=[{'id':'ai','source':'sdt','file':'ink.png','approved':True},{'id':'edit','source':'editor','parent_version':'ai','file':'ink.png','approved':True}]
        self.assertEqual(len(self.s.reference_pool()),1)
        self.assertEqual(self.s.reference_pool('未'),[])
    def test_repair_preserves_original_until_accept(self):
        result=self.s.dispatch('repair_sample',{**self.bound(),'keys':['26410:3'],'sample_versions':{'26410:3':'real'},'method':'threshold'})
        self.finish(result);self.assertEqual(self.s.active('26410:3')['id'],'real')
        candidate=self.s.state['candidates']['26410:3'][0];self.assertFalse(candidate['approved']);self.assertTrue(self.s.genuine(candidate));self.assertTrue(candidate['scan_origin']);self.assertEqual(candidate['raw_file'],'ink.png')
        listed=self.s.ai_dispatch('list_review_items',{})
        self.assertTrue(any(c.get('staged') for c in listed['items']))
        self.assertTrue(next(r for r in self.s.review_data()['rows'] if r['cp']=='26410')['ai_pending'])
        self.s.dispatch('select_candidate',{**self.bound(),'key':'26410:3','candidate_id':candidate['id']})
        self.assertFalse(self.s.active('26410:3')['approved'])
        self.assertFalse(self.s.state['candidates']['26410:3'])
        self.s.dispatch('sample',{'key':'26410:3','action':'undo'});self.assertEqual(self.s.active('26410:3')['id'],'real')
    def test_checks_are_not_approval_or_recognition(self):
        result=self.s.dispatch('review_samples',{**self.bound(),'keys':['26410:3']});job=self.finish(result)
        assessment=job['result']['items'][0];self.assertEqual(assessment['character_correctness'],'not_evaluated');self.assertEqual(assessment['personal_style'],'requires_user')
    def test_stale_sample_fails_without_candidate(self):
        result=self.s.dispatch('repair_sample',{**self.bound(),'keys':['26410:3'],'sample_versions':{'26410:3':'stale'}})
        job=next(j for j in self.s.state['jobs'] if j['id']==result['job_id'])
        self.s.pool.shutdown(wait=True);self.assertEqual(job['status'],'failed');self.assertFalse(self.s.state.get('candidates'))
    def test_configuration_not_project_snapshot(self):
        self.s.dispatch('assistant_config',{'values':{'reference_count':32,'model_config':'local.json'}})
        self.assertNotIn('model_config',self.s.state['settings']);self.assertEqual(self.s.local_config()['reference_count'],32)
