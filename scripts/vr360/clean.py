import sys; sys.path.insert(0,'/home/claude/vr')
from cube import *
import cv2, numpy as np, json, os
L=json.load(open('/home/claude/vrsrc/data.json'))['lot']
RV=np.float32(json.load(open('/home/claude/vr/ranh_vertices.json')))
R=cv2.imread('/home/claude/vr/ranh_clean.jpg')
def dface(dr,N,lat,lng):
    y,p,_=ypr(lat,lng,0,dr); d=vec(y,p); ay=abs(d[1]); return ((d[0]/ay+1)/2*N,(1+d[2]/ay)/2*N)
for sid,src in [('s66','/home/claude/vrsrc/s66'),('s128','/home/claude/vrsrc/s128'),('s252','/home/claude/vrsrc/s252f')]:
    dr=drone(sid); F=cv2.imread(src+'/face_d.jpg'); N=F.shape[0]
    FV=np.float32([dface(dr,N,a,b) for a,b in L['polygon_wgs84']])
    Hm,_=cv2.findHomography(RV,FV)
    warp=cv2.warpPerspective(R,Hm,(N,N),flags=cv2.INTER_CUBIC)
    foot=cv2.warpPerspective(np.ones(R.shape[:2],np.float32),Hm,(N,N))
    # vùng thay: đa giác lô nở rộng (chứa nhãn cạnh, chữ giữa lô, chấm đỉnh)
    sc=dr['alt']; px=np.linalg.norm(FV[0]-FV[1])/18.84   # px/m
    reg=np.zeros((N,N),np.uint8); cv2.fillPoly(reg,[np.round(FV).astype(np.int32)],255)
    reg=cv2.dilate(reg,cv2.getStructuringElement(cv2.MORPH_ELLIPSE,(int(px*2.6)|1,int(px*2.6)|1)))
    reg=(reg>0).astype(np.float32)*(foot>0.99)
    m=cv2.GaussianBlur(reg,(0,0),max(1.5,px*0.35))
    # cân màu ảnh ranh về mặt ảnh VR trong vùng thay
    sel=reg>0.5
    lab_w=cv2.cvtColor(warp,cv2.COLOR_BGR2LAB).astype(np.float32); lab_f=cv2.cvtColor(F,cv2.COLOR_BGR2LAB).astype(np.float32)
    ring=(cv2.dilate(reg.astype(np.uint8),np.ones((int(px*3)+3,int(px*3)+3),np.uint8))>0)&~sel
    mw,sw=lab_w[sel].mean(0),lab_w[sel].std(0); mf,sf=lab_f[ring].mean(0),lab_f[ring].std(0)
    lab_w=(lab_w-mw)/sw*sf+mf
    warp=cv2.cvtColor(np.clip(lab_w,0,255).astype(np.uint8),cv2.COLOR_LAB2BGR)
    out=(F*(1-m[...,None])+warp*m[...,None]).astype(np.uint8)
    # đường vàng + nhãn vàng ngoài vùng thay → inpaint
    hsv=cv2.cvtColor(out,cv2.COLOR_BGR2HSV)
    band=np.zeros((N,N),np.uint8); cv2.fillPoly(band,[np.round(FV).astype(np.int32)],255)
    band=cv2.dilate(band,cv2.getStructuringElement(cv2.MORPH_ELLIPSE,(int(px*9)|1,int(px*9)|1)))
    nav=((hsv[...,0]>=85)&(hsv[...,0]<=128)&(hsv[...,1]>=50)&(hsv[...,2]<=85)).astype(np.uint8)*255
    nav=cv2.bitwise_and(nav,band); nav=cv2.morphologyEx(nav,cv2.MORPH_CLOSE,np.ones((int(px*0.6)|1,int(px*0.6)|1),np.uint8))
    pills=np.zeros_like(nav); n_,lab_,st_,_=cv2.connectedComponentsWithStats(nav)
    for i in range(1,n_):
        cnt=np.column_stack(np.where(lab_==i))[:,::-1].astype(np.float32)
        if len(cnt)<20: continue
        (cx_,cy_),(w_,h_),a_=cv2.minAreaRect(cnt); L_,S_=max(w_,h_)/px,min(w_,h_)/px
        if 1.2<=L_<=5.5 and 0.45<=S_<=1.8:
            box=cv2.boxPoints(((cx_,cy_),(w_+px*0.5,h_+px*0.5),a_)); cv2.fillPoly(pills,[np.round(box).astype(np.int32)],255)
    for q in FV: cv2.circle(pills,(int(q[0]),int(q[1])),int(px*0.75)+2,255,-1)
    cen=FV.mean(0); circ=np.zeros_like(pills)
    for i in range(len(FV)):
        a=FV[i]; b=FV[(i+1)%len(FV)]
        if np.linalg.norm(b-a)/px<2.5: continue
        m_=(a+b)/2; d_=b-a; n_v=np.array([d_[1],-d_[0]])/np.linalg.norm(d_)
        if np.dot(n_v,m_-cen)<0: n_v=-n_v
        for off in (1.2,1.9,2.6):
            c_=m_+n_v*px*off; cv2.ellipse(circ,(int(c_[0]),int(c_[1])),(int(px*2.4),int(px*0.9)),float(np.degrees(np.arctan2(d_[1],d_[0]))),0,360,255,-1)
    wt=(((hsv[...,2]>150)&(hsv[...,1]<70))|((hsv[...,0]>=85)&(hsv[...,0]<=128)&(hsv[...,2]<=90))).astype(np.uint8)*255
    navn=cv2.dilate(((hsv[...,0]>=85)&(hsv[...,0]<=128)&(hsv[...,1]>=45)&(hsv[...,2]<=90)).astype(np.uint8)*255,np.ones((int(px*0.5)|1,int(px*0.5)|1),np.uint8))
    pills=cv2.bitwise_or(pills,cv2.dilate(cv2.bitwise_and(cv2.bitwise_and(wt,circ),navn),np.ones((3,3),np.uint8)))
    out=cv2.inpaint(out,pills,int(px*0.4)+3,cv2.INPAINT_TELEA)
    hsv=cv2.cvtColor(out,cv2.COLOR_BGR2HSV)
    yel=((hsv[...,0]>=20)&(hsv[...,0]<=36)&(hsv[...,1]>110)&(hsv[...,2]>165)).astype(np.uint8)*255
    P=[tuple(FV[4])]+[dface(dr,N,a,b) for a,b in L['beach_path']]
    band=np.zeros_like(yel); cv2.polylines(band,[np.round(np.array(P)).astype(np.int32)],False,255,int(px*9))
    pb=np.zeros_like(yel); cv2.polylines(pb,[np.round(FV).astype(np.int32)],True,255,int(px*2.5)+3)
    band=cv2.bitwise_or(band,pb) if band.shape==pb.shape else band
    yel=cv2.bitwise_and(yel,band)
    yel=cv2.morphologyEx(yel,cv2.MORPH_CLOSE,np.ones((int(px*1.2)|1,int(px*1.2)|1),np.uint8))
    yel=cv2.dilate(yel,np.ones((5,5),np.uint8))
    out=cv2.inpaint(out,yel,5,cv2.INPAINT_TELEA)
    hsv=cv2.cvtColor(out,cv2.COLOR_BGR2HSV)
    y2=((hsv[...,0]>=16)&(hsv[...,0]<=42)&(hsv[...,1]>60)&(hsv[...,2]>115)).astype(np.uint8)*255
    nb=np.zeros_like(y2); cv2.polylines(nb,[np.round(np.array(P)).astype(np.int32)],False,255,max(5,int(px*1.4)))
    y2=cv2.dilate(cv2.bitwise_and(y2,nb),np.ones((5,5),np.uint8))
    out=cv2.inpaint(out,y2,4,cv2.INPAINT_TELEA)
    d=f'/home/claude/vrsrc/{sid}c'; os.makedirs(d,exist_ok=True)
    for f in 'fblru': 
        if not os.path.exists(f'{d}/face_{f}.jpg'): os.symlink(f'{src}/face_{f}.jpg',f'{d}/face_{f}.jpg')
    cv2.imwrite(f'{d}/face_d.jpg',out,[cv2.IMWRITE_JPEG_QUALITY,93])
    c=FV.mean(0).astype(int); r=int(px*45)
    cv2.imwrite(f'/home/claude/chk/clean_{sid}.jpg',cv2.resize(np.concatenate([F[max(0,c[1]-r):c[1]+r,max(0,c[0]-r):c[0]+r],out[max(0,c[1]-r):c[1]+r,max(0,c[0]-r):c[0]+r]],1),(1200,600)))
    print(sid,px)
