import sys; sys.path.insert(0,'/home/claude/vr')
from vrshot import *
import os
O=os.environ.get('VR_OUT','/home/claude/vr/out/')
A=[a for a in D['amenities']]
def am(i): return [a for a in A if a['id']==i][0]
which=sys.argv[1:]
if 'A' in which:
    shot(O+'VR_A.mp4','s252',3.2,[(0,96,72,60),(3.2,108,71,56)],[LOTPIN(0.15)],tone='rose')
if 'B' in which:
    shot(O+'VR_B.mp4','s252',3.7,[(0,25,74,60),(3.7,62,73,56)],[LOTPIN(0.15)])
if 'C' in which:
    hs=['h05','h06','h03','h01','h08','h00','h02','h04']
    pins=[LOTPIN(0.1)]+[dict(lat=am(h)['lat'],lng=am(h)['lng'],t0=0.7+0.42*i,small=True,label=am(h)['name'].split('(')[0].strip()) for i,h in enumerate(hs)]
    shot(O+'VR_C.mp4','s252',5.7,[(0,62,69,64),(5.7,78,70,58)],pins)
if 'D' in which:
    be=L['beach_path'][-1]
    shot(O+'VR_D.mp4','s252',5.0,[(0,52,75,56),(5.0,64,73,52)],[LOTPIN(0.15),dict(lat=be[0],lng=be[1],t0=3.3,kw=dict(label='Bãi biển',stem=80,scale=1.2))],[([LOT]+[tuple(q) for q in L['beach_path']],1.2,3.3,ov.LGOLD,3)],tone='rose')
if 'E' in which:
    items=[("Du lịch cộng đồng",0.08),("Lưu trú",2.08),("Văn hoá làng biển",2.88),("Nghề truyền thống",3.93),("Ẩm thực",4.70),("Đời sống ngư dân",5.33)]
    def cards(img,t):
        for i,(txt,t0) in enumerate(items):
            if t<t0: continue
            p=ov.ease((t-t0)/0.45); sz=54
            spr,base,lp,rx=ov.text_sprite(txt,'semi',sz,-0.01,False,0.5,False); gw=rx-lp
            cw,ch=gw+70,sz+48; y=int(H*(0.17+0.064*i)+(1-p)*28)
            x=int(W*0.07) if i%2==0 else int(W*0.93-cw)
            ov.crystal(img,x,y,cw,ch,p)
            ov.ink_text(img,txt,sz,x+35,y+ch/2+sz*0.36,ov.ease((t-t0-0.08)/0.4))
    shot(O+'VR_E.mp4','s252',6.3,[(0,40,70,66),(6.3,78,69,62)],[LOTPIN(0.2)],post=cards,tone='rose')
if 'M' in which:
    hv=am('p23'); air=am('p28'); be=L['beach_path'][-1]
    nam=[am('l00'),am('l02'),am('l03')]
    keys=[(0,-100,76,70),(0.9,-100,74,68),(1.65,-108,46,80),(2.25,-110,45,80),(3.4,-200,9,84),(5.85,-192,9,82),(6.7,-35,8,76),(8.15,-30,8,74),(8.95,67,52,80),(9.95,67,54,76)]
    pins=[LOTPIN(0.15,1.9),
          dict(lat=hv['lat'],lng=hv['lng'],t0=1.2,t1=2.55,kw=dict(label='Đại lộ Hùng Vương',big='500 m',stem=110,scale=1.0)),
          dict(lat=air['lat'],lng=air['lng'],t0=6.75,t1=8.3,kw=dict(label='Sân bay Tuy Hòa',big='6 km',stem=120,scale=1.0))]
    pins+=[dict(lat=a['lat'],lng=a['lng'],elev=a.get('elev',0),t0=3.3+0.35*i,t1=5.95,small=True,label=n) for i,(a,n) in enumerate(zip(nam,['Vịnh Vũng Rô','Núi Đá Bia','Mũi Điện']))]
    pins+=[dict(lat=be[0],lng=be[1],t0=8.85,kw=dict(label='Bãi biển',big='80 m',stem=110,scale=1.0)), LOTPIN(9.05,stem=50,scale=0.9)]
    lines=[([LOT,(hv['lat'],hv['lng'])],1.0,1.6,ov.LGOLD,2.5),([LOT]+[tuple(q) for q in L['beach_path']],8.8,9.4,ov.LGOLD,2.5)]
    shot(O+'VR_MAP.mp4','s252',9.95,keys,pins,lines,blur_thr=1.6,extra_ev=[dict(kind='out',t=2.25),dict(kind='out',t=5.95),dict(kind='out',t=8.2)])
if 'OPEN' in which:
    shot(O+'VR_OPEN.mp4','s252',7.0,[(0,20,58,74),(3.5,45,66,66),(7.0,66,71,58)],[LOTPIN(0.9)])
