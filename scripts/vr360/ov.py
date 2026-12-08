"""Lớp đồ hoạ tinh gọn cho VR/flycam: ghim, nhãn, line — kiểu minimal (trắng, Inter, gradient nhẹ)."""
import numpy as np, cv2, math, unicodedata
from functools import lru_cache
from PIL import Image, ImageDraw, ImageFont, ImageFilter

FD = __import__('os').path.join(__import__('os').path.dirname(__import__('os').path.abspath(__file__)), '..', '..', 'assets', 'fonts') + '/'
FONTS = {'semi': FD + 'Inter-SemiBold.ttf', 'med': FD + 'Inter-Medium.ttf', 'bvb': FD + 'BeVietnamPro-Bold.ttf', 'lpv': FD + 'LPVDisplay-Black.ttf'}
import sys as _s; _s.path.insert(0, __import__('os').path.dirname(__import__('os').path.dirname(__import__('os').path.abspath(__file__))))
from ingot import ingot as _ingot
INGOT = {'on': True, 'tone': 'gold'}     # vàng thỏi xước (anh Vũ 8/12): 'gold' | 'rose'
GRAD = ((255, 255, 255), (128, 226, 212))      # trắng → xanh ngọc biển (RGB)
YEL = (230, 178, 78)                            # vàng mảnh cho ranh (RGB)
MOSS = (110, 70, 20)   # lõi chấm ghim: đồng tối (đồng bộ vàng thỏi 8/12)
FILL = {}
NOW = {'t': 0.0}
MODE = {'on': True}          # chữ lớn (≥ 40 px) âm bản · chữ nhỏ vàng ánh kim + vệt sáng (anh Vũ 8/12)
SHINE = {'on': False}
def sweep(h, w, x0, force=False):
    if not (SHINE['on'] or force): return None
    ph = ((NOW['t'] + x0 / 1080 * 0.35) % 2.6) / 0.9
    if ph >= 1: return None
    xx = np.arange(w, dtype=np.float32)[None, :]; yy = np.arange(h, dtype=np.float32)[:, None]
    d = (xx + (yy - h / 2) * 0.6) - (-0.25 * w + ph * 1.5 * w)
    return np.exp(-(d / max(6.0, w * 0.07)) ** 2)[..., None]

def gold(h, w, x0, force=False, cols=None):
    t = np.linspace(0, 1, h, dtype=np.float32)[:, None]
    top, mid, bot = [np.array(c, np.float32) for c in (cols or ((255, 240, 228), (232, 196, 170), (184, 138, 116)))]
    g = np.where(t < 0.5, top + (mid - top) * (t / 0.5), mid + (bot - mid) * ((t - 0.5) / 0.5))
    g = np.broadcast_to(g[:, None, :], (h, w, 3)).copy()
    ph = ((NOW['t'] + x0 / 1080 * 0.35) % 2.6) / 0.9
    if ph < 1 and (SHINE['on'] or force):
        xx = np.arange(w, dtype=np.float32)[None, :]; yy = np.arange(h, dtype=np.float32)[:, None]
        d = (xx + (yy - h / 2) * 0.6) - (-0.25 * w + ph * 1.5 * w)
        band = np.exp(-(d / max(6.0, w * 0.07)) ** 2)[..., None]
        g = g + (np.array((255, 252, 236), np.float32) - g) * band * 0.9
    return g

@lru_cache(maxsize=64)
def font(k, s): return ImageFont.truetype(FONTS[k], int(s))

def ease(x): x = min(1, max(0, x)); return 1 - (1 - x) ** 3
def expo(x): x = min(1, max(0, x)); return 1 if x >= 1 else 1 - 2 ** (-10 * x)

@lru_cache(maxsize=256)
def text_sprite(txt, k, size, tracking=0.0, grad=False, shadow=0.55, upper=False):
    """→ RGBA float32 (h,w,4) RGB order + baseline offset. grad: gradient chéo GRAD."""
    txt = unicodedata.normalize('NFC', txt.upper() if upper else txt)
    f = font(k, size); asc, desc = f.getmetrics(); pad = int(size * 0.5)
    w = int(sum(f.getlength(c) for c in txt) + tracking * size * max(0, len(txt) - 1)) + 2 * pad
    h = asc + desc + 2 * pad
    m = Image.new('L', (w, h), 0); d = ImageDraw.Draw(m); x = pad
    for c in txt:
        d.text((x, pad + asc), c, font=f, fill=255, anchor='ls'); x += f.getlength(c) + tracking * size
    a = np.asarray(m, np.float32) / 255
    rgb = np.ones((h, w, 3), np.float32) * 255
    if grad:
        c0, c1 = np.array(GRAD[0], np.float32), np.array(GRAD[1], np.float32)
        xx = np.linspace(0, 1, w)[None, :]; yy = np.linspace(0, 1, h)[:, None]
        u = np.clip(0.8 * xx + 0.2 * yy, 0, 1); u = u * u * (3 - 2 * u)
        rgb = c0 + (c1 - c0) * u[..., None]
    sh = cv2.GaussianBlur(cv2.dilate(a, np.ones((3, 3))), (0, 0), max(2, size * 0.1))
    sh = np.roll(sh, int(size * 0.04) + 1, 0) * shadow
    al = a + sh * (1 - a)
    rgb = (rgb * a[..., None]) / np.maximum(al[..., None], 1e-4)
    out = np.dstack([rgb, np.clip(al, 0, 1)]).astype(np.float32)
    FILL[id(out)] = a
    return out, pad + asc, pad, pad + int(sum(f.getlength(c) for c in txt) + tracking * size * max(0, len(txt) - 1))

