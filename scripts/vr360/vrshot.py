import os
import sys, json, cv2, subprocess, numpy as np, math
sys.path.insert(0, '/home/claude/vr')
from cube import *
import ov
D = json.load(open('/home/claude/vrsrc/data.json')); L = D['lot']
LOT = tuple(np.mean(L['polygon_wgs84'], 0))
W, H, FPS = 1080, 1920, 30
_cubes = {}
_G = json.load(open('/home/claude/vr/grade.json'))
_Tm, _Ts = np.array(_G['T'][0], np.float32), np.array(_G['T'][1], np.float32)
_Sm, _Ss = np.array(_G['S'][0], np.float32), np.array(_G['S'][1], np.float32)
def grade(img, k=0.85):
    lab = cv2.cvtColor(img, cv2.COLOR_BGR2LAB).astype(np.float32)
    g = (lab - _Sm) / _Ss * _Ts + _Tm
    lab = lab + (g - lab) * k
    return cv2.cvtColor(np.clip(lab, 0, 255).astype(np.uint8), cv2.COLOR_LAB2BGR)
def cube(sid):
    if sid not in _cubes: _cubes[sid] = Cube(SDIR[sid])
    return _cubes[sid]

def cam(keys, t):
    """keys: [(t, yaw, pitch, fov)] — smoothstep giữa các mốc (yaw không quấn)."""
    if t <= keys[0][0]: return keys[0][1:]
    for a, b in zip(keys, keys[1:]):
        if t <= b[0]:
            u = (t - a[0]) / max(1e-6, b[0] - a[0]); u = u * u * (3 - 2 * u)
            return tuple(a[i] + (b[i] - a[i]) * u for i in (1, 2, 3))
    return keys[-1][1:]

def shot(out, sid, dur, keys, pins=(), lines=(), blur_thr=0.7, post=None, tone='gold', pin_sfx=True, extra_ev=()):
    ov.INGOT['tone'] = tone
    # tiếng: mỗi đoạn chạy viền ranh / đường khoảng cách = 'route' (tiếng chạy ranh), mỗi điểm hiện = 'pin' (tiếng "bóp") — anh Vũ 8/12
    ev = [dict(kind='route', t=round(pn['t0'], 3), d=0.7) for pn in pins if pn.get('prism')]
    ev += [dict(kind='route', t=round(l[1], 3), d=round(l[2] - l[1], 3)) for l in lines]
    if pin_sfx: ev += [dict(kind='pin', t=round(pn['t0'], 3)) for pn in pins if not pn.get('prism')]
    ev += list(extra_ev)
    json.dump({'events': sorted(ev, key=lambda e: e['t'])}, open(out.replace('.mp4', '_sfx.json'), 'w'))
    c = cube(sid); dr = drone(sid)
    def P(lat, lng, elev, y, p, f):
        yy, pp, dist = ypr(lat, lng, elev, dr)
        return c.project([vec(yy, pp)], y, p, f)[0]
    w = subprocess.Popen(['ffmpeg', '-v', 'error', '-y', '-f', 'rawvideo', '-pix_fmt', 'bgr24', '-s', f'{W}x{H}', '-r', str(FPS), '-i', '-',
                          '-c:v', 'libx264', '-preset', 'veryfast', '-crf', '16', '-pix_fmt', 'yuv420p', out], stdin=subprocess.PIPE)
    n = 0 if os.environ.get('VR_DRY') else int(round(dur * FPS))
    for fi in range(n):
        t = fi / FPS; ov.NOW['t'] = t
        y, p, f = cam(keys, t); y2, p2, f2 = cam(keys, t + 1 / FPS)
        sp = max(abs(y2 - y), abs(p2 - p))
        if sp > blur_thr:            # whip: nhoè chuyển động
            k = int(min(7, 2 + sp / blur_thr))
            acc = np.zeros((H, W, 3), np.float32)
            for j in range(k):
                yy, pp, ff = cam(keys, t + j / (k * FPS)); acc += c.render(yy, pp, ff)
            img = (acc / k).astype(np.uint8)
        else:
            img = c.render(y, p, f)
        img = grade(img)
        for ln in lines:            # (pts[(lat,lng)], t0, t1, color, th)
            pts, t0, t1, col, th = ln
            if t < t0: continue
            S = [P(a, b, 0, y, p, f) for a, b in pts]
            if any(s is None for s in S): continue
            ov.aa_line(img, ov.partial(S, ov.ease((t - t0) / (t1 - t0))), col, th, 1.0, glow=0.3)
        for pn in pins:             # dict(lat,lng,elev,t0,t1,kw)
            if not (pn['t0'] <= t <= pn.get('t1', 1e9)): continue
            q = P(pn['lat'], pn['lng'], pn.get('elev', 0), y, p, f)
            if q is None: continue
            op = min(1, (pn.get('t1', 1e9) - t) / 0.25)
            if pn.get('prism'):
                hm = pn.get('h', 32.0)
                B = [P(a, b_, 0, y, p, f) for a, b_ in L['polygon_wgs84']]
                T_ = [(q_[0], q_[1] - pn.get('hpx', 85)) for q_ in B] if all(B) else []
                if all(B) and T_: ov.prism_pin(img, B, T_, t - pn['t0'], op=op, scale=pn.get('scale', 1.0))
                continue
            if pn.get('small'):
                a = ov.ease((t - pn['t0']) / 0.3)
                ov.dot(img, q[0], q[1], 8.5 * a, ov.LWHITE, op); ov.dot(img, q[0], q[1], 3.6 * a, ov.MOSS, op)
                if not (40 < q[0] < W - 40 and 0.15 * H < q[1] < H * 0.88): continue
                if not pn['label']:
                    ov.ring(img, q[0], q[1], 7 + 14 * ov.ease((t - pn['t0']) / 0.6), 2, op * (1 - ov.ease((t - pn['t0']) / 0.6)))
                    continue
                gw = ov.text_sprite(pn['label'], 'bvb', 26, 0.06, False, 0.95, False)[3] - ov.text_sprite(pn['label'], 'bvb', 26, 0.06, False, 0.95, False)[2]
                if q[0] + 16 + gw < W - 50: ov.text(img, pn['label'], 'bvb', 30, q[0] + 16, q[1] + 9, op, 'l', 0.06, rise=(t - pn['t0'] - 0.05) / 0.45, shadow=0.95)
                else: ov.text(img, pn['label'], 'bvb', 30, q[0] - 16, q[1] + 9, op, 'r', 0.06, rise=(t - pn['t0'] - 0.05) / 0.45, shadow=0.95)
            else:
                ov.pin(img, q[0], q[1], t - pn['t0'], op=op, **pn.get('kw', {}))
        if post: post(img, t)
        w.stdin.write(img.tobytes())
    w.stdin.close(); w.wait(); print('ok', out)

LOTPIN = lambda t0, t1=1e9, **kw: dict(prism=True, lat=LOT[0], lng=LOT[1], t0=t0, t1=t1, kw=dict(dict(tag=('Lô góc', '362 m²'), stem=70, scale=1.0), **kw))
