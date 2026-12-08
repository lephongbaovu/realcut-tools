import sys; sys.path.insert(0,'/home/claude/vr')
from vrshot import *
import ov, math
O='/home/claude/vr/out/'
EDGES=['18,84','0,77','6,17','15,00','0,97','8,43','4,95','5,34','16,67']
PL=L['polygon_wgs84']
def proj(c,dr,y,p,f,pts,elev=0): return [c.project([vec(*ypr(a,b,elev,dr)[:2])],y,p,f)[0] for a,b in pts]
def edge_label(img,a,b,txt,cc,op):
    a=np.array(a);b=np.array(b);m=(a+b)/2;d=b-a
    ang=math.degrees(math.atan2(-d[1],d[0]))
    if ang>90: ang-=180
    if ang<-90: ang+=180
    n=np.array([d[1],-d[0]])/(np.linalg.norm(d)+1e-6)
    if np.dot(n,m-cc)<0: n=-n
    spr,base,lp,rx=ov.ingot_sprite(txt,32,'gold',0.02)
    h,w=spr.shape[:2];R=cv2.getRotationMatrix2D((w/2,h/2),ang,1.0)
    cs,sn=abs(R[0,0]),abs(R[0,1]);nw,nh=int(h*sn+w*cs),int(h*cs+w*sn);R[0,2]+=nw/2-w/2;R[1,2]+=nh/2-h/2
    sp=cv2.warpAffine(spr,R,(nw,nh),flags=cv2.INTER_LINEAR,borderValue=(0,0,0,0))
    pos=m+n*36; ov.blit(img,sp,pos[0]-nw/2,pos[1]-nh/2,op)
def run(name,sid,dur,keys,draw,ev=()):
    json.dump({'events':list(ev)},open(O+name+'_sfx.json','w'))
    c=cube(sid); dr=drone(sid)
    w=subprocess.Popen(['ffmpeg','-v','error','-y','-f','rawvideo','-pix_fmt','bgr24','-s',f'{W}x{H}','-r',str(FPS),'-i','-','-c:v','libx264','-preset','veryfast','-crf','16','-pix_fmt','yuv420p',O+name+'.mp4'],stdin=subprocess.PIPE)
    for fi in range(int(round(dur*FPS))):
        t=fi/FPS; ov.NOW['t']=t; y,p,f=cam(keys,t)
        img=grade(c.render(y,p,f)); draw(img,t,proj(c,dr,y,p,f,PL))
        w.stdin.write(img.tobytes())
    w.stdin.close(); w.wait(); print('ok',name)
which=sys.argv[1:]
if 'DT' in which:
    T0,TD=0.25,1.9
    def d(img,t,P):
        P=[np.array(q,np.float32) for q in P]; seg=[np.linalg.norm(P[(i+1)%9]-P[i]) for i in range(9)]; tot=sum(seg); cum=np.cumsum([0]+seg)
        fr=ov.ease((t-T0)/TD) if t>T0 else 0
        if fr>0:
            fb=ov._fillpoly_a(img.shape[:2],P)[...,None]*0.14*fr
            img[:]=np.clip(img*(1-fb)+np.array(ov.LGOLD[::-1],np.float32)*fb,0,255).astype(np.uint8)
            pts=ov.partial([q.tolist() for q in P],fr,closed=True); ov.aa_line(img,pts,ov.YEL,3.2,1.0,glow=0.35)
            if fr<1: ov.dot(img,pts[-1][0],pts[-1][1],6,(255,246,214),1.0)
        cc=np.mean(P,0)
        for i in range(9):
            if EDGES[i] in ('0,77','0,97'): continue
            tp=T0+TD*((cum[i]+seg[i]*0.6)/tot)
            if t<tp: continue
            edge_label(img,P[i],P[(i+1)%9],EDGES[i]+' m',cc,ov.ease((t-tp)/0.35))
        if fr>=1:
            for q in P: ov.dot(img,q[0],q[1],4.5,ov.LWHITE,min(1,(t-T0-TD)/0.3))
    run('DT','s66',5.3,[(0,0,79,56),(5.3,6,80,50)],d,[{'kind':'route','t':T0,'d':TD}])
def corner(name,ci,edges,dur,keys,small,big):
    def d(img,t,P):
        P=[np.array(q,np.float32) for q in P]
        fb=ov._fillpoly_a(img.shape[:2],P)[...,None]*0.12
        img[:]=np.clip(img*(1-fb)+np.array(ov.LGOLD[::-1],np.float32)*fb,0,255).astype(np.uint8)
        ov._glow_poly(img,[q.tolist() for q in P],ov.LGOLD,2,0.4,0.55)
        q=P[ci]
        # chấm góc trước, rồi 2 cạnh toả ra hai bên cùng lúc
        fr=ov.ease((t-0.35)/0.9)
        for path in edges:
            if fr>0: ov.aa_line(img,ov.partial([P[i].tolist() for i in path],fr),ov.YEL,5,1.0,glow=0.6)
        ph=(t%1.4)/1.4; a=ov.ease(t/0.3)
        ov.ring(img,q[0],q[1],12+40*ph,2.5,(1-ph)*0.9*a); ov.dot(img,q[0],q[1],13*a,ov.LGOLD,0.5); ov.dot(img,q[0],q[1],7.5*a,ov.LWHITE,1)
        # cột chú thích cắm tại góc
        ov.float_pin(img,q[0],q[1],t-0.55,small=small,big=big,stem=170,scale=1.0)
    run(name,'s66',dur,keys,d,[{'kind':'route','t':0.35,'d':0.9}])
if 'C1' in which: corner('C1',0,[[0,1,2],[0,8,7]],2.3,[(0,-62,79,56),(2.3,-56,80,53)],'Góc thứ nhất','Góc ngã ba')
if 'C2' in which: corner('C2',7,[[7,6,5,4],[7,8,0]],2.45,[(0,48,72,58),(2.45,54,73,55)],'Góc thứ 2','Góc cua')