def blit(img, spr, x, y, op=1.0, clip_y=None):
    """img BGR uint8; spr RGBA (RGB order). x,y = góc trên trái."""
    if op <= 0.003: return
    H, W = img.shape[:2]; h, w = spr.shape[:2]; x, y = int(round(x)), int(round(y))
    x0, y0, x1, y1 = max(0, x), max(0, y), min(W, x + w), min(H, y + h)
    if x1 <= x0 or y1 <= y0: return
    s = spr[y0 - y:y1 - y, x0 - x:x1 - x]
    a = s[..., 3:4] * op
    if clip_y is not None:      # che phía dưới clip_y (chữ trồi lên từ sau mép)
        ys = np.arange(y0, y1)[:, None, None]; a = a * np.clip((clip_y - ys) / 3, 0, 1)
    roi = img[y0:y1, x0:x1].astype(np.float32)
    roi += (s[..., 2::-1] - roi) * a
    img[y0:y1, x0:x1] = np.clip(roi, 0, 255).astype(np.uint8)

def text(img, txt, k, size, x, y, op=1.0, align='l', tracking=0.0, grad=False, rise=None, upper=False, shadow=0.55, style='auto', tone=None):
    """x,y = baseline. rise: 0..1 tiến trình trồi lên từ sau mép."""
    if INGOT['on']:
        return ingot_text(img, txt, size, x, y, op, align, tracking, rise, upper, tone or INGOT['tone'])
    spr, base, lpad, rx = text_sprite(txt, k, int(size), tracking, grad, shadow, upper)
    gw = rx - lpad
    xx = x - lpad if align == 'l' else (x - lpad - gw / 2 if align == 'c' else x - lpad - gw)
    dy = 0; cy = None
    if rise is not None:
        q = expo(rise); dy = (1 - q) * size * 1.2; cy = y + size * 0.3
    if style == 'bright':
        spr = text_sprite(txt, k, int(size), tracking, True, shadow, upper)[0]
        b_ = sweep(spr.shape[0], spr.shape[1], xx)
        if b_ is not None:
            f = FILL[id(spr)]; spr = spr.copy(); spr[..., :3] += (255 - spr[..., :3]) * b_ * 0.8 * f[..., None]
        blit(img, spr, xx, y - base + dy, op, clip_y=cy)
    elif MODE['on'] and size >= 40 and not any(ch.isdigit() for ch in txt):                      # âm bản (không áp cho số)
        neg_blit(img, FILL[id(spr)], xx, y - base + dy, op, cy)
    elif MODE['on'] and size < 40:
        sp2 = spr.copy(); f = FILL[id(spr)]
        g = gold(spr.shape[0], spr.shape[1], xx)[..., ::-1][..., ::-1]
        sp2[..., :3] = spr[..., :3] * (1 - f[..., None]) + g * f[..., None]
        blit(img, sp2, xx, y - base + dy, op, clip_y=cy)
    else:
        blit(img, spr, xx, y - base + dy, op, clip_y=cy)
    return gw

def neg_blit(img, f, x, y, op, clip_y=None):
    H, W = img.shape[:2]; h, w = f.shape; x, y = int(round(x)), int(round(y))
    x0, y0, x1, y1 = max(0, x), max(0, y), min(W, x + w), min(H, y + h)
    if x1 <= x0 or y1 <= y0 or op <= 0: return
    a = f[y0 - y:y1 - y, x0 - x:x1 - x, None] * op
    if clip_y is not None:
        ys = np.arange(y0, y1)[:, None, None]; a = a * np.clip((clip_y - ys) / 3, 0, 1)
    roi = img[y0:y1, x0:x1].astype(np.float32)
    inv = 255 - cv2.GaussianBlur(roi, (0, 0), max(4.0, h * 0.12)); b_ = sweep(y1 - y0, x1 - x0, x)
    if b_ is not None: inv = inv + (255 - inv) * b_ * 0.65
    roi += (inv - roi) * a
    img[y0:y1, x0:x1] = np.clip(roi, 0, 255).astype(np.uint8)

