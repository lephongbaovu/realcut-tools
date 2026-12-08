import sys; sys.path.insert(0,'/home/claude/vr')
from vrshot import *
H_=[a for a in D['amenities'] if a['id'].startswith('h') and not a.get('noPin')]
keys=[(0,62,74,54),(1.5,66,73,58),(6.3,122,60,90),(9.25,130,58,93)]
c=cube('s252'); dr=drone('s252')
def scr(a,t):
    y,p,f=cam(keys,t); yy,pp,_=ypr(a['lat'],a['lng'],0,dr); return c.project([vec(yy,pp)],y,p,f)[0]
def ok(q,lo=0.16): return q and 30<q[0]<W-30 and lo*H<q[1]<0.9*H
pins=[LOTPIN(0.15)]; boxes=[]; sched=[]
cand=[]
for a in H_:
    d=a['distance_km']*1000
    tt=1.0+(min(d,900)/900)**0.75*6.8
    while tt<9.0 and not ok(scr(a,tt)): tt+=0.1
    if tt<9.0: cand.append((tt,d,a))
cand.sort(key=lambda x:x[0]); prev=0.8
for tt,d,a in cand:
    tt=max(tt,prev+0.12)
    if tt>9.05: break
    q=scr(a,tt)
    if not ok(q): continue
    prev=tt
    name=a['name'].split('(')[0].split(' - ')[0].strip()
    if name.isupper(): name=name.title()
    gw=len(name)*13+20; box=(q[0]+12,q[1]-26,q[0]+16+gw,q[1]+14)
    ql=c.project([vec(*ypr(LOT[0],LOT[1],0,dr)[:2])],*cam(keys,tt))[0]
    lbox=(ql[0]-150,ql[1]-230,ql[0]+150,ql[1]-100) if ql else (0,0,0,0)
    lab = d<=250 and not (box[2]>=lbox[0] and box[0]<=lbox[2] and box[3]>=lbox[1] and box[1]<=lbox[3]) and q[1]>0.34*H and all(box[2]<b[0] or box[0]>b[2] or box[3]<b[1] or box[1]>b[3] for b in boxes) and box[2]<W-50
    if lab: boxes.append(box)
    pins.append(dict(lat=a['lat'],lng=a['lng'],t0=round(tt,2),small=True,label=name if lab else ''))
    sched.append((a['id'],round(tt,2),bool(lab)))
print(len(sched),sum(1 for s in sched if s[2]),sched[:12])
json.dump(sched,open('/home/claude/vr/hs_sched.json','w'))
shot('/home/claude/vr/out/VR_HS.mp4','s252',9.25,keys,pins,tone='rose',pin_sfx=False)
