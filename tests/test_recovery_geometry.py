from pathlib import Path
import tempfile
import time
import unittest

import cv2
import numpy as np
from PIL import Image, ImageDraw

from myfonts.geometry import manual_rectify, remap_controls, auto_dewarp
from myfonts.service import Service
from myfonts.template import generate
from myfonts.scan import page_images, import_scans


class RecoveryGeometryTests(unittest.TestCase):
    def setUp(self):
        self.directory=tempfile.TemporaryDirectory()
        self.addCleanup(self.directory.cleanup)
        self.root=Path(self.directory.name)

    def test_local_field_corrects_smooth_warp_and_preserves_orientation(self):
        y,x=np.indices((600,500),dtype='float32')
        original=np.full((600,500),255,np.uint8)
        for value in range(30,580,40): cv2.line(original,(20,value),(480,value),0,2)
        dx=4*np.sin(y/600*np.pi)*np.sin(x/500*np.pi)
        dy=7*np.sin(x/500*np.pi)*np.sin(y/600*np.pi)
        warped=cv2.remap(original,x-dx,y-dy,cv2.INTER_LINEAR,borderValue=255)
        points=[]
        for cy in range(40,580,40):
            for cx in range(30,490,40): points.append([cx,cy,dx[cy,cx],dy[cy,cx]])
        corrected,info=remap_controls(warped,np.array(points),150)
        self.assertTrue(info['applied'])
        self.assertLess(np.mean(abs(corrected.astype(float)-original)),np.mean(abs(warped.astype(float)-original))*.65)

    def test_manual_homography_without_markers(self):
        image=np.full((600,500),255,np.uint8)
        cv2.rectangle(image,(80,90),(420,510),0,3)
        manifest={'width_um':50000,'height_um':60000}
        points=[{'source':[x,y],'target':[x*100,y*100]} for x,y in [(50,50),(450,50),(450,550),(50,550)]]
        normalized,_,info=manual_rectify(image,manifest,254,points)
        self.assertEqual(normalized.shape,image.shape)
        self.assertTrue(info['manual'])
        self.assertLess(np.mean(abs(normalized.astype(float)-image)),1)

    def test_resume_scan_uses_saved_page_checkpoint(self):
        pdf,_,manifest=generate(self.root/'template','AB',rows=1,cols=1)
        images=[Image.fromarray(image) for _,image in page_images(pdf,300)]
        scan=self.root/'scan.pdf'
        images[0].save(scan,save_all=True,append_images=images[1:],resolution=300)
        output=self.root/'scan'
        calls=[]
        def progress(row): calls.append(row['source_page'])
        with self.assertRaises(InterruptedError):
            import_scans([scan],manifest,output,300,resume=True,progress=progress,cancelled=lambda:len(calls)>=1)
        self.assertEqual(calls,[1])
        report=import_scans([scan],manifest,output,300,resume=True,progress=progress)
        self.assertEqual(calls,[1,2])
        self.assertEqual(len(report['pages']),2)

    def test_project_versions_deletion_undo_and_restart(self):
        service=Service()
        self.addCleanup(lambda:service.pool.shutdown(wait=True))
        service.open(self.root/'project',True)
        image=Image.new('L',(100,100),255)
        ImageDraw.Draw(image).line([(30,10),(60,90)],fill=0,width=4)
        import io,base64
        buffer=io.BytesIO();image.save(buffer,format='PNG')
        service.sample({'key':'65:1','action':'edit','data':base64.b64encode(buffer.getvalue()).decode()})
        first=service.active('65:1')['file']
        service.sample({'key':'65:1','action':'delete'})
        self.assertIsNone(service.active('65:1'))
        service.sample({'key':'65:1','action':'undo'})
        self.assertEqual(service.active('65:1')['file'],first)
        service.state['jobs'].append({'id':'interrupted','status':'running','kind':'scan','payload':{}})
        service.save()
        # Simulate the OS releasing the project mutex after the original process exits.
        from myfonts.ownership import release
        release(service.project_handle)
        service.project_handle = None
        reopened=Service();self.addCleanup(lambda:reopened.pool.shutdown(wait=True))
        reopened.open(self.root/'project')
        self.assertEqual(reopened.state['jobs'][-1]['status'],'paused')
        self.assertEqual(reopened.active('65:1')['file'],first)

    def test_resume_reconciles_page_committed_before_sample_state(self):
        project=self.root/'project'
        service=Service();service.open(project,True)
        template_dir=project/'templates';template_dir.mkdir()
        pdf,manifest_path,manifest=generate(template_dir/'template','A')
        service.state['templates'].append({'id':manifest['template_id'],
            'pdf':str(pdf.relative_to(project)),'manifest':str(manifest_path.relative_to(project))})
        service.state['characters']['65']='A'
        source=project/'sources/recover/0000-input.pdf'
        source.parent.mkdir(parents=True)
        import shutil
        shutil.copyfile(pdf,source)
        import_scans([source],manifest,project/'scans/recover',180,resume=True)
        service.state['jobs'].append({'id':'recover','kind':'scan','status':'paused',
            'payload':{'files':[str(self.root/'unavailable/input.pdf')],
                       'template':manifest['template_id'],'dpi':180}})
        service.save()
        service.resume('recover')
        service.pool.shutdown(wait=True)
        self.assertEqual(service.state['jobs'][-1]['status'],'complete',service.state['jobs'][-1])
        self.assertEqual(len(service.state['samples']),5)
        self.assertTrue(service.file(service.active('65:1')['file']).exists())

    def test_deleted_slot_is_included_in_supplement_template(self):
        service=Service();service.open(self.root/'supplement',True)
        service.set_scope('A')
        for slot in range(1,6):
            service.state['samples'][f'65:{slot}']=[{'file':'placeholder.png','approved':True,'flags':[]}]
        service.sample({'action':'delete','key':'65:3'})
        service.start('template',{'missing':True,'text':''})
        service.pool.shutdown(wait=True)
        self.assertEqual(service.state['jobs'][-1]['status'],'complete',service.state['jobs'][-1])
        from myfonts.layout import load_manifest
        manifest=load_manifest(service.file(service.state['templates'][-1]['manifest']))
        self.assertEqual(manifest['pages'][0]['characters'][0]['text'],'A')


if __name__=='__main__': unittest.main()
