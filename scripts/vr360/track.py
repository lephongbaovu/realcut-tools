import cv2, numpy as np, json, sys
def load(path, scale=0.5):
    cap=cv2.VideoCapture(path); fr=[]
    while True:
        ok,f=cap.read()
        if not ok: break
        fr.append(cv2.cvtColor(cv2.resize(f,None,fx=scale,fy=scale,interpolation=cv2.INTER_AREA),cv2.COLOR_BGR2GRAY))
    return fr, cap.get(cv2.CAP_PROP_FPS)
def step(a,b,pt,rad=260):
    h,w=a.shape; m=np.zeros_like(a)
    x,y=int(min(max(pt[0],0),w-1)),int(min(max(pt[1],0),h-1)); cv2.rectangle(m,(max(0,x-rad),max(0,y-rad)),(min(w-1,x+rad),min(h-1,y+rad)),255,-1)
    p0=cv2.goodFeaturesToTrack(a,400,0.01,7,mask=m)
    if p0 is None or len(p0)<12: p0=cv2.goodFeaturesToTrack(a,600,0.01,7)
    p1,st,_=cv2.calcOpticalFlowPyrLK(a,b,p0,None,winSize=(21,21),maxLevel=3)
    g=st.ravel()==1
    H,_=cv2.findHomography(p0[g],p1[g],cv2.RANSAC,2.0)
    if H is None:
        p0=cv2.goodFeaturesToTrack(a,600,0.01,7); p1,st,_=cv2.calcOpticalFlowPyrLK(a,b,p0,None,winSize=(21,21),maxLevel=3); g=st.ravel()==1
        H,_=cv2.findHomography(p0[g],p1[g],cv2.RANSAC,2.0)
    q=cv2.perspectiveTransform(np.array([[pt]],np.float32),H)[0,0]
    return (float(q[0]),float(q[1]))
def track(path, ref_i, ref_pt, scale=0.5):
    fr,fps=load(path,scale); n=len(fr); P=[None]*n
    P[ref_i]=(ref_pt[0]*scale,ref_pt[1]*scale)
    for i in range(ref_i,n-1): P[i+1]=step(fr[i],fr[i+1],P[i])
    for i in range(ref_i,0,-1): P[i-1]=step(fr[i],fr[i-1],P[i])
    return [(p[0]/scale,p[1]/scale) for p in P], fps
if __name__=='__main__':
    path,ri,x,y,out=sys.argv[1],int(sys.argv[2]),float(sys.argv[3]),float(sys.argv[4]),sys.argv[5]
    P,fps=track(path,ri,(x,y)); json.dump({'fps':fps,'pts':P},open(out,'w'))
    print(len(P),fps)
