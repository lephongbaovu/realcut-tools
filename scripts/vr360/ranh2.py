import sys, json, cv2, subprocess, numpy as np, math
sys.path.insert(0, '/home/claude/vr'); import ov
V = np.array(json.load(open('/home/claude/vr/ranh_vertices.json')), np.float32)
EDGES = ['18,84', '0,77', '6,17', '15,00', '0,97', '8,43', '4,95', '5,34', '16,67']
SRC = cv2.imread('/home/claude/vr/ranh_clean.jpg')
W, H, FPS, DUR = 1080, 1920, 30, 5.3
C = np.array([545, 445], np.float32)
def xf(t):
    s = 1.90 + 0.14 * (t / DUR)
    M = np.array([[s, 0, W / 2 - s * C[0]], [0, s, H / 2 - s * C[1]]], np.float32); return M, s
cen = V.mean(0)
def label_sprite(txt, ang):
    spr, base, lpad, rx = ov.text_sprite(txt, 'bvb', 30, 0.0, True, 0.85, False)
    h, w = spr.shape[:2]; R = cv2.getRotationMatrix2D((w / 2, h / 2), ang, 1.0)
    c, s_ = abs(R[0, 0]), abs(R[0, 1]); nw, nh = int(h * s_ + w * c), int(h * c + w * s_)
    R[0, 2] += nw / 2 - w / 2; R[1, 2] += nh / 2 - h / 2
    return cv2.warpAffine(spr, R, (nw, nh), flags=cv2.INTER_LINEAR, borderValue=(0, 0, 0, 0))
# độ dài tích luỹ để biết lúc đường chạy qua cạnh nào
seg = [np.linalg.norm(V[(i + 1) % 9] - V[i]) for i in range(9)]; tot = sum(seg); cum = np.cumsum([0] + seg)
T0, TD = 0.25, 1.9
w = subprocess.Popen(['ffmpeg', '-v', 'error', '-y', '-f', 'rawvideo', '-pix_fmt', 'bgr24', '-s', f'{W}x{H}', '-r', str(FPS), '-i', '-',
                      '-c:v', 'libx264', '-preset', 'veryfast', '-crf', '16', '-pix_fmt', 'yuv420p', '/home/claude/vr/out/RANH2.mp4'], stdin=subprocess.PIPE)
sprites = {}
for fi in range(int(DUR * FPS)):
    t = fi / FPS; ov.NOW['t'] = t; M, s = xf(t)
    img = cv2.warpAffine(SRC, M, (W, H), flags=cv2.INTER_CUBIC, borderMode=cv2.BORDER_REFLECT)
    P = (V @ M[:, :2].T + M[:, 2]).tolist()
    fr = ov.ease((t - T0) / TD) if t > T0 else 0
    # nền ngoài lô tối nhẹ khi ranh đã khép (giữ tinh tế)
    if fr > 0:
        pts = ov.partial(P, fr, closed=True)
        ov.aa_line(img, pts, ov.YEL, 3.2, 1.0, glow=0.35)
        if fr < 1: ov.dot(img, pts[-1][0], pts[-1][1], 6, (255, 246, 214), 1.0)
    for i in range(9):
        if EDGES[i] in ('0,77', '0,97'): continue
        tp = T0 + TD * ((cum[i] + seg[i] * 0.6) / tot)        # nhãn hiện khi đường chạy qua 60 % cạnh
        if t < tp: continue
        a, b = np.array(P[i]), np.array(P[(i + 1) % 9]); m = (a + b) / 2; d = b - a
        ang = math.degrees(math.atan2(-d[1], d[0]))
        if ang > 90: ang -= 180
        if ang < -90: ang += 180
        n = np.array([d[1], -d[0]]) / (np.linalg.norm(d) + 1e-6)
        cc = (np.array(P).mean(0))
        if np.dot(n, m - cc) < 0: n = -n
        key = (i, round(ang, 1))
        if key not in sprites: sprites[key] = label_sprite(EDGES[i] + ' m', ang)
        sp = sprites[key]; q = ov.ease((t - tp) / 0.35)
        pos = m + n * (34 + 10 * (1 - q))
        b_ = ov.sweep(sp.shape[0], sp.shape[1], pos[0] - sp.shape[1] / 2)
        sp2 = sp if b_ is None else np.dstack([sp[..., :3] + (255 - sp[..., :3]) * b_ * 0.8 * (sp[..., 3:4] > 0.6), sp[..., 3:4]])
        ov.blit(img, sp2, pos[0] - sp.shape[1] / 2, pos[1] - sp.shape[0] / 2, q)
    if fr >= 1:
        for p in P: ov.dot(img, p[0], p[1], 4.5, (255, 255, 255), min(1, (t - T0 - TD) / 0.3))
    w.stdin.write(img.tobytes())
w.stdin.close(); w.wait(); print('ok')