def aa_line(img, pts, color_rgb, th, op=1.0, glow=0.0):
    if len(pts) < 2 or op <= 0: return
    lay = np.zeros(img.shape[:2], np.float32)
    P = np.array(pts, np.float32)
    cv2.polylines(lay, [np.round(P * 4).astype(np.int32)], False, 1.0, max(1, int(round(th))), cv2.LINE_AA, shift=2)
    if glow:
        g = cv2.GaussianBlur(lay, (0, 0), th * 3) * glow
        lay = np.maximum(lay, g)
    a = np.clip(lay * op, 0, 1)[..., None]
    c = np.array(color_rgb[::-1], np.float32)
    img[:] = np.clip(img * (1 - a) + c * a, 0, 255).astype(np.uint8)

def partial(pts, frac, closed=False):
    """phần đầu của polyline theo tỉ lệ độ dài"""
    P = [np.array(p, np.float32) for p in pts] + ([np.array(pts[0], np.float32)] if closed else [])
    seg = [np.linalg.norm(P[i + 1] - P[i]) for i in range(len(P) - 1)]; L = sum(seg) * min(1, max(0, frac))
    out = [P[0]]
    for i, s in enumerate(seg):
        if L >= s: out.append(P[i + 1]); L -= s
        else:
            out.append(P[i] + (P[i + 1] - P[i]) * (L / max(s, 1e-6))); break
    return out

def dot(img, x, y, r, color_rgb=(255, 255, 255), op=1.0, ring=None):
    lay = np.zeros(img.shape[:2], np.float32)
    cv2.circle(lay, (int(x * 4), int(y * 4)), int(r * 4), 1.0, -1, cv2.LINE_AA, shift=2)
    a = (lay * op)[..., None]; c = np.array(color_rgb[::-1], np.float32)
    img[:] = np.clip(img * (1 - a) + c * a, 0, 255).astype(np.uint8)

def ring(img, x, y, r, th, op):
    if op <= 0: return
    lay = np.zeros(img.shape[:2], np.float32)
    cv2.circle(lay, (int(x * 4), int(y * 4)), int(r * 4), 1.0, max(1, int(th)), cv2.LINE_AA, shift=2)
    a = (lay * op)[..., None]
    img[:] = np.clip(img * (1 - a) + np.array((150, 214, 240), np.float32) * a, 0, 255).astype(np.uint8)

def pin(img, x, y, t, label='THỬA 717', sub=None, stem=86, side='c', big=None, op=1.0, scale=1.0, tag=None):
    """Ghim kiểu minimal: chấm trắng tâm rêu + vòng lan nhẹ + que mảnh + nhãn chữ trồi lên.
    t = giây kể từ lúc ghim xuất hiện. big = chữ lớn (vd '6 km'), label = nhãn nhỏ IN HOA."""
    if tag: return line_pin(img, x, y, t, tag[0], tag[1], stem, scale, op)
    if t < 0 or op <= 0: return
    s = scale
    p = ease(t / 0.35)
    dot(img, x, y, 9 * s * p, LWHITE, op)
    dot(img, x, y, 4.2 * s * p, MOSS, op)
    ph = (t % 1.6) / 1.6
    ring(img, x, y, (12 + 30 * ph) * s, 2, op * (1 - ph) * 0.8 * p)
    st = stem * s * ease((t - 0.1) / 0.4)
    if st > 1:
        grad_line(img, (x, y - 11 * s), (x, y - 11 * s - st), LGOLD, LWHITE, 2.5, op * 0.95, 0.4)
    top = y - 11 * s - stem * s - 14 * s
    al = {'c': 'c', 'l': 'l', 'r': 'r'}[side]; tx = x if side == 'c' else (x - 2 * s if side == 'r' else x + 2 * s)
    if big:
        text(img, big, 'semi', 64 * s, tx, top, op, al, -0.01, grad=True, rise=(t - 0.25) / 0.5, shadow=0.8, style='bright')
        if label: text(img, label, 'bvb', 27 * s, tx, top - 64 * s * 0.92, op, al, 0.16, upper=True, rise=(t - 0.2) / 0.5, shadow=0.9, style='bright')
    else:
        text(img, label, 'bvb', 30 * s, tx, top, op, al, 0.12, upper=True, rise=(t - 0.25) / 0.5, shadow=0.9, style='bright')
        if sub: text(img, sub, 'bvb', 24 * s, tx, top - 38 * s, op, al, 0.16, upper=True, rise=(t - 0.3) / 0.5, shadow=0.9, style='bright')


