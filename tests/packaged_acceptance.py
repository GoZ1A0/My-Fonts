"""Packaged worker end-to-end: real PDF, synthetic scan, 95 slots, five font variants."""
import json
from pathlib import Path
import subprocess
import sys
import time
import numpy as np
from PIL import Image,ImageDraw
from myfonts.scan import page_images
from myfonts.layout import load_manifest
root=Path(sys.argv[1]);root.mkdir(parents=True,exist_ok=True)
engine=Path(sys.argv[2])
process=subprocess.Popen([str(engine)],stdin=subprocess.PIPE,stdout=subprocess.PIPE,stderr=subprocess.PIPE,text=True,encoding='utf-8')
sequence=0

def rpc(op,**args):
    global sequence
    sequence+=1
    process.stdin.write(json.dumps(dict(id=sequence,op=op,args=args),ensure_ascii=False)+'\n');process.stdin.flush()
    result=json.loads(process.stdout.readline())
    if 'error' in result:raise RuntimeError(result['error'])
    return result['result']

def job(kind,**payload):
    identifier=rpc('start',kind=kind,payload=payload)
    for _ in range(3000):
        state=rpc('state')['project'];current=next(j for j in state['jobs'] if j['id']==identifier)
        if current['status']=='failed':raise RuntimeError(current['message'])
        if current['status']=='complete':return current,state
        time.sleep(.05)
    raise TimeoutError(kind)

try:
    text='永人山水火木中你我手写字体国好A7。，'
    rpc('create',path=str(root/'project'))
    _,state=job('template',text=text,rows=5,cols=3)
    record=state['templates'][-1]
    manifest=load_manifest(root/'project'/record['manifest'])
    sources=[]
    for index,array in page_images(root/'project'/record['pdf'],300):
        image=Image.fromarray(array);draw=ImageDraw.Draw(image)
        for char in manifest['pages'][index-1]['characters']:
            for cell in char['cells']:
                x,y,w,h=[round(v*300/25400) for v in cell['ink_rect']]
                n=cell['slot_no']
                draw.line([(x+w*.25,y+h*.75),(x+w*(.45+n*.015),y+h*.22),(x+w*.75,y+h*.75)],fill=0,width=4+n)
                draw.line([(x+w*.35,y+h*.56),(x+w*.65,y+h*.56)],fill=0,width=4+n)
        file=root/f'scan-{index}.png';image.save(file);sources.append(str(file))
    job('scan',files=sources,template=record['id'],dpi=300)
    before=rpc('review')['totals'];assert before['scanned']==19 and before['slots']==95 and before['missing']==0,before
    result,state=job('confirm',codes=state['target']['order'],method='batch')
    assert result['result']['approved']==95,result
    confirmed=rpc('review')['totals'];assert confirmed['approved']==95,confirmed
    job('font',family='MyFontsAcceptance19',formats=['ttf','otf','woff2'],static=True)
    state=rpc('state')['project'];font=state['fonts'][-1]
    for file in font['files']:assert (root/'project'/file).is_file(),file
    rpc('export',kind='project',destination=str(root/'acceptance.myfonts'))
    rpc('close');rpc('open',path=str(root/'project'));assert rpc('review')['totals']==confirmed
    result=dict(result='PASS',characters=19,slots=95,pages=len(manifest['pages']),before=before,confirmed=confirmed,font_files=font['files'],reopen='PASS')
    (root/'engine-results.json').write_text(json.dumps(result,ensure_ascii=False,indent=2),encoding='utf-8')
    print('PASS: packaged engine; 19 characters; 95 confirmed slots; 2 scan pages; font export and reopen')
finally:
    process.stdin.close();process.wait(timeout=30)
    assert process.returncode==0,process.stderr.read()
