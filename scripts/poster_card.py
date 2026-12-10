#!/usr/bin/env python3
"""Poster nổi trên nền kính mờ: thẻ nghiêng 3D bật lên, viền vàng thỏi, vệt sáng, zoom theo mốc, bụi vàng.
python3 poster_card.py IN.jpg OUT.mp4 DUR 'kf' sweep_t
kf = "t:cx,cy,zoom;t:cx,cy,zoom;..." (giây trong clip, toạ độ chuẩn hoá trên poster)"""
import sys, subprocess, numpy as np, cv2

W, H, FPS = 1080, 1920, 30
src, out, dur = sys.argv[1], sys.argv[2], float(sys.argv[3])
kfs = [tuple(map(float, [p.split(':')[0]] + p.split(':')[1].split(','))) for p in sys.argv[4].split(';')]
sweep_t = float(sys.argv[5])
import json as _j
HL = _j.loads(sys.argv[6]) if len(sys.argv) > 6 else []   # bôi: [[t0,t1,x0,y0,x1,y1],…] px trên poster

img = cv2.cvtColor(cv2.imread(src), cv2.COLOR_BGR2RGB).astype(np.float32)
ph, pw = img.shape[:2]
CW = int(W * 0.86); CH = int(CW * ph / pw)
if CH > H * 0.70: CH = int(H * 0.70); CW = int(CH * pw / ph)
R = 26  # bo góc

# nền: poster phủ kín, mờ mạnh, tối, vignette
bg0 = cv2.resize(img, (W, int(W * ph / pw))) if W * ph / pw >= H else cv2.resize(img, (int(H * pw / ph), H))
yy, xx = (bg0.shape[0] - H) // 2, (bg0.shape[1] - W) // 2
bg0 = cv2.GaussianBlur(bg0[yy:yy + H, xx:xx + W], (0, 0), 38) * 0.55
Y, X = np.mgrid[0:H, 0:W].astype(np.float32)
vig = 1 - 0.55 * np.clip(((X - W / 2) / (W * 0.7)) ** 2 + ((Y - H / 2) / (H * 0.62)) ** 2, 0, 1)
bg0 = bg0 * vig[..., None]

def rrect(w, h, r):
    m = np.zeros((h, w), np.float32)
    cv2.rectangle(m, (r, 0), (w - r, h), 1, -1); cv2.rectangle(m, (0, r), (w, h - r), 1, -1)
    for cx, cy in ((r, r), (w - r, r), (r, h - r), (w - r, h - r)): cv2.circle(m, (cx, cy), r, 1, -1, cv2.LINE_AA)
    return m

B = 9  # viền vàng
FW, FH = CW + 2 * B, CH + 2 * B
frame_m = rrect(FW, FH, R + B)
inner_m = np.zeros_like(frame_m); inner_m[B:B + CH, B:B + CW] = rrect(CW, CH, R)
# vàng thỏi xước: gradient chéo + vân xước ngang
gy, gx = np.mgrid[0:FH, 0:FW].astype(np.float32)
d = (gx / FW + gy / FH) / 2
base = np.stack([np.interp(d, [0, .3, .5, .72, 1], c) for c in
                 ([150, 246, 196, 252, 140], [104, 214, 146, 226, 96], [40, 140, 70, 160, 36])], -1)
rng = np.random.default_rng(3)
scr = cv2.GaussianBlur(rng.normal(0, 1, (FH, 1)).repeat(FW, 1).astype(np.float32), (0, 0), 0.8) * 10
gold = np.clip(base + scr[..., None], 0, 255)

sparks = rng.uniform(0, 1, (60, 4))  # x, y, size, phase

def highlighted(t):
    if not HL: return img
    im = None
    for t0, t1, x0, y0, x1, y1 in HL:
        q = (t - t0) / max(0.05, t1 - t0)
        if q <= 0: continue
        q = min(1, q); q = 1 - (1 - q) ** 2
        if im is None: im = img.copy()
        x0, y0, x1, y1 = int(x0) - 10, int(y0) - 6, int(x1) + 10, int(y1) + 6
        xe = int(x0 + (x1 - x0) * q)
        roi = img[y0:y1, x0:xe]
        if roi.shape[1] < 2: continue
        lum = roi.mean(-1)
        txt = np.clip((lum - 120) / 60, 0, 1)[..., None]
        hh, ww = roi.shape[:2]
        gyy, gxx = np.mgrid[0:hh, 0:ww].astype(np.float32)
        dd = gyy / hh
        band = np.stack([np.interp(dd, [0, .45, 1], c) for c in ([255, 236, 196], [226, 186, 134], [140, 104, 52])], -1)
        band += (np.sin(gxx * 0.9 + gyy * 0.3) * 4)[..., None]
        edge = np.clip((ww - gxx) / 6, 0, 1)[..., None]
        out = band * (1 - txt) + np.array([34, 22, 8], np.float32) * txt
        im[y0:y1, x0:xe] = roi * (1 - edge * 0.96) + out * edge * 0.96
    return img if im is None else im