def glass(img, x, y, w, h, op=1.0, r=22):
    """thẻ kính mờ: nền dưới làm nhoè + phủ trắng mỏng + viền sáng mảnh"""
    H, W = img.shape[:2]; x, y, w, h = int(x), int(y), int(w), int(h)
    x0, y0, x1, y1 = max(0, x), max(0, y), min(W, x + w), min(H, y + h)
    if x1 <= x0 or y1 <= y0 or op <= 0: return
    m = np.zeros((h, w), np.float32)
    cv2.rectangle(m, (r, 0), (w - r, h), 1, -1); cv2.rectangle(m, (0, r), (w, h - r), 1, -1)
    for cx, cy in ((r, r), (w - r, r), (r, h - r), (w - r, h - r)): cv2.circle(m, (cx, cy), r, 1, -1, cv2.LINE_AA)
    m = cv2.GaussianBlur(m, (0, 0), 0.8)
    mm = m[y0 - y:y1 - y, x0 - x:x1 - x, None] * op
    roi = img[y0:y1, x0:x1].astype(np.float32)
    bl = cv2.GaussianBlur(img[max(0, y0 - 40):min(H, y1 + 40), max(0, x0 - 40):min(W, x1 + 40)], (0, 0), 16).astype(np.float32)
    bl = bl[y0 - max(0, y0 - 40):y0 - max(0, y0 - 40) + (y1 - y0), x0 - max(0, x0 - 40):x0 - max(0, x0 - 40) + (x1 - x0)]
    fr = bl * 0.42 + 250 * 0.58                     # kính trắng mờ (anh Vũ 8/12)
    roi = roi * (1 - mm) + fr * mm
    # viền sáng mảnh
    e = cv2.morphologyEx((m > 0.5).astype(np.uint8), cv2.MORPH_GRADIENT, np.ones((3, 3), np.uint8)).astype(np.float32)
    e = cv2.GaussianBlur(e, (0, 0), 0.6)[y0 - y:y1 - y, x0 - x:x1 - x, None] * op * 0.55
    roi = roi * (1 - e) + 255 * e
    img[y0:y1, x0:x1] = np.clip(roi, 0, 255).astype(np.uint8)

GOLD_DEEP = ((222, 178, 74), (172, 122, 34), (118, 78, 16))
def gold_text(img, txt, size, x, y, op=1.0, align='l', shine=True, deep=True):
    """chữ font lớn (Inter SemiBold) màu vàng kim + vệt sáng — x,y = baseline"""
    spr, base, lpad, rx = text_sprite(txt, 'semi', int(size), -0.01, False, 0.55, False)
    gw = rx - lpad; xx = x - lpad if align == 'l' else (x - lpad - gw / 2 if align == 'c' else x - lpad - gw)
    f = FILL[id(spr)]; sp2 = spr.copy()
    g = gold(spr.shape[0], spr.shape[1], xx, force=shine, cols=GOLD_DEEP if deep else None)
    sp2[..., :3] = spr[..., :3] * (1 - f[..., None]) + g * f[..., None]
    blit(img, sp2, xx, y - base, op)
    return gw


def crystal(img, x, y, w, h, op=1.0, r=24):
    """thẻ pha lê trong: nền gần như giữ nguyên (nhoè rất nhẹ), ánh sáng chéo, viền sáng vát cạnh, bóng mềm dưới thẻ"""
    H, W = img.shape[:2]; x, y, w, h = int(x), int(y), int(w), int(h)
    pad = 30
    X0, Y0, X1, Y1 = max(0, x - pad), max(0, y - pad), min(W, x + w + pad), min(H, y + h + pad)
    if X1 <= X0 or Y1 <= Y0 or op <= 0: return
    ww, hh = X1 - X0, Y1 - Y0; ox, oy = x - X0, y - Y0
    m = np.zeros((hh, ww), np.float32)
    cv2.rectangle(m, (ox + r, oy), (ox + w - r, oy + h), 1, -1); cv2.rectangle(m, (ox, oy + r), (ox + w, oy + h - r), 1, -1)
    for cx, cy in ((ox + r, oy + r), (ox + w - r, oy + r), (ox + r, oy + h - r), (ox + w - r, oy + h - r)):
        cv2.circle(m, (cx, cy), r, 1, -1, cv2.LINE_AA)
    m = cv2.GaussianBlur(m, (0, 0), 0.7)
    roi = img[Y0:Y1, X0:X1].astype(np.float32)
    # bóng mềm dưới thẻ
    sh = cv2.GaussianBlur(np.roll(m, 8, 0), (0, 0), 10) * (1 - m) * 0.28 * op
    roi = roi * (1 - sh[..., None])
    # lòng thẻ: nhoè rất nhẹ + sáng lên chút
    bl = cv2.GaussianBlur(np.roll(np.roll(roi, 3, 0), 2, 1), (0, 0), 1.0) * 0.74 + 18 * 0.26          # trong suốt, khúc xạ nhẹ (lệch 2–3 px)
    yy, xx = np.mgrid[0:hh, 0:ww].astype(np.float32)
    u = np.clip(1 - ((xx - ox) / max(w, 1) * 0.55 + (yy - oy) / max(h, 1) * 0.9), 0, 1)   # ánh sáng chéo từ góc trên trái
    spec = (u ** 2.2) * 0.30
    bl = bl + (255 - bl) * spec[..., None]
    mm = (m * op)[..., None]
    roi = roi * (1 - mm) + bl * mm
    # viền vát: mép trên sáng, mép dưới tối nhẹ
    k = np.ones((3, 3), np.uint8)
    edge = cv2.GaussianBlur(cv2.morphologyEx((m > 0.5).astype(np.uint8), cv2.MORPH_GRADIENT, k).astype(np.float32), (0, 0), 0.6)
    inner = cv2.GaussianBlur(edge, (0, 0), 3) * m
    top = np.clip(1 - (yy - oy) / max(h, 1), 0, 1)
    hi = (edge * (0.55 + 0.4 * top) + inner * 0.5 * top) * op
    lo = edge * (1 - top) * 0.25 * op
    roi = roi * (1 - lo[..., None]) + 0
    roi = roi * (1 - hi[..., None]) + 255 * hi[..., None]
    img[Y0:Y1, X0:X1] = np.clip(roi, 0, 255).astype(np.uint8)


