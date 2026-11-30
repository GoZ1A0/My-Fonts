"""Localized, scale-normalized image evidence; never character recognition."""
import cv2
import numpy as np

RULE_VERSION = 'image-quality-2'

def inspect_ink(raw, dpi=300, threshold=180):
    ink = raw < threshold
    count = int(ink.sum())
    h,w = raw.shape
    edge = max(2, round(.4*dpi/25.4))
    scale = dpi/300
    minimum = max(3, round(5*scale*scale))
    n,labels,stats,_ = cv2.connectedComponentsWithStats(ink.astype(np.uint8))
    substantive = np.zeros_like(ink)
    for i in range(1,n):
        if stats[i,cv2.CC_STAT_AREA] >= minimum: substantive |= labels==i
    evidence=[]
    if count < max(4,round(.000025*raw.size)):
        evidence.append(dict(flag='blank_or_very_pale', reason='阈值分割后有效笔迹不足。', regions=[[0,0,w,h]],
                             suggestion='对照原图；调整提取阈值，或补写。', ink_pixels=count, threshold=threshold))
    else:
        sides=[];regions=[]
        for side,region,found in [('上',[0,0,w,edge],substantive[:edge].any()),('下',[0,h-edge,w,edge],substantive[-edge:].any()),
                                  ('左',[0,0,edge,h],substantive[:,:edge].any()),('右',[w-edge,0,edge,h],substantive[:,-edge:].any())]:
            if found: sides.append(side);regions.append(region)
        if sides: evidence.append(dict(flag='touches_writing_edge',reason='有效连通笔迹接近写字框边缘 0.4 mm。',
                                       sides=sides,regions=regions,suggestion='对照原扫描；笔画完整可人工接受，截断则重新取样或补写。'))
        radius=max(1,round(dpi/300))
        closed=cv2.morphologyEx(substantive.astype(np.uint8),cv2.MORPH_CLOSE,np.ones((radius*2+1,radius*2+1),np.uint8))
        bridges=(closed.astype(bool)&~ink).astype(np.uint8)
        gaps,_,boxes,_=cv2.connectedComponentsWithStats(bridges)
        regions=[]
        for i in range(1,gaps):
            x,y,bw,bh,area=map(int,boxes[i])
            # Only narrow bridges between substantial components, not standalone dots.
            local=labels[max(0,y-radius*2):min(h,y+bh+radius*2),max(0,x-radius*2):min(w,x+bw+radius*2)]
            ids=[j for j in np.unique(local) if j and stats[j,cv2.CC_STAT_AREA]>=max(20,round(30*scale*scale))]
            if len(ids)>=2 and area>=minimum and min(bw,bh)<=radius*2+1:
                regions.append([max(0,x-3),max(0,y-3),min(w-x+3,bw+6),min(h-y+3,bh+6)])
        if regions: evidence.append(dict(flag='possible_ink_break',reason='相邻较大笔迹之间存在短而窄的间隙；可能是自然分笔。',
                                          regions=regions,suggestion='放大对照原图；自然分笔可人工接受，缺笔可编辑或补写。'))
    for item in evidence: item.update(rules=RULE_VERSION, image_size=[w,h])
    return evidence
