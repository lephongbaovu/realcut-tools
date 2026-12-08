import numpy as np, cv2, math
D2R=math.pi/180
class Cube:
    def __init__(s, d='/home/claude/vrsrc', scale=1.0):
        faces=[cv2.imread(f'{d}/face_{f}.jpg') for f in 'fblrud']
        if scale!=1: faces=[cv2.resize(x,None,fx=scale,fy=scale,interpolation=cv2.INTER_AREA) for x in faces]
        s.N=faces[0].shape[0]; s.atlas=np.concatenate(faces,axis=1)
    @staticmethod
    def basis(yaw,pitch):
        p,t=yaw*D2R,pitch*D2R
        fwd=np.array([math.sin(p)*math.cos(t),-math.sin(t),-math.cos(p)*math.cos(t)])
        right=np.array([math.cos(p),0,math.sin(p)])
        up=np.cross(right,fwd)
        return fwd,right,up
    def render(s,yaw,pitch,vfov,W=1080,H=1920):
        fwd,right,up=s.basis(yaw,pitch)
        tv=math.tan(vfov*D2R/2); th=tv*W/H
        i=(np.arange(W)+0.5)/W*2-1; j=(np.arange(H)+0.5)/H*2-1
        I,J=np.meshgrid(i,j)
        d=fwd[None,None,:]+I[...,None]*th*right-J[...,None]*tv*up
        x,y,z=d[...,0],d[...,1],d[...,2]; ax,ay,az=abs(x),abs(y),abs(z)
        col=np.zeros_like(x); row=np.zeros_like(x); fi=np.zeros(x.shape,np.int32)
        m=(az>=ax)&(az>=ay)&(z<0); fi[m]=0; col[m]=(x[m]/az[m]+1)/2; row[m]=(-y[m]/az[m]+1)/2
        m=(az>=ax)&(az>=ay)&(z>=0); fi[m]=1; col[m]=(-x[m]/az[m]+1)/2; row[m]=(-y[m]/az[m]+1)/2
        m=(ax>az)&(ax>=ay)&(x<0); fi[m]=2; col[m]=(-z[m]/ax[m]+1)/2; row[m]=(-y[m]/ax[m]+1)/2
        m=(ax>az)&(ax>=ay)&(x>=0); fi[m]=3; col[m]=(z[m]/ax[m]+1)/2; row[m]=(-y[m]/ax[m]+1)/2
        m=(ay>az)&(ay>ax)&(y>=0); fi[m]=4; col[m]=(x[m]/ay[m]+1)/2; row[m]=(1-z[m]/ay[m])/2#U
        m=(ay>az)&(ay>ax)&(y<0); fi[m]=5; col[m]=(x[m]/ay[m]+1)/2; row[m]=(1+z[m]/ay[m])/2
        N=s.N; mx=(np.clip(col*N,0.5,N-0.5)+fi*N-0.5).astype(np.float32); my=(np.clip(row*N,0.5,N-0.5)-0.5).astype(np.float32)
        return cv2.remap(s.atlas,mx,my,cv2.INTER_LINEAR,borderMode=cv2.BORDER_REPLICATE)
    def project(s,dirs,yaw,pitch,vfov,W=1080,H=1920):
        fwd,right,up=s.basis(yaw,pitch); tv=math.tan(vfov*D2R/2); th=tv*W/H
        out=[]
        for d in dirs:
            f=d@fwd
            if f<=0.01: out.append(None); continue
            u=(d@right)/f/th; v=(d@up)/f/tv
            out.append(((u+1)/2*W,(1-v)/2*H))
        return out
DR=dict(lat=13.005581707484849,lng=109.37611116145455,alt=252.088)
def ypr(lat,lng,elev=0,DR=DR):
    R=6378137; e=(lng-DR['lng'])*D2R*R*math.cos(DR['lat']*D2R); n=(lat-DR['lat'])*D2R*R
    dist=math.hypot(e,n); yaw=math.atan2(e,n); drop=dist*dist/(2*6371000)*0.87
    pitch=math.atan2(DR['alt']-elev+drop,dist); return yaw/D2R,pitch/D2R,dist
def vec(yaw,pitch):
    f,_,_=Cube.basis(yaw,pitch); return f

import json as _j
TOUR=_j.load(open('/home/claude/vrsrc/tour.json'))
def drone(sid): return [s['drone'] for s in TOUR['scenes'] if s['id']==sid][0]
SDIR={'s252':'/home/claude/vrsrc/s252c','s128':'/home/claude/vrsrc/s128c','s66':'/home/claude/vrsrc/s66c'}
