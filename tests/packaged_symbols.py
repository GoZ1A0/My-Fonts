"""Installed engine: expansion, handwritten symbol scan, merged cmap, import overlap policies."""
import json
from pathlib import Path
import subprocess
import sys
import time
from PIL import Image,ImageDraw
from fontTools.ttLib import TTFont
from myfonts.scan import page_images
from myfonts.layout import load_manifest
root=Path(sys.argv[1]);root.mkdir(parents=True,exist_ok=True)
p=subprocess.Popen([sys.argv[2]],stdin=subprocess.PIPE,stdout=subprocess.PIPE,stderr=subprocess.PIPE,text=True,encoding='utf-8');seq=0

def rpc(op,**args):
    global seq
    seq+=1;p.stdin.write(json.dumps(dict(id=seq,op=op,args=args),ensure_ascii=False)+'\n');p.stdin.flush()
    r=json.loads(p.stdout.readline())
    if 'error' in r:raise RuntimeError(r)
    return r['result']
def job(kind,**payload):
    id=rpc('start',kind=kind,payload=payload)
    for _ in range(3000):
        state=rpc('state')['project'];j=next(j for j in state['jobs'] if j['id']==id)
        if j['status']=='failed':raise RuntimeError(j)
        if j['status']=='complete':return state
        time.sleep(.05)
    raise TimeoutError(kind)
def scan_template(project,record):
    manifest=load_manifest(project/record['manifest']);sources=[]
    for index,array in page_images(project/record['pdf'],300):
        im=Image.fromarray(array);d=ImageDraw.Draw(im)
        for entry in manifest['pages'][index-1]['characters']:
            for cell in entry['cells']:
                x,y,w,h=[round(v*300/25400) for v in cell['ink_rect']]
                c=entry['text']
                if c in '.:':
                    d.ellipse((x+w*.5,y+h*.6,x+w*.5+5,y+h*.6+5),fill=0)
                    if c==':':d.ellipse((x+w*.5,y+h*.4,x+w*.5+5,y+h*.4+5),fill=0)
                else:
                    d.line((x+w*.25,y+h*.45,x+w*.75,y+h*.45),fill=0,width=3)
                    if c=='=':d.line((x+w*.25,y+h*.65,x+w*.75,y+h*.65),fill=0,width=3)
                    elif c not in '−-':d.line((x+w*.45,y+h*.25,x+w*.45,y+h*.75),fill=0,width=4)
        file=root/f'{record["id"]}-{index}.png';im.save(file);sources.append(str(file))
    return sources
try:
    project=root/'project';rpc('create',path=str(project))
    state=job('template',text='永A');rec=state['templates'][-1];sources=scan_template(project,rec)
    job('scan',template=rec['id'],files=sources,dpi=300)
    job('confirm',codes=state['target']['order'],method='batch')
    before=rpc('state')['project']['samples']
    result=rpc('merge_apply',text='A−-=.:');assert result['added']=='−-=.:'
    state=rpc('state')['project'];assert state['samples']==before
    state=job('template',**state['template_config']);rec=state['templates'][-1];sources=scan_template(project,rec)
    job('scan',template=rec['id'],files=sources,dpi=300)
    state=job('confirm',codes=state['target']['order'],method='batch')
    totals=rpc('review')['totals'];assert totals['approved']==35,totals
    state=job('font',family='MergedSymbols',formats=['ttf','otf','woff2'],static=True)
    for f in state['fonts'][-1]['files']:
        if f.endswith(('.ttf','.otf','.woff2')):
            with TTFont(project/f) as font:assert all(ord(c) in font.getBestCmap() for c in '永A−-=.:')
    rpc('export',kind='project',destination=str(root/'merged.myfonts'))
    rpc('close');rpc('open',path=str(project));assert rpc('review')['totals']==totals
    # Import original identity into another project and prove rescan preserves approved versions by default.
    rpc('close');rpc('create',path=str(root/'receiver'))
    args=dict(pdf=str(project/rec['pdf']),manifest=str(project/rec['manifest']))
    rpc('merge_apply',**args);rpc('merge_apply',**args);assert len(rpc('state')['project']['templates'])==1
    state=job('scan',template=rec['id'],files=sources,dpi=300)
    state=job('confirm',codes=state['target']['order'],method='batch');approved=rpc('review')['totals']['approved'];assert approved==25
    state=job('scan',template=rec['id'],files=sources,dpi=300,overlap_policy='keep');assert rpc('review')['totals']['approved']==25
    assert all(len(v)==2 and v[-1].get('preserved_import') for v in state['samples'].values())
    state=job('scan',template=rec['id'],files=sources,dpi=300,overlap_policy='new');assert rpc('review')['totals']['approved']==0
    assert all(len(v)==3 for v in state['samples'].values())
    result=dict(result='PASS',characters=7,confirmed=35,unicode='永A−-=.:',formats=['ttf','otf','woff2'],import_identity=rec['id'],keep_approved=25,new_version_approved=0,reopen='PASS')
    (root/'symbols-results.json').write_text(json.dumps(result,ensure_ascii=False,indent=2),encoding='utf-8')
    print('PASS: expanded mixed font; 35 scanned/approved slots; dots and distinct minus; 3 formats; external identity; overlap keep/new; reopen')
finally:
    p.stdin.close();p.wait(timeout=60);assert p.returncode==0,p.stderr.read()