_tagc = {}
GOLD_TAG = ((214, 166, 62), (170, 120, 30), (124, 82, 14))
def tag_sprite(small, big, s=1.0):
    """thẻ ghim lô: nền trắng bo góc + mũi nhọn, chữ nhỏ vàng kim đậm (Be Vietnam Bold) trên, số lớn xanh rêu (Inter SemiBold)"""
    k = (small, big, round(s, 2))
    if k in _tagc: return _tagc[k]
    ssz, bsz = int(23 * s), int(56 * s)
    a1, b1, l1, r1 = text_sprite(small, 'bvb', ssz, 0.18, False, 0.0, True)
    a2, b2, l2, r2 = text_sprite(big, 'semi', bsz, -0.02, False, 0.0, False)
    f1, f2 = FILL[id(a1)], FILL[id(a2)]
    w1, w2 = r1 - l1, r2 - l2
    padx, pady, gap = int(30 * s), int(18 * s), int(8 * s)
    cw = int(max(w1, w2) + 2 * padx); ch = int(pady * 2 + ssz * 0.9 + gap + bsz * 0.95)
    tri = int(16 * s); sh = int(26 * s)
    W_, H_ = cw + 2 * sh, ch + tri + 2 * sh
    rgb = np.zeros((H_, W_, 3), np.float32); al = np.zeros((H_, W_), np.float32)
    m = np.zeros((H_, W_), np.float32); r = int(16 * s); x0, y0 = sh, sh
    cv2.rectangle(m, (x0 + r, y0), (x0 + cw - r, y0 + ch), 1, -1); cv2.rectangle(m, (x0, y0 + r), (x0 + cw, y0 + ch - r), 1, -1)
    for cx, cy in ((x0 + r, y0 + r), (x0 + cw - r, y0 + r), (x0 + r, y0 + ch - r), (x0 + cw - r, y0 + ch - r)): cv2.circle(m, (cx, cy), r, 1, -1, cv2.LINE_AA)
    pts = np.array([[x0 + cw // 2 - tri, y0 + ch - 1], [x0 + cw // 2 + tri, y0 + ch - 1], [x0 + cw // 2, y0 + ch + tri]], np.int32)
    cv2.fillPoly(m, [pts], 1, cv2.LINE_AA)
    m = cv2.GaussianBlur(m, (0, 0), 0.6)
    shadow = cv2.GaussianBlur(np.roll(m, int(6 * s), 0), (0, 0), 10 * s) * 0.45
    al = np.clip(m + shadow * (1 - m), 0, 1)
    yy = np.linspace(0, 1, H_, dtype=np.float32)[:, None, None]
    card = np.array((255, 255, 255), np.float32) * (1 - yy * 0.06)
    rgb = card * m[..., None] / np.maximum(al[..., None], 1e-4)
    # chữ nhỏ vàng đậm
    def put(f, x, y, col):
        h, w = f.shape; X0, Y0 = int(x), int(y)
        reg = rgb[Y0:Y0 + h, X0:X0 + w]; a_ = f[:reg.shape[0], :reg.shape[1], None]
        rgb[Y0:Y0 + h, X0:X0 + w] = reg * (1 - a_) + col[:reg.shape[0], :reg.shape[1]] * a_
    t1 = np.linspace(0, 1, f1.shape[0], dtype=np.float32)[:, None, None]
    gcol = np.array(GOLD_TAG[0], np.float32) * (1 - t1) + np.array(GOLD_TAG[2], np.float32) * t1
    put(f1, x0 + cw / 2 - w1 / 2 - l1, y0 + pady + ssz * 0.9 - b1, np.broadcast_to(gcol, f1.shape + (3,)))
    mcol = np.broadcast_to(np.array((31, 59, 50), np.float32), f2.shape + (3,))
    put(f2, x0 + cw / 2 - w2 / 2 - l2, y0 + pady + ssz * 0.9 + gap + bsz * 0.82 - b2, mcol)
    spr = np.dstack([rgb, al]).astype(np.float32)
    out = (spr, cw, ch, tri, sh)
    _tagc[k] = out; return out

def tag_pin(img, x, y, t, small='Lô góc', big='362 m²', stem=70, scale=1.0, op=1.0):
    if t < 0 or op <= 0: return
    s = scale; p = ease(t / 0.35)
    dot(img, x, y, 10 * s * p, (255, 255, 255), op); dot(img, x, y, 4.6 * s * p, MOSS, op)
    ph = (t % 1.6) / 1.6
    ring(img, x, y, (13 + 34 * ph) * s, 2.5, op * (1 - ph) * 0.9 * p)
    st = stem * s * ease((t - 0.1) / 0.35)
    if st > 1: aa_line(img, [(x, y - 12 * s), (x, y - 12 * s - st)], (255, 255, 255), 2.5, op)
    q = (t - 0.3) / 0.45
    if q <= 0: return
    pop = 1.0 + 0.10 * math.sin(math.pi * min(1, q)) if q < 1 else 1.0
    spr, cw, ch, tri, sh = tag_sprite(small, big, s)
    if abs(pop - 1) > 0.01:
        spr = cv2.resize(spr, None, fx=pop, fy=pop, interpolation=cv2.INTER_LINEAR)
    H_, W_ = spr.shape[:2]
    tipy = y - 12 * s - stem * s
    blit(img, spr, x - W_ / 2, tipy - (sh + ch + tri) * pop, op * ease(q))


def ink_text(img, txt, size, x, y, op=1.0, col=(24, 46, 38), shine=True):
    if INGOT['on']: return ingot_text(img, txt, size, x, y, op, 'l', 0.0, None, False, 'rose', shine=shine)
    """chữ đậm màu xanh rêu đậm trên thẻ pha lê, vệt vàng kim chạy qua — x,y = baseline trái"""
    spr, base, lpad, rx = text_sprite(txt, 'semi', int(size), -0.01, False, 0.0, False)
    f = FILL[id(spr)]; h, w = f.shape
    g = np.broadcast_to(np.array(col, np.float32), (h, w, 3)).copy()
    b_ = sweep(h, w, x - lpad, force=shine)
    if b_ is not None: g = g + (np.array((226, 176, 70), np.float32) - g) * b_ * 0.95
    sp2 = np.dstack([g, f]).astype(np.float32)
    blit(img, sp2, x - lpad, y - base, op)
    return rx - lpad


def grad_line(img, p0, p1, c0, c1, th, op=1.0, glow=0.5, spark=None):
    """đoạn thẳng gradient màu c0→c1 (RGB) có quầng sáng; spark = vị trí 0..1 của đốm sáng chạy dọc line"""
    H, W = img.shape[:2]
    x0, y0 = p0; x1, y1 = p1
    L = max(1.0, math.hypot(x1 - x0, y1 - y0))
    bx0, by0 = int(max(0, min(x0, x1) - 30)), int(max(0, min(y0, y1) - 30))
    bx1, by1 = int(min(W, max(x0, x1) + 30)), int(min(H, max(y0, y1) + 30))
    if bx1 <= bx0 or by1 <= by0 or op <= 0: return
    lay = np.zeros((by1 - by0, bx1 - bx0), np.float32)
    cv2.line(lay, (int((x0 - bx0) * 4), int((y0 - by0) * 4)), (int((x1 - bx0) * 4), int((y1 - by0) * 4)), 1.0, max(1, int(round(th))), cv2.LINE_AA, shift=2)
    yy, xx = np.mgrid[by0:by1, bx0:bx1].astype(np.float32)
    u = np.clip(((xx - x0) * (x1 - x0) + (yy - y0) * (y1 - y0)) / (L * L), 0, 1)
    col = np.array(c0, np.float32) + (np.array(c1, np.float32) - np.array(c0, np.float32)) * u[..., None]
    a = lay
    if glow: a = np.maximum(a, cv2.GaussianBlur(lay, (0, 0), th * 2.5) * glow)
    if spark is not None and 0 <= spark <= 1:
        sp = np.exp(-((u - spark) * L / 18) ** 2) * cv2.GaussianBlur(lay, (0, 0), th * 2)
        col = col + (255 - col) * np.clip(sp * 2.5, 0, 1)[..., None]; a = np.maximum(a, np.clip(sp * 1.6, 0, 1))
    a = (a * op)[..., None]
    roi = img[by0:by1, bx0:bx1].astype(np.float32)
    img[by0:by1, bx0:bx1] = np.clip(roi * (1 - a) + col[..., ::-1] * a, 0, 255).astype(np.uint8)

LGOLD = (214, 158, 60); LWHITE = (255, 236, 178); LAQUA = (190, 134, 48)   # đồng bộ vàng thỏi (anh Vũ 8/12)
def line_pin(img, x, y, t, small='Lô góc', big='362 m²', stem=110, scale=1.0, op=1.0, side=None):
    """ghim kiểu line sáng: chấm phát sáng + que gradient vàng→trắng + đường ngang dẫn chữ, chữ nhỏ vàng / số lớn gradient sáng"""
    if t < 0 or op <= 0: return
    s = scale; H, W = img.shape[:2]
    p = ease(t / 0.3)
    # chấm: lõi trắng + quầng vàng + vòng lan
    lay = np.zeros(img.shape[:2], np.float32)
    ph = (t % 1.8) / 1.8
    ring(img, x, y, (10 + 30 * ph) * s, 2, op * (1 - ph) * 0.8 * p)
    dot(img, x, y, 11 * s * p, LGOLD, op * 0.35)
    dot(img, x, y, 6.5 * s * p, LWHITE, op)
    # que dọc
    st = ease((t - 0.1) / 0.4)
    top = (x, y - 10 * s - stem * s * st)
    if st > 0: grad_line(img, (x, y - 9 * s), top, LGOLD, LWHITE, 2.6 * s, op, 0.6)
    # đường ngang + chữ
    spr2, b2, l2, r2 = text_sprite(big, 'semi', int(58 * s), -0.02, True, 0.6, False)
    tw = r2 - l2
    sd = side or ('r' if x + 40 * s + tw < W - 50 else 'l')
    hz = ease((t - 0.45) / 0.35)
    ln = (tw + 30 * s) * hz
    ty = y - 10 * s - stem * s
    x2 = x + ln if sd == 'r' else x - ln
    if hz > 0:
        cyc = ((t - 0.8) % 2.6) / 0.9
        grad_line(img, (x, ty), (x2, ty), LWHITE, LAQUA if sd == 'r' else LAQUA, 2.2 * s, op, 0.5, spark=cyc if t > 0.8 and cyc <= 1 else None)
        dot(img, x, ty, 3.2 * s, LWHITE, op)
    tx = x + 14 * s if sd == 'r' else x - 14 * s
    al = 'l' if sd == 'r' else 'r'
    text(img, big, 'semi', 58 * s, tx, ty - 14 * s, op, al, -0.02, rise=(t - 0.6) / 0.5, style='bright', shadow=0.6)
    sp1 = (t - 0.7) / 0.5
    if sp1 > 0:
        spr1, b1, l1, r1 = text_sprite(small, 'bvb', int(24 * s), 0.2, False, 0.6, True)
        f = FILL[id(spr1)]; g = gold(spr1.shape[0], spr1.shape[1], 0, force=False)
        s2 = spr1.copy(); s2[..., :3] = spr1[..., :3] * (1 - f[..., None]) + g * f[..., None]
        w1 = r1 - l1; xx = tx - l1 if al == 'l' else tx - l1 - w1
        q = expo(sp1); yb = ty - 14 * s - 58 * s * 0.95
        blit(img, s2, xx, yb - b1 + (1 - q) * 20 * s, op, clip_y=yb + 8 * s)


def _fillpoly_a(shape, pts):
    lay = np.zeros(shape, np.float32)
    cv2.fillPoly(lay, [np.round(np.array(pts) * 4).astype(np.int32)], 1.0, cv2.LINE_AA, shift=2); return lay

def _glow_poly(img, pts, col, th, glow=0.8, op=1.0, closed=True):
    lay = np.zeros(img.shape[:2], np.float32)
    cv2.polylines(lay, [np.round(np.array(pts) * 4).astype(np.int32)], closed, 1.0, max(1, int(th)), cv2.LINE_AA, shift=2)
    a = np.maximum(lay, cv2.GaussianBlur(lay, (0, 0), th * 3) * glow)[..., None] * op
    img[:] = np.clip(img * (1 - a) + np.array(col[::-1], np.float32) * a, 0, 255).astype(np.uint8)

def prism_pin(img, base, top, t, small='Lô góc', big='362 m²', op=1.0, scale=1.0):
    """Mẫu E (anh Vũ chốt 8/12): khối lô 3D kính phát sáng mọc lên từ ranh, viền vàng, nhãn nổi phía trên.
    base/top = đỉnh đa giác ranh trên màn hình ở mặt đất / đỉnh khối"""
    if t < 0 or op <= 0: return
    base = np.array(base, np.float32); top0 = np.array(top, np.float32)
    dr = ease(t / 0.7)                                     # ranh chạy
    rise = ease((t - 0.45) / 0.7)                          # khối mọc
    topp = base + (top0 - base) * rise
    H_, W_ = img.shape[:2]
    if rise > 0:
        n = len(base)
        cyv = float(base[:, 1].mean()); hgt = max(1.0, float(np.abs((base - top0)[:, 1]).mean()))
        yy = np.arange(H_, dtype=np.float32)[:, None]
        for i in range(n):
            q = [base[i], base[(i + 1) % n], topp[(i + 1) % n], topp[i]]
            lay = _fillpoly_a(img.shape[:2], q)
            gy = np.clip((yy - (cyv - hgt)) / hgt, 0, 1)
            al = (lay * (0.08 + 0.26 * gy) * op)[..., None]
            img[:] = np.clip(img * (1 - al) + np.array((250, 212, 120), np.float32) * al, 0, 255).astype(np.uint8)
        fl = _fillpoly_a(img.shape[:2], topp)[..., None] * 0.16 * op * rise
        img[:] = np.clip(img * (1 - fl) + np.array((230, 246, 255), np.float32)[::-1] * fl, 0, 255).astype(np.uint8)
    fb = _fillpoly_a(img.shape[:2], base)[..., None] * 0.22 * op * dr
    img[:] = np.clip(img * (1 - fb) + np.array(LGOLD[::-1], np.float32) * fb, 0, 255).astype(np.uint8)
    if dr > 0:
        _glow_poly(img, partial(base.tolist(), dr, closed=True), LGOLD, 3 * scale, 0.8, op, closed=False)
    if rise > 0:
        _glow_poly(img, topp.tolist(), (255, 250, 232), 2 * scale, 0.7, op * rise)
        for i in range(len(base)): grad_line(img, tuple(base[i]), tuple(topp[i]), LGOLD, LWHITE, 1.6 * scale, op * 0.85, 0.3)
    # nhãn nổi
    q = (t - 0.9) / 0.5
    if q > 0:
        cx = float(topp[:, 0].mean()); ty = float(topp[:, 1].min())
        st = 100 * scale * ease(q)
        grad_line(img, (cx, ty), (cx, ty - st), LGOLD, LWHITE, 2 * scale, op, 0.4)
        yb = ty - 100 * scale - 18 * scale
        text(img, big, 'semi', 64 * scale, cx, yb, op, 'c', 0.0, rise=(t - 1.05) / 0.5, tone='gold')
        ingot_text(img, small, 33 * scale, cx, yb - 64 * scale * 1.02, op, 'c', 0.12, rise=(t - 1.15) / 0.5, upper=True, tone='gold')


def float_pin(img, x, y, t, small='Lô góc', big='362 m²', stem=110, scale=1.0, op=1.0):
    """ghim flycam đồng bộ mẫu E: chấm vàng phát sáng + que trắng + nhãn nổi (không có ranh 3D vì flycam chỉ bám được 1 điểm)"""
    if t < 0 or op <= 0: return
    s = scale; p = ease(t / 0.3); ph = (t % 1.8) / 1.8
    ring(img, x, y, (10 + 30 * ph) * s, 2, op * (1 - ph) * 0.8 * p)
    dot(img, x, y, 13 * s * p, LGOLD, op * 0.45); dot(img, x, y, 7 * s * p, LWHITE, op)
    st = stem * s * ease((t - 0.1) / 0.4)
    if st > 1: grad_line(img, (x, y - 10 * s), (x, y - 10 * s - st), LGOLD, LWHITE, 2.4 * s, op, 0.5)
    yb = y - 10 * s - stem * s - 18 * s
    text(img, big, 'semi', 64 * s, x, yb, op, 'c', 0.0, rise=(t - 0.4) / 0.5, tone='gold')
    ingot_text(img, small, 33 * s, x, yb - 64 * s * 1.02, op, 'c', 0.12, rise=(t - 0.5) / 0.5, upper=True, tone='gold')


def ingot_sprite(txt, size, tone='gold', tracking=0.0, upper=False):
    spr, base, lpad, rx = text_sprite(txt, 'lpv', int(size), tracking, False, 0.0, upper)
    f = FILL[id(spr)]
    rgb, al = _ingot(f, tone, key=(txt, int(size), tracking, upper))
    return np.dstack([rgb, al]).astype(np.float32), base, lpad, rx

def ingot_text(img, txt, size, x, y, op=1.0, align='l', tracking=0.0, rise=None, upper=False, tone='gold', shine=None):
    spr, base, lpad, rx = ingot_sprite(txt, size, tone, tracking, upper)
    gw = rx - lpad
    xx = x - lpad if align == 'l' else (x - lpad - gw / 2 if align == 'c' else x - lpad - gw)
    if shine if shine is not None else SHINE['on']:
        b_ = sweep(spr.shape[0], spr.shape[1], xx, force=True)
        if b_ is not None:
            spr = spr.copy(); spr[..., :3] += (np.array((255, 250, 230), np.float32) - spr[..., :3]) * b_ * 0.7 * (spr[..., 3:4] > 0.5)
    dy = 0; cy = None
    if rise is not None:
        q = expo(rise); dy = (1 - q) * size * 1.2; cy = y + size * 0.3
    blit(img, spr, xx, y - base + dy, op, clip_y=cy)
    return gw