def card_content(t):
    # nội suy mốc zoom (ease in-out)
    if t <= kfs[0][0]: k = kfs[0][1:]
    elif t >= kfs[-1][0]: k = kfs[-1][1:]
    else:
        for a, b in zip(kfs, kfs[1:]):
            if a[0] <= t <= b[0]:
                q = (t - a[0]) / (b[0] - a[0]); q = q * q * (3 - 2 * q)
                k = [a[i] + (b[i] - a[i]) * q for i in (1, 2, 3)]; break
    cx, cy, z = k
    vw, vh = pw / z, ph / z
    x0 = np.clip(cx * pw - vw / 2, 0, pw - vw); y0 = np.clip(cy * ph - vh / 2, 0, ph - vh)
    M = np.float32([[CW / vw, 0, -x0 * CW / vw], [0, CH / vh, -y0 * CH / vh]])
    return cv2.warpAffine(highlighted(t), M, (CW, CH), flags=cv2.INTER_AREA if z < 1.2 else cv2.INTER_LINEAR)

p = subprocess.Popen(['ffmpeg', '-v', 'error', '-y', '-f', 'rawvideo', '-pix_fmt', 'rgb24', '-s', f'{W}x{H}', '-r', str(FPS),
                      '-i', '-', '-c:v', 'libx264', '-crf', '16', '-preset', 'veryfast', '-pix_fmt', 'yuv420p', out], stdin=subprocess.PIPE)
n = int(round(dur * FPS))
for i in range(n):
    t = i / FPS
    # nền trôi chậm
    s = 1.04 + 0.03 * t / dur
    Mb = cv2.getRotationMatrix2D((W / 2, H / 2), 0, s)
    bg = cv2.warpAffine(bg0, Mb, (W, H), borderMode=cv2.BORDER_REFLECT)
    # thẻ: nội dung + viền
    card = gold.copy()
    c = card_content(t)
    card[B:B + CH, B:B + CW] = c * inner_m[B:B + CH, B:B + CW, None] + card[B:B + CH, B:B + CW] * (1 - inner_m[B:B + CH, B:B + CW, None])
    # vệt sáng chéo chạy qua thẻ
    sq = (t - sweep_t) / 0.75
    if 0 <= sq <= 1:
        pos = (-0.3 + 1.6 * sq) * (FW + FH)
        band = np.exp(-(((gx + gy * 0.55) - pos) / 60) ** 2)
        card = card + (255 - card) * band[..., None] * 0.42
    # bật lên: nghiêng 3D + phóng
    e = min(1, t / 0.7); e = 1 - (1 - e) ** 3
    ang = np.deg2rad(22 * (1 - e)); sc = 0.88 + 0.12 * e + 0.015 * t / dur
    cx, cy = W / 2, H * 0.50 + 90 * (1 - e)
    w2, h2 = FW * sc / 2, FH * sc / 2
    top_shrink = np.sin(ang) * 0.22
    dst = np.float32([[cx - w2 * (1 - top_shrink), cy - h2 * np.cos(ang)], [cx + w2 * (1 - top_shrink), cy - h2 * np.cos(ang)],
                      [cx + w2, cy + h2 * np.cos(ang)], [cx - w2, cy + h2 * np.cos(ang)]])
    srcq = np.float32([[0, 0], [FW, 0], [FW, FH], [0, FH]])
    Mp = cv2.getPerspectiveTransform(srcq, dst)
    cw = cv2.warpPerspective(card, Mp, (W, H), flags=cv2.INTER_LINEAR)
    am = cv2.warpPerspective(frame_m, Mp, (W, H), flags=cv2.INTER_LINEAR)
    # bóng đổ mềm + quầng vàng rất nhẹ
    sh = cv2.GaussianBlur(np.roll(am, 34, 0), (0, 0), 34) * 0.75 * e
    glow = cv2.GaussianBlur(am, (0, 0), 50) * 0.18 * e
    f = bg * (1 - sh[..., None]) + np.array([235, 180, 90], np.float32) * glow[..., None]
    a = am[..., None] * min(1, t / 0.25)
    f = f * (1 - a) + cw * a
    # bụi vàng lấp lánh
    for sx, sy, ss, ph_ in sparks:
        x_ = int(sx * W); y_ = int((sy * H - t * 25 * (0.5 + ss)) % H)
        br = max(0, np.sin(t * 3 + ph_ * 6.28)) * (0.4 + 0.6 * ss)
        if br > 0.05 and a[y_ % H, x_ % W, 0] < 0.5:
            cv2.circle(f, (x_, y_), int(1 + ss * 3), (255 * br, 214 * br, 140 * br), -1, cv2.LINE_AA) if False else None
            r_ = int(2 + ss * 4)
            y1, y2, x1, x2 = max(0, y_ - r_), min(H, y_ + r_ + 1), max(0, x_ - r_), min(W, x_ + r_ + 1)
            gyy, gxx = np.mgrid[y1:y2, x1:x2]
            g_ = np.exp(-((gxx - x_) ** 2 + (gyy - y_) ** 2) / (r_ * 0.6) ** 2) * br
            f[y1:y2, x1:x2] += g_[..., None] * np.array([255, 205, 120], np.float32) * 0.8
    p.stdin.write(np.clip(f, 0, 255).astype(np.uint8).tobytes())
p.stdin.close(); p.wait()
print('✓', out, n, 'khung')
