"""realcut · tầng B — chữ & hiệu ứng mẫu "ads dự án cao cấp" (vàng nhũ), điều khiển bằng DA/ads.json.
Đọc DA/base.mp4 (nền từ base.py) + DA/matte.mp4 + DA/head.json + DA/edit.json (vị trí B-roll) → DA/fx.mp4 (chưa tiếng).

  python adsfx.py DA                       render toàn bộ
  python adsfx.py DA --frames 3.5,10.2     ảnh thử → DA/qc/fx_*.jpg (thêm --guides để vẽ khung vùng an toàn)
  python adsfx.py DA --sheet 0.5           bảng ảnh toàn video → DA/qc/fx_sheet.jpg
Mọi mốc thời gian trong ads.json = giây của cut.mp4 (đã 1.1×). Cấu trúc ads.json: reference/schema.md
"""
import argparse, math, os, re, subprocess, sys, time
import numpy as np, cv2
from common import load_json, probe, die, PALETTE, Writer, set_display_font, apply_style
import textfx as T
from ingot import ingot as _ingot
from cards import Cards

W, H, FPS = 1080, 1920, 30
SAFE = (0.06, 0.14, 0.94, 0.65)          # x0, y0, x1, y1 — vùng an toàn Meta Reels
CUR = {'t': 0.0}
MASK = {'on': False, 'm': None, 'skip': False}   # dùng cho qc.py: gom alpha mọi chữ đã vẽ

# ─────────────────── tiện ích vẽ ───────────────────
_over = T.over
MIN = {'on': False}                       # kiểu chữ "minimal" (anh Vũ chốt 8/12/2026): Inter trắng phẳng + ô nhãn xanh rêu
AUTO = {'dec': {}}                         # minimal: màu chữ tự chọn theo độ sáng nền dưới chữ (quyết định giữ suốt lần hiện)
def _auto(dst, sp, x, y):
    """→ 'light' (trắng + bóng mềm) · 'strong' (trắng + bóng đậm hơn, nền vừa sáng) · 'dark' (chữ xanh đen, nền rất sáng)"""
    key = (sp.get('akey'), int(round(y / 90)))
    d = AUTO['dec'].get(key)
    if d is None or CUR['t'] - d[1] > 0.8 or CUR['t'] < d[1]:
        f = sp.get('fill'); f = f if f is not None and f.shape == sp['a'].shape else sp['a']
        Hh, Ww = dst.shape[:2]; x, y = int(round(x)), int(round(y))
        x0, y0, x1, y1 = max(0, x), max(0, y), min(Ww, x + sp['w']), min(Hh, y + sp['h'])
        mode = 'light'
        if x1 > x0 and y1 > y0:
            m = f[y0 - y:y1 - y, x0 - x:x1 - x] > 0.3
            if m.sum() > 20:
                px = dst[y0:y1, x0:x1][m].astype(np.float32)
                L = float(np.percentile(px @ np.array([0.2126, 0.7152, 0.0722], np.float32), 70))
                mode = 'dark' if L >= 182 else 'strong' if L >= 128 else 'light'
        d = (mode, CUR['t'])
    AUTO['dec'][key] = (d[0], CUR['t'])
    return d[0]

import unicodedata as _ud
_ROSE_WORDS = ['homestay', 'nghỉ dưỡng', 'nghi duong', 'trải nghiệm', 'cảm nhận', 'nhìn thấy', 'sống', 'ở ngay', 'vào ở', 'an cư', 'đi bộ', 'du lịch',
               'văn hoá', 'văn hóa', 'ẩm thực', 'lưu trú', 'thương lượng', 'thư giãn', 'bình yên', 'yên tĩnh', 'riêng tư', 'xanh', 'chữa lành',
               'tận hưởng', 'gia đình', 'cộng đồng', 'nghề', 'ngư dân', 'biển xanh', 'kinh doanh', 'vận hành', 'tiện nghi', 'mới', 'đẹp',
               'thoáng', 'view', 'bản sắc', 'tốt nhất', 'đáng sống', 'hạnh phúc', 'mơ ước', 'sang trọng', 'đẳng cấp', 'phong cách']
def auto_tone(k):
    """tự gán tông (anh Vũ 8/12): có số / thông tin cứng → 'gold' (vàng thỏi xước); cảm xúc, trải nghiệm, lối sống → 'rose' (vàng hồng xước)"""
    t = _ud.normalize('NFC', ' '.join(str(k.get(x, '')) for x in ('main', 'sub', 'label'))).lower()
    if any(c.isdigit() for c in str(k.get('main', ''))): return 'gold'
    return 'rose' if any(w in t for w in _ROSE_WORDS) else 'gold'

TFX = {'grad': None, 'neg': False, 'nodark': False}
_haloc = {}
def _halo(sp, f):
    k = (sp.get('akey'), sp['w'], sp['h'])
    h = _haloc.get(k)
    if h is None:
        sg = max(3.0, sp['h'] * 0.075)
        h = np.clip(cv2.GaussianBlur(cv2.dilate(f, np.ones((3, 3), np.uint8)), (0, 0), sg) * 1.35, 0, 0.62) * (1 - f)
        if len(_haloc) > 300: _haloc.clear()
        _haloc[k] = h
    return h   # grad: [(r,g,b) đầu, (r,g,b) cuối] chữ lớn gradient chéo · neg: chữ âm bản (đảo màu nền) — anh Vũ 8/12
_gradc = {}
def _grad_rgb(sp, cols=None):
    cols = cols or TFX['grad']
    k = (sp.get('akey'), sp['w'], sp['h'], tuple(map(tuple, cols)))
    g = _gradc.get(k)
    if g is None:
        c0, c1 = [np.array(c, np.float32) for c in cols]
        xx = np.linspace(0, 1, sp['w'], dtype=np.float32)[None, :]; yy = np.linspace(0, 1, sp['h'], dtype=np.float32)[:, None]
        u = np.clip(0.78 * xx + 0.22 * yy, 0, 1); u = u * u * (3 - 2 * u)
        g = c0 + (c1 - c0) * u[..., None]
        if len(_gradc) > 300: _gradc.clear()
        _gradc[k] = g
    return g

NEGD = {}
UNID = {}
def _uniform(dst, sp, x, y):
    """nền dưới chữ đồng màu (trời trong, biển, cát) → True; nền lẫn (cây, mái nhà, người) → False — âm bản chỉ dùng khi True (anh Vũ 8/12)"""
    key = (sp.get('akey'), int(round(y / 90)))
    d = UNID.get(key)
    if d is not None and 0 <= CUR['t'] - d[1] <= 0.8: return d[0]
    f = sp.get('fill'); f = f if f is not None and f.shape == sp['a'].shape else sp['a']
    Hh, Ww = dst.shape[:2]; xi, yi = int(round(x)), int(round(y))
    x0, y0, x1, y1 = max(0, xi), max(0, yi), min(Ww, xi + sp['w']), min(Hh, yi + sp['h'])
    r = False
    if x1 > x0 and y1 > y0:
        m = cv2.dilate((f[y0 - yi:y1 - yi, x0 - xi:x1 - xi] > 0.3).astype(np.uint8), np.ones((9, 9), np.uint8)) > 0
        if m.sum() > 50:
            px = cv2.GaussianBlur(np.ascontiguousarray(dst[y0:y1, x0:x1]), (0, 0), 3).astype(np.float32)[m]
            Lm = px @ np.array([0.2126, 0.7152, 0.0722], np.float32)
            r = float(Lm.std()) < 24 and float(np.std(px, 0).mean()) < 26
    UNID[key] = (r, CUR['t']); return r
_goldc = {}
def _sweep(h, w, x):
    """vệt sáng chéo chạy qua chữ: trả về band (h,w,1) 0..1 hoặc None (chu kỳ 2.6 s, quét trong 0.9 s) — chỉ chữ điểm nhấn ("shine": true)"""
    if not TFX.get('shine'): return None
    ph = ((CUR['t'] + x / W * 0.35) % 2.6) / 0.9
    if ph >= 1: return None
    xx = np.arange(w, dtype=np.float32)[None, :]; yy = np.arange(h, dtype=np.float32)[:, None]
    d = (xx + (yy - h / 2) * 0.6) - (-0.25 * w + ph * 1.5 * w)
    return np.exp(-(d / max(6.0, w * 0.07)) ** 2)[..., None]
def _gold_sweep(sp, x):
    """chữ nhỏ vàng ánh kim + vệt sáng chéo chạy qua (anh Vũ 8/12)"""
    h, w = sp['h'], sp['w']
    k = (h, w)
    g = _goldc.get(k)
    if g is None:
        t = np.linspace(0, 1, h, dtype=np.float32)[:, None]
        top, mid, bot = np.array((255, 240, 228), np.float32), np.array((232, 196, 170), np.float32), np.array((184, 138, 116), np.float32)   # sâm panh hồng ngọc trai (anh Vũ 8/12, thay vàng)
        g = np.where(t < 0.5, top + (mid - top) * (t / 0.5), mid + (bot - mid) * ((t - 0.5) / 0.5))
        g = np.broadcast_to(g[:, None, :], (h, w, 3)).copy()
        if len(_goldc) > 300: _goldc.clear()
        _goldc[k] = g
    per = 2.6; ph = ((CUR['t'] + x / W * 0.35) % per) / 0.9          # 0..1 trong 0.9 s đầu mỗi chu kỳ
    if ph >= 1 or not TFX.get('shine'): return g
    xx = np.arange(w, dtype=np.float32)[None, :]; yy = np.arange(h, dtype=np.float32)[:, None]
    c = -0.25 * w + ph * 1.5 * w; d = (xx + (yy - h / 2) * 0.6) - c
    band = np.exp(-(d / max(6.0, w * 0.07)) ** 2)[..., None]
    return np.clip(g + (np.array((255, 252, 236), np.float32) - g) * band * 0.9, 0, 255)
def _skysea(dst, sp, x, y):
    """nền dưới chữ chủ yếu là trời/biển (xanh dương, xanh ngọc) → True. Quyết định giữ 0.8 s cho khỏi nhấp nháy."""
    key = (sp.get('akey'), int(round(y / 90)))
    d = NEGD.get(key)
    if d is not None and 0 <= CUR['t'] - d[1] <= 0.8: return d[0]
    f = sp.get('fill'); f = f if f is not None and f.shape == sp['a'].shape else sp['a']
    Hh, Ww = dst.shape[:2]; xi, yi = int(round(x)), int(round(y))
    x0, y0, x1, y1 = max(0, xi), max(0, yi), min(Ww, xi + sp['w']), min(Hh, yi + sp['h'])
    r = False
    if x1 > x0 and y1 > y0:
        m = f[y0 - yi:y1 - yi, x0 - xi:x1 - xi] > 0.3
        if m.sum() > 20:
            hsv = cv2.cvtColor(np.ascontiguousarray(dst[y0:y1, x0:x1]), cv2.COLOR_RGB2HSV)[m]
            blue = (hsv[:, 0] >= 78) & (hsv[:, 0] <= 132) & (hsv[:, 1] >= 30) & (hsv[:, 2] >= 70)
            sky = (hsv[:, 1] < 30) & (hsv[:, 2] > 175)          # trời mây trắng xám
            r = float((blue | sky).mean()) >= 0.6
    NEGD[key] = (r, CUR['t']); return r

def _over_mask(dst, sp, x, y, opacity=1.0, amask=None):
    if sp.get('auto') and TFX.get('ingot') and not TFX.get('hotlabel') and sp.get('akey', (0, 0, ''))[2] in ('minimal', 'minimal_sub'):   # VÀNG THỎI XƯỚC (anh Vũ 8/12)
        f = sp.get('fill'); f = f if f is not None and f.shape == sp['a'].shape else sp['a']
        tone = (TFX.get('subtone') if sp.get('akey', (0, 0, ''))[2] == 'minimal_sub' else None) or TFX.get('tone') or TFX['ingot']   # sub_tone: tông riêng cho chữ nhỏ
        rgb, al = _ingot(f, tone, key=(sp.get('akey'), sp['w'], sp['h']))
        b_ = _sweep(sp['h'], sp['w'], x) if TFX.get('shine') else None
        if b_ is not None: rgb = rgb + (np.array((255, 250, 230), np.float32) - rgb) * b_ * 0.7 * f[..., None]
        sp = dict(sp, rgb=rgb, a=al, auto=False)
        _over(dst, sp, x, y, opacity, amask)
        if MASK['on'] and not MASK['skip'] and opacity > 0.05 and MASK['m'] is not None:
            h, w = sp['a'].shape; xi, yi = int(round(x)), int(round(y))
            x0, y0, x1, y1 = max(0, xi), max(0, yi), min(W, xi + w), min(H, yi + h)
            if x1 > x0 and y1 > y0: np.maximum(MASK['m'][y0:y1, x0:x1], sp['a'][y0 - yi:y1 - yi, x0 - xi:x1 - xi] * opacity, out=MASK['m'][y0:y1, x0:x1])
        return
    if sp.get('auto') and not TFX.get('burg') and not TFX.get('hotlabel') and (TFX['neg'] or (TFX.get('neguni', True) and _uniform(dst, sp, x, y) and TFX.get('negall') and not TFX.get('noneg') and sp.get('akey', (0, 0, ''))[2] == 'minimal' and not any(c.isdigit() for c in str(sp.get('akey', ('',))[0]))) or (TFX.get('negauto') and not TFX.get('noneg') and not any(c.isdigit() for c in str(sp.get('akey', ('',))[0])) and _skysea(dst, sp, x, y) and _uniform(dst, sp, x, y))):     # ÂM BẢN: đảo màu nền trong lòng chữ, không bóng
        f = sp.get('fill'); f = f if f is not None and f.shape == sp['a'].shape else sp['a']
        Hh, Ww = dst.shape[:2]; xi, yi = int(round(x)), int(round(y))
        x0, y0, x1, y1 = max(0, xi), max(0, yi), min(Ww, xi + sp['w']), min(Hh, yi + sp['h'])
        if x1 > x0 and y1 > y0:
            a = f[y0 - yi:y1 - yi, x0 - xi:x1 - xi] * opacity
            if amask is not None: a = a * amask[y0 - yi:y1 - yi, x0 - xi:x1 - xi]
            roi = dst[y0:y1, x0:x1].astype(np.float32)
            sg = max(4.0, sp['h'] * 0.12)
            inv = 255 - cv2.GaussianBlur(roi, (0, 0), sg)                  # âm bản của nền đã làm mịn → lòng chữ đặc màu, đọc rõ trên nền rối
            b_ = _sweep(y1 - y0, x1 - x0, x)
            if b_ is not None: inv = inv + (255 - inv) * b_ * 0.65
            roi += (inv - roi) * a[..., None]; dst[y0:y1, x0:x1] = np.clip(roi, 0, 255).astype(np.uint8)
            if MASK['on'] and not MASK['skip'] and opacity > 0.05 and MASK['m'] is not None:
                np.maximum(MASK['m'][y0:y1, x0:x1], a, out=MASK['m'][y0:y1, x0:x1])
        return
    if sp.get('auto') and TFX.get('nodark'):      # chữ luôn sáng (anh Vũ 8/12): nền sáng → thêm quầng tối mềm phía sau thay vì đổi chữ tối
        mode = _auto(dst, sp, x, y)
        f = sp.get('fill'); f = f if f is not None and f.shape == sp['a'].shape else sp['a']
        if TFX.get('halo') and mode in ('strong', 'dark'):
            _over(dst, dict(sp, rgb=np.zeros_like(sp['rgb']), a=_halo(sp, f) * (1.0 if mode == 'dark' else 0.7)), x, y, opacity, amask)
        if TFX.get('hotlabel'):                      # LE PHONG VU cuối video: đỏ burgundy + vệt vàng ánh kim chạy qua (anh Vũ 8/12)
            tt_ = np.linspace(0, 1, sp['h'], dtype=np.float32)[:, None, None]
            g = np.array((150, 30, 56), np.float32) * (1 - tt_) + np.array((96, 12, 34), np.float32) * tt_
            g = np.broadcast_to(g, (sp['h'], sp['w'], 3)).copy()
            sv = TFX.get('shine'); TFX['shine'] = True; b_ = _sweep(sp['h'], sp['w'], x); TFX['shine'] = sv
            if b_ is not None: g = g + (np.array((246, 204, 104), np.float32) - g) * b_ * 0.95
            rgb = sp['rgb'] * (1 - f[..., None]) + g * f[..., None]
            sp = dict(sp, a=np.clip(f + (sp['a'] - f) * 0.3, 0, 1))
        elif TFX.get('burg') and TFX.get('burg_grad') and sp.get('akey', (0, 0, ''))[2] == 'minimal':
            g = _grad_rgb(sp, TFX['burg_grad']); b_ = _sweep(sp['h'], sp['w'], x)
            if b_ is not None: g = g + (np.array((255, 214, 222), np.float32) - g) * b_ * 0.7
            rgb = sp['rgb'] * (1 - f[..., None]) + g * f[..., None]
            sp = dict(sp, a=np.clip(f + (sp['a'] - f) * 0.35, 0, 1))      # chữ đỏ: bóng rất nhẹ
        elif TFX['grad'] and sp.get('akey', (0, 0, ''))[2] == 'minimal':
            g = _grad_rgb(sp); b_ = _sweep(sp['h'], sp['w'], x)
            if b_ is not None: g = g + (255 - g) * b_ * 0.8
            rgb = sp['rgb'] * (1 - f[..., None]) + g * f[..., None]
        elif TFX.get('subgold') and sp.get('akey', (0, 0, ''))[2] == 'minimal_sub':
            rgb = sp['rgb'] * (1 - f[..., None]) + _gold_sweep(sp, x) * f[..., None]
        else:
            rgb = sp['rgb'] * (1 - f[..., None]) + 255 * f[..., None]
        sp = dict(sp, rgb=rgb, auto=False)
    if sp.get('auto') and TFX['grad'] and sp.get('akey', (0, 0, ''))[2] == 'minimal':
        mode = _auto(dst, sp, x, y)
        f = sp.get('fill'); f = f if f is not None and f.shape == sp['a'].shape else sp['a']
        if mode != 'dark':
            g = _grad_rgb(sp); rgb = sp['rgb'] * (1 - f[..., None]) + g * f[..., None]
            if mode == 'strong':
                _over(dst, dict(sp, rgb=np.zeros_like(sp['rgb']), a=np.clip(sp['a'] - f, 0, 1) * 0.7), x, y, opacity, amask)
            sp = dict(sp, rgb=rgb, auto=False)
    if sp.get('auto'):
        mode = _auto(dst, sp, x, y)
        f = sp.get('fill'); f = f if f is not None and f.shape == sp['a'].shape else sp['a']
        if mode == 'dark':
            sp = dict(sp, rgb=np.broadcast_to(np.array(PALETTE['ink_green'], np.float32), sp['rgb'].shape), a=f)
        elif mode == 'strong':
            _over(dst, dict(sp, rgb=np.zeros_like(sp['rgb']), a=np.clip(sp['a'] - f, 0, 1) * 0.7), x, y, opacity, amask)
    _over(dst, sp, x, y, opacity, amask)
    if MASK['on'] and not MASK['skip'] and opacity > 0.05 and MASK['m'] is not None:
        h, w = sp['a'].shape; x, y = int(round(x)), int(round(y))
        x0, y0, x1, y1 = max(0, x), max(0, y), min(W, x + w), min(H, y + h)
        if x1 > x0 and y1 > y0:
            a = sp['a'][y0 - y:y1 - y, x0 - x:x1 - x] * opacity
            np.maximum(MASK['m'][y0:y1, x0:x1], a, out=MASK['m'][y0:y1, x0:x1])
T.over = _over_mask

def ease(x): return T.ease_out(T.clamp01(x))
def eio(x): return T.ease_in_out(T.clamp01(x))
def clamp(x): return T.clamp01(x)

_sc = {}
def S(text, font, size, color='cream', tracking=0.0, shadow=0.0):
    k = (text, font, int(size), str(color), round(tracking, 3), shadow)
    if k not in _sc:
        if len(_sc) > 800: _sc.clear()
        _sc[k] = T.sprite(T.nfc(text), font, size, color, tracking=tracking, shadow=shadow)
    return _sc[k]

_gc = {}
GOLD = {'style': 'glitter'}          # 'glitter' = vàng nhũ hạt · 'polished' = vàng kim loại bóng (ads.json "gold_style")
_GSTOPS = [(-0.35, (255, 250, 228)), (0.0, (255, 238, 178)), (0.20, (240, 202, 112)), (0.44, (160, 106, 34)),
           (0.55, (204, 146, 54)), (0.72, (252, 224, 146)), (0.88, (222, 168, 74)), (1.08, (122, 78, 22))]

_GR_X = [0.0, 0.16, 0.36, 0.58, 0.78, 0.92, 1.0]
_GR_C = [(48, 26, 6), (112, 66, 16), (178, 118, 34), (226, 172, 72), (248, 214, 128), (255, 238, 186), (255, 251, 232)]

_PT_C = [(34, 36, 42), (84, 89, 98), (142, 148, 158), (194, 200, 209), (226, 230, 236), (243, 245, 249), (255, 255, 255)]   # bạch kim
_GD_C = [(36, 16, 2), (92, 46, 6), (148, 88, 16), (196, 132, 32), (226, 172, 64), (244, 208, 124), (253, 238, 198)]   # vàng đậm hổ phách (thử 30/11)
_BZ_C = [(14, 8, 3), (40, 23, 10), (76, 47, 22), (118, 78, 40), (166, 118, 64), (214, 170, 108), (244, 218, 168)]    # đồng tối espresso (thử 30/11)
_CP_C = [(70, 52, 34), (130, 104, 74), (182, 156, 120), (218, 196, 162), (236, 220, 192), (247, 238, 220), (255, 252, 244)]   # champagne (thử 30/11)
_RAMPS = {'minimal': _PT_C, 'gold': _GR_C, 'gold_brushed': _GR_C, 'platinum_brushed': _PT_C, 'gold_deep': _GD_C, 'bronze_brushed': _BZ_C, 'champagne_brushed': _CP_C}   # bộ chữ anh Vũ chốt 21/11: vàng xước (lớn) + bạch kim xước (nhỏ)
_MOPT = {'gold_brushed': dict(con=0.6, brush=1), 'platinum_brushed': dict(con=0.7, brush=1), 'gold_deep': dict(con=0.65, brush=1), 'bronze_brushed': dict(con=0.7, brush=1), 'champagne_brushed': dict(con=0.6, brush=1)}   # con = tương phản mặt gương · brush = vệt xước ngang
MAT = {'cur': 'gold'}
SMALL = {'on': False}   # kiểu chữ NHỎ chung cho cả video (dòng phụ, tên chương, đơn vị, nhãn) — anh Vũ 21/11: chỉ 2 kiểu lớn/nhỏ

def _gold_ramp(I):
    C = _RAMPS[MAT['cur']]
    return np.stack([np.interp(I, _GR_X, [c[q] for c in C]) for q in range(3)], -1).astype(np.float32)

def polished_gold(a, base_y, size):
    """THỎI VÀNG ĐẶC KHẮC THÀNH CHỮ (anh Vũ 21/11): mặt chữ PHẲNG bóng như gương phản chiếu ánh đèn (loang sáng–tối),
    mép VÁT CẠNH sắc bắt sáng trên-trái / tối dưới-phải. Độ dày khối vẽ riêng trong G (_gold_side)."""
    h, w = a.shape
    m = (a > 0.5).astype(np.uint8)
    dt = cv2.distanceTransform(m, cv2.DIST_L2, 5).astype(np.float32)
    bw = max(2.0, size * 0.032)                                  # bề rộng mép vát (hẹp, sắc)
    bw = float(bw); size = float(size)
    hgt = cv2.GaussianBlur(np.clip(dt / bw, 0, 1).astype(np.float32), (0, 0), 0.45)
    gx = cv2.Sobel(hgt, cv2.CV_32F, 1, 0, ksize=3) / 8 * bw; gy = cv2.Sobel(hgt, cv2.CV_32F, 0, 1, ksize=3) / 8 * bw
    nl = np.sqrt(gx ** 2 + gy ** 2 + 1); nx, ny, nz = -gx / nl, -gy / nl, 1 / nl
    L = np.array((-0.55, -0.7, 0.45), np.float32); L /= np.linalg.norm(L)
    dif = np.clip(nx * L[0] + ny * L[1] + nz * L[2], 0, 1)
    yy, xx = np.mgrid[0:h, 0:w].astype(np.float32)
    cap = size * 0.74; u = xx / cap; v = (yy - (base_y - cap)) / cap
    # mặt phẳng gương: phản chiếu "phòng chụp" — 2 mảng đèn lớn chéo + chân trời tối giữa thân chữ
    refl = 0.55 + 0.30 * np.cos(2 * np.pi * (0.32 * u + 0.62 * v) - 0.6) + 0.18 * np.cos(2 * np.pi * (0.11 * u - 0.21 * v) + 1.3)
    refl -= 0.32 * np.exp(-((v - 0.56) / 0.13) ** 2)            # dải tối "đường chân trời" phản chiếu
    refl += 0.30 * np.exp(-((v - 0.14) / 0.12) ** 2)            # dải sáng gần đỉnh chữ
    spot = 0.72 + 0.28 * np.exp(-(((xx - w * 0.28) / (w * 0.6)) ** 2 + ((v + 0.1) / 0.9) ** 2))
    face = np.clip(refl * spot, 0, 1)
    mo = _MOPT.get(MAT['cur'], {})
    con = mo.get('con', 1.0)
    face = 0.5 + 0.5 * np.tanh((face - 0.5) * 3.2 * con) if con >= 0.5 else 0.5 + (face - 0.5) * con * 1.6   # gương gắt ↔ mờ satin
    if mo.get('brush'):                                          # thép xước: vệt ngang mảnh
        rng = np.random.default_rng(int(size) + w)
        st = cv2.GaussianBlur(rng.standard_normal((h, 1)).astype(np.float32).repeat(w, 1), (0, 0), sigmaX=size * 0.6, sigmaY=0.6)
        face = np.clip(face + st * 0.10, 0, 1)
    bev = np.clip(dif * 1.25 - 0.18, 0, 1) ** 1.4
    onb = (np.clip(1 - hgt, 0, 1) > 0.02).astype(np.float32) * np.clip((1 - hgt) * 3, 0, 1)                         # 1 ở mép vát, 0 trên mặt phẳng
    I = face * (1 - onb) + bev * onb
    I = np.clip(I * 0.82 + GOLD.get('lift', 0.16), 0, 1)          # độ sáng chung (anh Vũ: sáng lên 1 tý)
    g = _gold_ramp(I)
    sp = np.clip(nx * -0.6 + ny * -0.8, 0, 1) * onb               # loá dọc mép vát hướng đèn
    g += (sp ** 3 * 170)[..., None] * np.array((1.0, 0.96, 0.82), np.float32)
    g += (np.exp(-(((xx - w * 0.26) / (w * 0.09)) ** 2 + ((v - 0.18) / 0.10) ** 2)) * 60 * (1 - onb))[..., None]   # điểm loá trên mặt
    return np.clip(g, 0, 255)

def _gold_side(a, size):
    """độ dày thỏi vàng: đùn khối xuống-phải, mặt hông tối đồng, sáng dần về mép trước"""
    D = max(3, int(size * 0.07)); h, w = a.shape
    acc = np.zeros_like(a); col = np.zeros((h, w, 3), np.float32)
    for d in range(D, 0, -1):
        M = np.float32([[1, 0, d * 0.55], [0, 1, d]])
        sh = cv2.warpAffine(a, M, (w, h))
        k = 1 - d / D                                            # 0 ở đáy khối → 1 sát mặt chữ
        c = _gold_ramp(np.full((1, 1), 0.06 + 0.26 * k ** 2, np.float32))[0, 0]
        new = sh * (1 - acc); acc = acc + new; col += new[..., None] * c
    return acc, col / np.maximum(acc, 1e-4)[..., None]

def G(text, font, size, pad=8, mat='gold', tracking=0.03):
    from common import STYLE as _ST
    _sv = _ST.get('name'); _ST['name'] = 'minimal' if _sv == 'ingot' else _sv
    try: return _G(text, font, size, pad, mat, tracking)
    finally: _ST['name'] = _sv

def _G(text, font, size, pad=8, mat='gold', tracking=0.03):
    """chữ VÀNG NHŨ: gradient vàng + hạt nhũ lấp lánh (đổi pha 5 lần/s) + bóng mềm rất nhẹ — không viền."""
    ph = int(CUR['t'] * 5) % 3 if GOLD['style'] != 'polished' else 0
    key = (text, font, int(size), ph, GOLD['style'], GOLD.get('shadow'), mat, tracking, GOLD.get('mat'))
    if key in _gc: return _gc[key]
    base = T.sprite(T.nfc(text), font, size, 'cream', tracking=tracking)
    h, w = base['h'] + 2 * pad, base['w'] + 2 * pad
    a = np.zeros((h, w), np.float32); a[pad:pad + base['h'], pad:pad + base['w']] = base['a']
    sh = np.roll(cv2.GaussianBlur(a, (0, 0), max(2, size * 0.05)), int(size * 0.03) + 1, axis=0)
    if mat == 'gold': mat = GOLD.get('mat', 'gold')
    MAT['cur'] = mat
    if mat in ('minimal', 'minimal_sub'):          # chữ phẳng trắng + bóng rất mềm; màu đổi tự động lúc ghép (_auto)
        trk = -0.02 if (mat == 'minimal' and tracking == 0.03) else tracking
        b = T.sprite(T.nfc(text), font, size, 'white', tracking=trk)
        P = max(pad, int(size * 0.16)); h, w = b['h'] + 2 * P, b['w'] + 2 * P
        a = np.zeros((h, w), np.float32); a[P:P + b['h'], P:P + b['w']] = b['a']
        dk = max(1, int(size * 0.03)) * 2 + 1
        sh = cv2.GaussianBlur(cv2.dilate(a, cv2.getStructuringElement(cv2.MORPH_ELLIPSE, (dk, dk))), (0, 0), max(2, size * 0.09))
        sh = np.roll(sh, int(size * 0.035) + 1, axis=0) * (0.42 if mat == 'minimal' else 0.5)
        al = a + sh * (1 - a)
        rgb = np.empty((h, w, 3), np.float32); rgb[:] = (255, 255, 255)
        rgb = (rgb * a[..., None] + np.array((8, 10, 9), np.float32) * (sh * (1 - a))[..., None]) / np.maximum(al[..., None], 1e-4)
        sp = dict(rgb=rgb, a=np.clip(al, 0, 1), fill=a, base=b['base'] + P, w=w, h=h, xoff=b.get('xoff', 0) - P,
                  auto=True, akey=(text, int(size), mat), gx=P)
        if len(_gc) > 600: _gc.clear()
        _gc[key] = sp; return sp
    if GOLD['style'] == 'polished' or mat != 'gold':   # thỏi vàng đặc khắc thành chữ (anh Vũ 21/11): mặt gương + vát cạnh + độ dày khối
        P = max(pad, int(size * 0.12)); h, w = base['h'] + 2 * P, base['w'] + 2 * P
        a = np.zeros((h, w), np.float32); a[P:P + base['h'], P:P + base['w']] = base['a']
        g = polished_gold(a, base['base'] + P, size)
        sa, sc = _gold_side(a, size)
        sh = cv2.GaussianBlur(np.maximum(a, sa), (0, 0), max(2, size * 0.05))
        sh = np.roll(np.roll(sh, int(size * 0.05) + 1, axis=0), int(size * 0.03), axis=1)
        side = sa * (1 - a)
        col = np.array((20, 12, 4), np.float32)[None, None, :] * (1 - a[..., None] - side[..., None]) + sc * side[..., None] + g * a[..., None]
        sp = dict(rgb=col, a=np.clip(np.maximum(np.maximum(a, sa), sh * GOLD.get('shadow', 0.45)), 0, 1), fill=a, base=base['base'] + P, w=w, h=h,
                  xoff=base.get('xoff', 0) - P)
        if len(_gc) > 600: _gc.clear()
        _gc[key] = sp; return sp
    g = T.glitter_gold(h, w, seed=len(text) * 13 + int(size), tw=ph * 0.7)
    col = np.array((60, 40, 20), np.float32)[None, None, :] * (1 - a[..., None]) + g * a[..., None]
    sp = dict(rgb=col, a=np.clip(np.maximum(a, sh * 0.16), 0, 1), fill=a, base=base['base'] + pad, w=w, h=h,
              xoff=base.get('xoff', 0) - pad)
    if len(_gc) > 600: _gc.clear()
    _gc[key] = sp; return sp

def shimmer(sp, k):
    h, w = sp['h'], sp['w']
    xx = np.arange(w)[None, :] + np.arange(h)[:, None] * 0.5
    c = -0.3 * w + k * (w * 1.6 + h * 0.5)
    band = np.exp(-((xx - c) / (w * 0.06)) ** 2).astype(np.float32) * sp.get('fill', sp['a'])
    return dict(rgb=np.full((h, w, 3), 255, np.float32), a=band, base=sp['base'], w=w, h=h, xoff=sp.get('xoff', 0))

def fit(text, font, size, maxw):
    while T.text_width(T.nfc(text), font, size) > maxw and size > 30: size -= 2
    return size

def _anim_sprite(sp, kind, p):
    """Kiểu xuất hiện chữ (anh Vũ 22/11): blur = nhoè → nét · wipe = quét lộ trái→phải · slam = rơi từ to xuống."""
    p = clamp(p)
    if p >= 1: return sp, None
    if kind == 'slam':
        return T.scaled(sp, 1 + 0.55 * (1 - ease(p)) ** 2), None
    if kind == 'blur':
        sg = 16 * (1 - p) ** 1.4; sc = 1.08 - 0.08 * ease(p)
        if sg > 0.4:
            pd = int(sg * 3) + 2
            rgb = cv2.copyMakeBorder(sp['rgb'], pd, pd, pd, pd, cv2.BORDER_REPLICATE)
            a = cv2.copyMakeBorder(sp['a'], pd, pd, pd, pd, cv2.BORDER_CONSTANT, value=0)
            k = (0, 0)
            sp = dict(sp, rgb=cv2.GaussianBlur(rgb, k, sg), a=cv2.GaussianBlur(a, k, sg), w=sp['w'] + 2 * pd, h=sp['h'] + 2 * pd, base=sp['base'] + pd)
        return T.scaled(sp, sc), None
    if kind == 'wipe':
        w = sp['w']; soft = max(8, int(w * 0.12)); edge = -soft + (w + 2 * soft) * eio(p)
        xs = np.arange(w, dtype=np.float32)
        m = np.clip((edge - xs) / soft + 0.5, 0, 1)[None, :].repeat(sp['h'], 0)
        return sp, m.astype(sp['a'].dtype) if sp['a'].dtype != np.uint8 else (m * 255).astype(np.uint8)
    return sp, None

def gline(img, text, font, size, cx, base, op, shim=None, anim=None):
    """1 dòng vàng nhũ căn giữa tại baseline `base`; shim 0→1 = vệt sáng quét; anim = (kiểu, tiến độ 0→1)."""
    if op <= 0: return None
    sp = G(text, font, size); am = None
    if anim: 
        sp, am = _anim_sprite(sp, anim[0], anim[1])
    if am is not None:
        T.over(img, sp, cx - sp['w'] / 2, base - sp['base'], op, amask=am)
        return sp
    T.over(img, sp, cx - sp['w'] / 2, base - sp['base'], op)
    if shim is not None and 0 <= shim <= 1 and not MIN['on']:
        T.over(img, shimmer(sp, shim), cx - sp['w'] / 2, base - sp['base'], 0.7 * op)
    return sp

def cline(img, text, font, size, cx, base, op, color='cream', tracking=0.0, shadow=0.6):
    if op <= 0: return None
    sp = S(text, font, size, color, tracking, shadow)
    T.over(img, sp, cx - sp['w'] / 2 - sp['xoff'], base - sp['base'], op)
    return sp

def _cut_poly(pts, p):
    if p >= 1 or len(pts) < 2: return pts
    seg = np.hypot(*(pts[1:] - pts[:-1]).T); cum = np.concatenate([[0], np.cumsum(seg)]); L = cum[-1] * p
    j = max(1, min(int(np.searchsorted(cum, L)), len(pts) - 1)); f = (L - cum[j - 1]) / max(seg[j - 1], 1e-6)
    return np.vstack([pts[:j], (pts[j - 1] + (pts[j] - pts[j - 1]) * f)[None]])

def warm_dim(img, y0, y1, strength):
    if strength <= 0.002: return
    a, b = int(H * y0), int(H * y1)
    g = np.linspace(1, 0, b - a, dtype=np.float32) ** 1.6 * strength
    ink = np.array(PALETTE['ink'], np.float32)
    roi = img[a:b].astype(np.float32); roi += (ink - roi) * g[:, None, None]
    img[a:b] = roi.clip(0, 255).astype(np.uint8)

def dim_all(img, k):
    if k > 0.002: img[:] = (img.astype(np.float32) * (1 - k)).astype(np.uint8)

def bright(img, x0, y0, x1, y1, thr=125):
    r = img[int(y0):int(y1), int(x0):int(x1)].astype(np.float32)
    return r.size > 0 and (0.299 * r[..., 0] + 0.587 * r[..., 1] + 0.114 * r[..., 2]).mean() > thr

def pill(img, cx, cy, w, h, op, alpha=0.55, ring=True):
    x0, y0 = cx - w / 2, cy - h / 2
    T.glass(img, x0, y0, w, h, tint=(30, 24, 19), alpha=alpha, opacity=op, radius=int(h / 2))
    if ring and op > 0:
        w_, h_ = int(w), int(h); rr = h_ // 2
        rm = np.zeros((h_, w_), np.uint8)
        cv2.ellipse(rm, (rr, rr), (rr - 2, rr - 2), 0, 90, 270, 255, 3, cv2.LINE_AA)
        cv2.ellipse(rm, (w_ - rr - 1, rr), (rr - 2, rr - 2), 0, -90, 90, 255, 3, cv2.LINE_AA)
        rm[1:4, rr:w_ - rr] = 255; rm[h_ - 4:h_ - 1, rr:w_ - rr] = 255
        g = T.gradient(h_, w_, PALETTE['gold_hi'], PALETTE['gold'], PALETTE['gold_lo'])
        T.over(img, dict(rgb=g, a=rm.astype(np.float32) / 255, base=0, w=w_, h=h_, xoff=0), x0, y0, op)

def _block(lines, sub, size, sub_size):
    """ghép nhiều dòng chữ lớn (vàng xước) + dòng phụ (bạch kim) thành 1 khối phẳng, căn giữa."""
    sps = [G(l, 'display', size) for l in lines]
    if sub: sps.append(G(sub.upper(), 'bold', sub_size, mat='platinum_brushed', tracking=0.24))
    gap = int(size * -0.04)
    w = max(sp['w'] for sp in sps); h = sum(sp['h'] for sp in sps) + gap * (len(sps) - 1)
    rgb = np.zeros((h, w, 3), np.float32); a = np.zeros((h, w), np.float32); y = 0
    for i, sp in enumerate(sps):
        x = (w - sp['w']) // 2
        if sub and i == len(sps) - 1: y += int(size * 0.10)
        h_ = min(sp['h'], h - y); sl = (slice(y, y + h_), slice(x, x + sp['w']))
        aa = sp['a'][:h_]; rgb[sl] = rgb[sl] * (1 - aa[..., None]) + sp['rgb'][:h_] * aa[..., None]; a[sl] = np.maximum(a[sl], aa)
        y += sp['h'] + gap
    return dict(rgb=rgb, a=a, w=w, h=h)

def _persp_quad(w, h, yaw, pitch, f):
    """4 góc khối phẳng w×h xoay yaw (quanh trục đứng) + pitch (quanh trục ngang), chiếu phối cảnh tiêu cự f."""
    ya, pa = math.radians(yaw), math.radians(pitch); out = []
    for x, y in ((-w / 2, -h / 2), (w / 2, -h / 2), (w / 2, h / 2), (-w / 2, h / 2)):
        X, Z = x * math.cos(ya), x * math.sin(ya)
        Y, Z = y * math.cos(pa) - Z * math.sin(pa), y * math.sin(pa) + Z * math.cos(pa)
        k = f / (f + Z); out.append((X * k, Y * k))
    return np.float32(out)

def persp_sprite(blk, yaw, pitch, depth):
    """KHỐI CHỮ 3D XOAY PHỐI CẢNH (anh Vũ 30/11): khối phẳng → xoay yaw/pitch → đùn khối dày theo hướng xa."""
    w, h = blk['w'], blk['h']; f = 2.2 * W
    q = _persp_quad(w, h, yaw, pitch, f)
    dvec = np.float32((-math.sin(math.radians(yaw)) * depth, math.sin(math.radians(pitch)) * depth * 0.6 + depth * 0.25))
    pts = np.vstack([q, q + dvec]); mn = np.floor(pts.min(0)) - 4; mx = np.ceil(pts.max(0)) + 4
    ow, oh = int(mx[0] - mn[0]), int(mx[1] - mn[1])
    M = cv2.getPerspectiveTransform(np.float32([(0, 0), (w, 0), (w, h), (0, h)]), q - mn)
    rgb = cv2.warpPerspective(blk['rgb'], M, (ow, oh), flags=cv2.INTER_LINEAR)
    a = cv2.warpPerspective(blk['a'], M, (ow, oh), flags=cv2.INTER_LINEAR)
    n = max(2, int(depth / 1.5)); orgb = np.zeros_like(rgb); oa = np.zeros_like(a)
    for i in range(n, 0, -1):                  # lớp đùn: vàng đồng tối dần về phía xa
        dx, dy = dvec * (i / n); Mi = np.float32([[1, 0, dx], [0, 1, dy]])
        ai = cv2.warpAffine(a, Mi, (ow, oh)); u = 1 - i / n; c = 0.08 + 0.34 * u ** 1.6 + 0.10 * math.exp(-((u - 0.55) / 0.12) ** 2)
        C = _RAMPS.get(GOLD.get('mat', 'gold'), _GR_C); col = np.array([np.interp(c, _GR_X, [q[j] for q in C]) for j in range(3)], np.float32)
        orgb = orgb * (1 - ai[..., None]) + col * ai[..., None]; oa = np.maximum(oa, ai)
    ed = np.clip(a - cv2.erode(a, np.ones((3, 3), np.uint8)), 0, 1)     # viền sáng mép trước (bắt đèn)
    up = np.clip(a - np.roll(a, 2, axis=0), 0, 1)                         # mép trên sáng hơn
    rgb = np.clip(rgb + (ed * 70 + up * 90)[..., None] * np.array((1.0, 0.93, 0.78), np.float32), 0, 255)
    orgb = orgb * (1 - a[..., None]) + rgb * a[..., None]; oa = np.maximum(oa, a)
    return dict(rgb=orgb, a=np.clip(oa, 0, 1), fa=a, w=ow, h=oh, cx=-mn[0], cy=-mn[1])

def solid_matte(matte):
    """matte cho chữ SAU người: lấp lỗ thủng (mặt, áo tối), đẩy độ đặc, nới mép 2–3 px rồi làm mềm — chữ không lộ trên người."""
    m = matte.astype(np.float32) / 255
    m = np.clip((m - 0.08) / 0.30, 0, 1)
    b = (m > 0.5).astype(np.uint8) * 255                               # lấp lỗ kín bên trong người (flood từ mép khung)
    ff = np.pad(b, 1); msk = np.zeros((ff.shape[0] + 2, ff.shape[1] + 2), np.uint8)
    cv2.floodFill(ff, msk, (0, 0), 255); holes = ff[1:-1, 1:-1] == 0
    m[holes] = 1.0
    k = max(3, int(round(b.shape[1] / 360)) * 2 + 1)
    m = cv2.dilate(m, np.ones((k, k), np.uint8))
    m = cv2.morphologyEx(m, cv2.MORPH_CLOSE, np.ones((k * 3, k * 3), np.uint8))
    return np.clip(cv2.GaussianBlur(m, (k * 2 + 1, k * 2 + 1), 0), 0, 1)

def frame_at(path, t, gray=False, vf=None):
    cmd = ['ffmpeg', '-v', 'error', '-ss', f'{max(0, t):.3f}', '-i', path]
    if vf: cmd += ['-vf', vf]
    cmd += ['-frames:v', '1', '-f', 'rawvideo', '-pix_fmt', 'gray' if gray else 'rgb24', '-']
    b = subprocess.run(cmd, capture_output=True).stdout
    n = W * H * (1 if gray else 3)
    if len(b) < n: return None
    a = np.frombuffer(b[:n], np.uint8)
    return a.reshape(H, W) if gray else a.reshape(H, W, 3).copy()

def reader(path, gray=False, vf=None, ss=None):
    cmd = ['ffmpeg', '-v', 'error'] + (['-ss', f'{ss:.3f}'] if ss else []) + ['-i', path]
    if vf: cmd += ['-vf', vf]
    cmd += ['-f', 'rawvideo', '-pix_fmt', 'gray' if gray else 'rgb24', '-']
    pr = subprocess.Popen(cmd, stdout=subprocess.PIPE, stderr=subprocess.DEVNULL, bufsize=10 ** 8)
    n = W * H * (1 if gray else 3)
    while True:
        b = pr.stdout.read(n)
        if len(b) < n: return
        a = np.frombuffer(b, np.uint8)
        yield a.reshape(H, W) if gray else a.reshape(H, W, 3)

# ─────────────────── dựng ───────────────────
class FX:
    def __init__(self, da):
        self.da = da
        self.A = load_json(os.path.join(da, 'ads.json'))
        sty = self.A.get('style', 'ingot')
        if sty == 'ingot':                             # MẶC ĐỊNH 8/12/2026: vàng thỏi xước + vàng hồng xước (LPV Display) cho mọi chữ/đồ hoạ
            for k_, v_ in dict(text_ingot='gold', display_font='lpv', sub_font='lpv', sub_scale=1.12, sub_tracking=0.14, text_light=True).items():
                self.A.setdefault(k_, v_)
            for k_ in self.A.get('keywords', []):
                if k_.get('chip') and not k_.get('sub'): k_['sub'] = k_.pop('chip')      # không ô nhãn xanh rêu
                else: k_.pop('chip', None)
            hc_ = self.A.get('hotline_card')
            if hc_:
                for k_, v_ in dict(label_font='business', label_burg=True, label_size=44, label_tracking=0.32, rule_color=[214, 158, 60], tone='gold').items(): hc_.setdefault(k_, v_)
            self._ingot = True
            S_ = [k_ for k_ in self.A.get('keywords', []) if k_.get('stack')]
            grp = {}
            for k_ in S_: grp.setdefault(round(k_['t1'], 1), []).append(k_)
            for g_ in grp.values():                      # thẻ pha lê xếp so le trái–phải, đều từ y 0.20
                g_.sort(key=lambda z: z['t0'])
                for i_, k_ in enumerate(g_):
                    k_.pop('small', None); k_.pop('pop', None)
                    k_.setdefault('size', 62); k_.setdefault('tone', 'rose')
                    k_.setdefault('x', 0.30 if i_ % 2 == 0 else 0.68); k_.setdefault('y', 0.215 + 0.066 * i_)
            sty = 'minimal'           # MẶC ĐỊNH 8/12: "minimal" · "v2" = vàng xước LPV + bạch kim (21/11) · "classic" = vàng nhũ cũ
        MIN['on'] = sty == 'minimal'
        if not MIN['on']: apply_style(name=sty)        # v2/classic: giữ vàng (STYLE dùng chung với textfx/bản đồ)
        if MIN['on']:                                  # Inter trắng phẳng, nhãn nhỏ IN HOA giãn, ô nhãn xanh rêu, màu chữ tự đổi theo nền
            for k_, v_ in dict(gold_style='polished', big_material='minimal', sub_material='minimal_sub',
                               display_font='inter_semibold', sub_font='inter_medium', sub_upper=True,
                               sub_tracking=0.2, text_shadow=False, kw_scrim=0, kw_max_w=0.78).items():
                self.A.setdefault(k_, v_)
            apply_style(name='ingot' if getattr(self, '_ingot', False) else 'minimal')
            TFX['grad'] = self.A.get('text_grad'); TFX['nodark'] = bool(self.A.get('text_light', False)); TFX['negauto'] = bool(self.A.get('text_neg_auto', False)); TFX['burg_grad'] = self.A.get('text_burg'); TFX['halo'] = bool(self.A.get('text_halo', False)); TFX['negall'] = bool(self.A.get('text_neg_all', False)); TFX['subgold'] = bool(self.A.get('text_sub_gold', False)); TFX['ingot'] = self.A.get('text_ingot'); TFX['subtone'] = self.A.get('sub_tone')      # [[r,g,b],[r,g,b]] chữ lớn gradient (anh Vũ 8/12)                # mọi gạch/nét nhấn → trắng, font phụ → Inter (chung với bản đồ)
        elif sty != 'classic':     # bộ chữ 21/11 (ERA City tiến độ v22)
            for k_, v_ in dict(gold_style='polished', big_material='gold_brushed',
                               sub_material='platinum_brushed', sub_font='BeVietnamPro-Bold.ttf', sub_upper=True,
                               sub_tracking=0.24, sub_scale=0.84, text_shadow=False, kw_scrim=0, kw_max_w=0.72).items():
                self.A.setdefault(k_, v_)
        if sty != 'classic':
            for kw_ in self.A.get('keywords', []):     # chữ trên B-roll: dải trên vùng an toàn, cách mép (anh Vũ chốt)
                if kw_.get('pos', 'low') == 'low' and 'y' not in kw_: kw_['y'] = self.A.get('kw_y', 0.25)
            for c_ in self.A.get('cards', []):         # chỉ thẻ chương làm tối nền; thẻ số không tối
                if c_.get('type') == 'stat': c_.setdefault('dim', 0)
        if self.A is None: die('Chưa có DA/ads.json (xem reference/schema.md + templates/langlo_ads.json)')
        set_display_font(self.A.get('display_font'))
        SMALL.update(on=bool(self.A.get('sub_material')), font=self.A.get('sub_font', 'semibold'), mat=self.A.get('sub_material'),
                     tracking=self.A.get('sub_tracking', 0.28))
        GOLD['mat'] = self.A.get('big_material', 'gold');
        GOLD['style'] = self.A.get('gold_style', 'glitter'); GOLD['shadow'] = 0.45 if self.A.get('text_shadow', True) else 0.0
        E = load_json(os.path.join(da, 'edit.json'), {})
        self.broll = [(b['t'], b['t'] + b['d']) for b in E.get('broll', [])]
        hj = load_json(os.path.join(da, 'head.json'))
        self.heads = hj['head'] if hj else None
        self.cards = Cards(self.A.get('cards', []), W, H)
        self._blk = {}
        self.kw = sorted(self.A.get('keywords', []), key=lambda k: k['t0'])
        self.mode = {}
        tr = self.A.get('transitions', [])
        self.trans = {round(float(t), 3): ty for t, ty in tr}
        self.leaks = self.A.get('leaks')
        if self.leaks is None:   # mặc định: 1 vệt sáng nhẹ ở mỗi chuyển chương
            self.leaks = [[t - 0.06, 0.55, 0.5, (1 if i % 2 == 0 else -1), 0.35] for i, (t, _) in enumerate(tr)]
        self.end = self.A.get('end')
        self.end_t = self.end['t'] if self.end else 1e9
        self.road = self.A.get('road'); self._road = {}
        self.wm = None
        self._dark_cache = {}

    # —— trạng thái A-roll / đỉnh đầu ——
    def is_aroll(self, t):
        return not any(a <= t < b for a, b in self.broll)

    def head_top(self, t0, t1):
        """đỉnh đầu cao nhất (px) trong [t0,t1] khi đang là A-roll; None nếu không có người nói."""
        if not self.heads: return None
        ys = []
        for t in np.arange(t0, t1 + 1e-3, 0.1):
            if not self.is_aroll(t): continue
            i = min(max(int(t * FPS), 0), len(self.heads) - 1)
            if self.heads[i]: ys.append(self.heads[i][1] * H)
        return min(ys) if ys else None

    # —— 1 · móc giá (lớp SAU người nói) ——
    def hook_bg(self, img, t):
        h = self.A.get('hook')
        if not h: return
        out = h['out']
        warm_dim(img, 0.0, 0.48, h.get('dim', 0.0) * T.env(t, 0.0, out + 0.27, 0.32, 0.32))   # "dim": 0 = mở đầu sáng
        p0 = h['price_t']
        out_k = 1 - eio((t - (p0 - 0.29)) / 0.29)   # các giá so sánh rời đi ngay trước khi giá chính hiện
        for txt, t0, ts, y in h.get('strike', []):
            if t < t0 or out_k <= 0: continue
            k = ease((t - t0) / 0.25); st = ease((t - ts) / 0.2)
            sp = S(txt, 'semibold', 92, 'cream', 0.04, 0.6)
            by = H * y + (1 - k) * 22 - (1 - out_k) * 40
            T.over(img, sp, W / 2 - sp['w'] / 2, by - sp['base'], k * (1 - 0.55 * st) * out_k)
            if st > 0:
                T.hline(img, W / 2 - sp['w'] * 0.56, by - 92 * 0.36, sp['w'] * 1.12 * st, 7, 'gold', out_k)
        if p0 <= t < h.get('behind_until', 0):
            self.price(img, t)

    def price(self, img, t):
        TFX['burg'] = bool(self.A['hook'].get('burg')); TFX['shine'] = bool(self.A['hook'].get('shine')); TFX['tone'] = self.A['hook'].get('tone')
        try: self._price(img, t)
        finally: TFX['burg'] = False; TFX['shine'] = False; TFX['tone'] = None

    def _price(self, img, t):
        h = self.A['hook']; p0, out = h['price_t'], h['out']
        k = ease((t - p0) / 0.5); fo = 1 - eio((t - out) / 0.27)
        if fo <= 0: return
        cd = float(h.get('count', 0) or 0)          # "count": 0.9 → số chạy lên trong 0.9 s rồi chốt, chớp sáng vàng
        sc = (1.18 - 0.18 * k) if not cd else 1.0 + h.get('pop', 0.14) * math.sin(math.pi * clamp((t - p0 - cd) / h.get('pop_d', 0.45)))   # chốt giá: to lên rồi hạ xuống
        txt = h['price']
        if cd and t < p0 + cd:
            m = re.match(r'([\d.,]+)(.*)', txt)
            if m:
                v = float(m.group(1).replace('.', '').replace(',', '.')); kk = 1 - (1 - clamp((t - p0) / cd)) ** 2
                n = v * kk; dec = ',' in m.group(1)
                txt = (f'{n:.1f}'.replace('.', ',') if dec else f'{int(round(n)):,}'.replace(',', '.')) + m.group(2)
        sp = G(txt, 'display', h.get('price_size', 250)); full = G(h['price'], 'display', h.get('price_size', 250))
        spx = T.scaled(sp, sc) if abs(sc - 1) > 1e-3 else sp
        base = H * h.get('price_y', 0.312)
        if cd and h.get('flash', False):            # chớp sáng vàng lúc chốt giá (tuỳ chọn)
            fk = (t - p0 - cd) / 0.6
            if 0 <= fk <= 1:
                cx_, cy_ = int(W / 2), int(base - full['h'] * 0.35); rad = int(full['w'] * (0.45 + 0.35 * fk))
                L = np.zeros_like(img); cv2.ellipse(L, (cx_, cy_), (rad, int(rad * 0.42)), 0, 0, 360, (255, 214, 140), -1)
                L = cv2.GaussianBlur(L, (0, 0), 38); a_ = 0.55 * (1 - fk) ** 1.5 * fo
                img[:] = np.clip(img.astype(np.float32) + L.astype(np.float32) * a_, 0, 255).astype(np.uint8)
        T.over(img, spx, W / 2 - spx['w'] / 2 + (full['w'] - sp['w']) * 0 , base - spx['base'], min(1, (t - p0) / 0.11) * fo)
        for ts in ((p0 + cd + 0.05) if cd else (p0 + 0.21), h.get('behind_until', p0 + 1.8) + 0.05):
            ks = (t - ts) / 0.7
            if 0 <= ks <= 1 and not MIN['on']:
                sh = shimmer(sp, ks); sh = T.scaled(sh, sc) if sc != 1 else sh
                T.over(img, sh, W / 2 - sh['w'] / 2, base - sh['base'], 0.8 * fo)

    def hook_fg(self, img, t):
        h = self.A.get('hook')
        if not h: return
        if t >= h.get('behind_until', 0): self.price(img, t)
        fo = 1 - eio((t - h['out']) / 0.27)
        if fo <= 0: return
        if h.get('tag') and t >= h['tag_t']:
            k = ease((t - h['tag_t']) / 0.4) * fo
            lab = S(h['tag'], 'black', 50, 'cream', 0.42)
            cy = H * h.get('tag_y', 0.352) + (1 - k) * 16
            pill(img, W / 2, cy, lab['w'] + 96, 86, k, alpha=0.62)
            T.over(img, lab, W / 2 - lab['w'] / 2 - lab['xoff'], cy - lab['h'] / 2 - 2, k)
        sp_ = h.get('specs')
        if sp_ and t >= sp_[0][1]:
            sps = [S(p, 'semibold' if i else 'medium', 50 if i else 42, 'cream' if i == 0 else 'gold_hi', 0, 0.6) for i, (p, _) in enumerate(sp_)]
            gap = 40; tw = sum(s['w'] for s in sps) + gap * (len(sps) - 1) + 20
            k = ease((t - sp_[0][1]) / 0.4) * fo; y = H * h.get('specs_y', 0.600)
            T.glass(img, W / 2 - tw / 2 - 40, y - 74, tw + 80, 108, alpha=0.62, opacity=k, radius=54)
            x = W / 2 - tw / 2
            for i, ((p, ti), s) in enumerate(zip(sp_, sps)):
                kk = ease((t - ti) / 0.32) * fo
                T.over(img, s, x - s['xoff'], y - s['base'] - (1 - kk) * 8, kk)
                x += s['w'] + gap + (20 if i == 0 else 0)
                if i < len(sps) - 1:
                    d_ = S('·', 'semibold', 50, 'gold_hi'); T.over(img, d_, x - gap / 2 - d_['w'] / 2 - d_['xoff'], y - d_['base'], kk)

    # —— 2 · wordmark dự án trên cảnh phối cảnh ——
    def wordmark(self, img, t):
        w = self.A.get('wordmark')
        if not w or not (w['t0'] <= t <= w['t1']): return
        e = T.env(t, w['t0'], w['t1'], 0.36, 0.27); k = ease((t - w['t0']) / 0.8)
        warm_dim(img, 0.0, 0.45, 0.68 * e)
        sp = G(w['text'], 'display', w.get('size', 128))
        T.over(img, sp, W / 2 - sp['w'] / 2, H * 0.265 - sp['base'], e)
        if w.get('label'):
            cline(img, w['label'], 'medium', 30, W / 2, H * 0.185, e * ease((t - w['t0'] - 0.18) / 0.36), 'gold_hi', 0.6)
        L = 260 * ease((t - w['t0'] - 0.23) / 0.55)
        T.hline(img, W / 2 - L / 2, H * 0.265 + 36, L, 2, 'gold', e)

    # —— 3 · từ khoá vàng nhũ ——
    def kw_mode(self, img, k):
        key = (k['t0'], k['main'])
        if key not in self.mode:
            pos = k.get('pos', 'low')
            if pos == 'auto':
                self.mode[key] = 'bright' if bright(img, W * 0.15, H * 0.55, W * 0.85, H * 0.66) else 'low'
            else:
                self.mode[key] = pos
        return self.mode[key]

    def darkness(self, img, t):
        """làm tối CẢ KHUNG khi chữ hiện trên nền sáng; liền mạch nếu các chữ nối nhau."""
        d = 0.0; dk = self.A.get('darken', 0.52)
        for k in self.kw:
            if not (k['t0'] <= t <= k['t1'] + 0.35): continue
            env_ = ease((t - k['t0']) / 0.28) * clamp((k['t1'] + 0.32 - t) / 0.32)
            if k.get('pos') == 'auto' and self.kw_mode(img, k) == 'bright':
                d = max(d, env_)
            elif k.get('dim'):                      # "dim": 0.3 → tối nhẹ cả khung khi chữ nằm trên trời sáng
                d = max(d, env_ * float(k['dim']) / dk)
        for pl in self.A.get('plot', []):
            if pl.get('dim') and pl['t0'] <= t <= pl['t1'] + 0.35:
                d = max(d, ease((t - pl['t0']) / 0.28) * clamp((pl['t1'] + 0.32 - t) / 0.32) * float(pl['dim']) / dk)
        q = self.A.get('quote')
        if q and q.get('darken', True) and q['t0'] <= t <= q['t1'] + 0.35:
            d = max(d, ease((t - q['t0']) / 0.28) * clamp((q['t1'] + 0.32 - t) / 0.32))
        return d * self.A.get('darken', 0.52)

    def persp_kw(self, img, k, t, ko):
        """k['persp'] = {"yaw": độ, "pitch": độ, "depth": px} · main "DÒNG 1|DÒNG 2" · sub (bạch kim) · x, y = tâm khối · size cỡ dòng.
        Vào: xoay bản lề từ góc lệch thêm `swing` độ về góc đặt + hiện dần (0.55 s), rồi vệt sáng chạy qua."""
        P = k['persp']; t0 = k['t0']; e = ease((t - t0) / P.get('in', 0.55))
        sg = 1 if P.get('yaw', 0) >= 0 else -1
        hold = clamp((t - t0) / max(0.5, k['t1'] - t0))                   # xoay trôi nhẹ suốt lúc hiện → cảm giác khối thật trong không gian
        yaw = P.get('yaw', 0) + (1 - e) * P.get('swing', 55) * sg - P.get('drift', 7) * sg * (hold - 0.5)
        pitch = P.get('pitch', 0) + (1 - e) * P.get('swing_p', 0) + P.get('drift_p', 2.5) * (hold - 0.5)
        key = (k['main'], k.get('sub', ''), k.get('size', 100))
        if key not in self._blk: self._blk[key] = _block(k['main'].split('|'), k.get('sub', ''), k.get('size', 100), k.get('sub_size', int(k.get('size', 100) * 0.36)))
        blk = self._blk[key]
        dg = 0.08 + 0.92 * ease((t - t0 - 0.2) / 0.55)                     # khối đùn dày dần ra phía sau
        sp = persp_sprite(blk, yaw, pitch, P.get('depth', k.get('size', 100) * 0.22) * dg)
        x = W * k.get('x', 0.5) - sp['cx']; y = H * k.get('y', 0.4) - sp['cy']
        T.over(img, sp, x, y, min(1.0, e * 1.6) * ko)
        sh = (t - t0 - 0.6) / 0.8
        if 0 <= sh <= 1:                         # vệt sáng chéo chạy qua mặt khối
            band = np.clip(1 - np.abs(np.linspace(-1, 1, sp['w'])[None, :] * 3 - (sh * 6 - 3) + np.linspace(-0.6, 0.6, sp['h'])[:, None]), 0, 1) ** 2
            T.over(img, dict(rgb=np.full((sp['h'], sp['w'], 3), (255, 246, 222), np.float32), a=band * sp['fa'] * 0.55, w=sp['w'], h=sp['h']), x, y, ko)

    def keywords(self, img, t, behind=False):
        for k in self.kw:
            t0, t1 = k['t0'], k['t1']
            if not (t0 - 0.02 <= t <= t1): continue
            if bool(k.get('behind')) != behind: continue   # behind: true = chữ nằm SAU người nói (vẽ ở lớp riêng, người phủ lên qua matte)
            md = self.kw_mode(img, k)
            a = ease((t - t0) / 0.18); ko = clamp((t1 - t) / 0.12); op = a * ko
            main, sub = k['main'], k.get('sub', '')
            layout = k.get('layout', 'two')
            if layout == 'stack3':                  # DÒNG NGƯỜI / & / DÒNG TIỀN
                sz = min(fit(main, 'display', k.get('size', 94), W * 0.80), fit(sub, 'display', k.get('size', 94), W * 0.80))
                by = H * k['y'] if 'y' in k else H * 0.638 - sz * 1.88
                gline(img, main, 'display', sz, W / 2, by + (1 - a) * 10, op, (t - t0 - 0.12) / 0.7)
                k2 = ease((t - t0 - 0.15) / 0.25)
                gline(img, k.get('amp', '&'), 'display' if MIN['on'] else 'serif_xbi', sz * 0.8, W / 2, by + sz * 0.90 + (1 - k2) * 6, k2 * ko)
                k3 = ease((t - t0 - 0.28) / 0.25)
                gline(img, sub, 'display', sz, W / 2, by + sz * 1.88 + (1 - k3) * 10, k3 * ko, (t - t0 - 0.4) / 0.7)
                return
            if md == 'top':
                big = k.get('big', False)
                sz = fit(main, 'display', k.get('size', 215 if big else 176), W * (0.86 if big else 0.84))
                ssz = fit(sub, 'serif_xbi', k.get('sub_size', 72), W * 0.80) if sub else 0
                if 'y' in k:
                    by = H * k['y']
                else:                               # tự đặt ngay trên đỉnh đầu, không che đầu
                    ht = self.head_top(t0, t1)
                    bottom = (sz * 0.5 + ssz * 0.28) if sub else sz * 0.26
                    if MIN['on']:
                        ls_ = max(28, min(42, sz * 0.25)); bottom = sz * 0.24 + (ls_ * 1.75 if sub else 0) + (ls_ * 2.6 if k.get('chip') else 0)
                    by = H * 0.272 if ht is None else min(H * 0.36, ht - 36 - bottom)
                    while by - sz * (1.25 if (MIN['on'] and k.get('label')) else 0.98) < H * SAFE[1] and sz > 90:   # chạm mép trên vùng an toàn → thu chữ
                        sz -= 6; by = min(by + 3, H * 0.36)
                sy = H * k['y_sub'] if 'y_sub' in k else by + sz * 0.5   # y_sub < y → dòng phụ nằm TRÊN chữ lớn
            elif md == 'bright':
                sz = fit(main, 'display', k.get('size', 128), W * 0.84)
                ssz = fit(sub, 'serif_xbi', k.get('sub_size', 60), W * 0.80) if sub else 0
                by = H * k.get('y', 0.420); sy = by + 70
            else:                                   # low: dải dưới vùng an toàn
                sz = fit(main, 'display', k.get('size', 140), W * k.get('max_w', self.A.get('kw_max_w', 0.84)))
                ssz = fit(sub, 'serif_xbi', k.get('sub_size', 64), W * 0.80) if sub else 0
                if sub and 'y' in k and 'y_sub' not in k:      # baseline chữ lớn cố định, dòng phụ ngay dưới
                    by = H * k['y']; sy = by + ssz * 1.15
                elif sub:
                    sy = H * k.get('y_sub', 0.642); by = H * k['y'] if 'y' in k else sy - sz * 0.56
                else:
                    by = H * k.get('y', 0.630); sy = by
            scr = k.get('scrim', self.A.get('kw_scrim', 0))
            if scr:                                 # dải tối rất mềm sau chữ (không viền, không ô) — chỉ để đọc được trên nền sáng
                cy = by - sz * 0.25 + (ssz * 0.5 if sub else 0); hh = sz * 1.5 + (ssz if sub else 0)
                a0, a1 = int(max(0, cy - hh)), int(min(H, cy + hh))
                if a1 > a0:
                    yy = (np.arange(a0, a1, dtype=np.float32) - cy) / (hh * 0.55)
                    gm = (np.exp(-yy ** 2) * scr * op)[:, None, None]
                    roi = img[a0:a1].astype(np.float32); roi *= (1 - gm); img[a0:a1] = roi.clip(0, 255).astype(np.uint8)
            if k.get('pop'):                        # pop: chữ to lên rồi hạ về cỡ gốc khi xuất hiện (như chốt giá)
                pp = clamp((t - t0) / k.get('pop_d', 0.4)); sz = sz * (1 + float(k['pop']) * np.sin(np.pi * pp))
            kx = W * k.get('x', 0.5)                # x: tâm chữ theo tỉ lệ ngang (vd zigzag)
            stt = k.get('strike')                   # strike: giây gạch ngang chữ lớn (vd "KHÔNG PHẢI giá 1 căn nhà phố")
            st = ease((t - stt) / 0.22) if stt is not None else 0.0
            if k.get('persp'):                      # persp: khối chữ 3D xoay phối cảnh đặt vào khoảng trống (anh Vũ 30/11)
                self.persp_kw(img, k, t, ko)
                if not k.get('stack'): return
                continue
            if k.get('small'):                      # small: true = dòng chữ NHỎ đứng riêng (bạch kim xước, IN HOA giãn) tại x/y — vd zigzag xen to/nhỏ
                SO = lambda key, d: k.get(key, self.A.get(key, d))
                sf = SO('sub_font', 'semibold'); stx = main.upper(); trk = SO('sub_tracking', 0.24)
                sp_ = G(stx, sf, fit(stx, sf, sz, W * k.get('max_w', 0.72)), mat=SO('sub_material', 'platinum_brushed'), tracking=trk)
                T.over(img, sp_, kx + sz * 0.46 * trk - sp_['w'] / 2, by - sp_['base'] + (1 - a) * 8, op)
                if not k.get('stack'): return
                continue
            if MIN['on'] and not k.get('legacy'):
                self.kw_min(img, k, t, md, sz, by, ko, st)
                if not k.get('stack'): return
                continue
            an = k.get('anim'); ad = k.get('anim_d', {'slam': 0.24, 'blur': 0.45, 'wipe': 0.5}.get(an, 0.4))
            if an: a = 1.0 if an in ('wipe', 'blur') else min(1.0, (t - t0) / 0.08); op = a * ko
            gline(img, main, 'display', sz, kx, by + ((1 - a) * 10 if not an else 0), op * (1 - 0.4 * st), (t - t0 - 0.12 - (ad if an else 0)) / 0.7,
                  anim=(an, (t - t0) / ad) if an else None)
            if st > 0:
                mw = G(main, 'display', sz)['w']
                T.hline(img, kx - mw * 0.54, by - sz * 0.34, mw * 1.08 * st, max(6, int(sz * 0.07)), 'gold', op)
            if sub:                                 # dòng phụ: mặc định màu kem (chỉ chữ lớn mới vàng nhũ)
                kk = ease((t - t0 - 0.15) / 0.25) * ko
                sc = k.get('sub_color', self.A.get('sub_color', 'cream'))
                SO = lambda key, d: k.get(key, self.A.get(key, d))
                sf = SO('sub_font', 'serif_xbi'); stx = sub.upper() if SO('sub_upper', False) else sub
                ssz2 = ssz * SO('sub_scale', 1.0)
                if sf != 'serif_xbi': ssz2 = fit(stx, sf, ssz2, W * 0.78)
                yy_ = sy + (1 - kk) * 6 + SO('sub_dy', 0) * ssz
                if sc == 'gold': gline(img, stx, sf, ssz2, W / 2, yy_, kk)
                else:
                    trk = SO('sub_tracking', 0.01); trail = ssz2 * 0.92 * trk     # khoảng giãn sau chữ cuối → bù để căn giữa đúng
                    smat = SO('sub_material', None)     # 'platinum' = thỏi bạch kim cắt chữ (mặt gương + vát + độ dày khối)
                    if smat:
                        sp_ = G(stx, sf, ssz2 * 0.92, mat=smat, tracking=trk)
                        if kk > 0: T.over(img, sp_, W / 2 + trail / 2 - sp_['w'] / 2, yy_ - sp_['base'], kk)
                        sp_ = dict(sp_, xoff=0)
                    else:
                        sp_ = cline(img, stx, sf, ssz2 * 0.92, W / 2 + trail / 2, yy_, kk, color=sc, tracking=trk, shadow=0.75 if self.A.get('text_shadow', True) else 0.0)
                    rl = SO('sub_rule', 0)              # 2 vạch vàng mảnh hai bên dòng phụ
                    if rl and sp_ is not None:
                        cols_ = np.where(sp_['a'].max(0) > 0.1)[0]          # mép chữ thật (bỏ phần đệm/giãn)
                        x0_ = W / 2 + trail / 2 - sp_['w'] / 2 - sp_['xoff']
                        L_, R_ = x0_ + cols_[0], x0_ + cols_[-1]; lw = W * rl * kk; ym = yy_ - ssz2 * 0.30
                        T.hline(img, L_ - 22 - lw, ym, lw, 2, 'gold', kk)
                        T.hline(img, R_ + 22, ym, lw, 2, 'gold', kk)
            if not k.get('stack'): return       # stack: true = xếp chồng nhiều từ khoá cùng lúc (mỗi dòng y riêng), vd liệt kê nhấn mạnh

    # —— 3m · TỪ KHOÁ KIỂU MINIMAL (anh Vũ chốt 8/12): label nhỏ ở TRÊN (tuỳ chọn) · chữ lớn Inter · sub nhỏ IN HOA ở DƯỚI · ô nhãn xanh rêu ——
    def _rise(self, img, sp, x, base, p, op, clip_pad):
        """chữ trồi lên từ sau một mép che vô hình (expo) — x = mép trái glyph"""
        q = 1.0 if p >= 1 else (0.0 if p <= 0 else 1 - 2 ** (-10 * p))
        if q <= 0 or op <= 0: return
        dy = (1 - q) * clip_pad * 1.25
        top = base - sp['base'] + dy
        am = None
        if dy > 0.5:
            ys = top + np.arange(sp['h'], dtype=np.float32)
            am = np.clip((base + clip_pad * 0.32 - ys) / 3.0, 0, 1)[:, None].repeat(sp['w'], 1).astype(np.float32)
        T.over(img, sp, x - sp.get('gx', 0), top, op, amask=am)

    def kw_min(self, img, k, t, md, sz, by, ko, st):
        TFX['neg'] = bool(k.get('neg')); TFX['noneg'] = k.get('neg') is False; TFX['shine'] = bool(k.get('shine')); TFX['tone'] = k.get('tone') or auto_tone(k); TFX['burg'] = bool(k.get('burg')); na = TFX.get('negauto')
        if k.get('neg') is False: TFX['negauto'] = False
        try: self._kw_min(img, k, t, md, sz, by, ko, st)
        finally: TFX['neg'] = False; TFX['noneg'] = False; TFX['shine'] = False; TFX['tone'] = None; TFX['burg'] = False; TFX['negauto'] = na

    def _kw_min(self, img, k, t, md, sz, by, ko, st):
        t0 = k['t0']; main, sub, chp, lab = k['main'], k.get('sub', ''), k.get('chip', ''), k.get('label', '')
        an = k.get('anim')
        align = k.get('align') or ('left' if (md != 'top' and 'x' not in k and not k.get('stack')) else 'center')
        if 'size' not in k and not k.get('pop'): sz = min(sz, 150 if k.get('big') else 124)
        sz = fit(main, 'display', sz, W * k.get('max_w', self.A.get('kw_max_w', 0.78)))
        if k.get('count'):                                # số chạy (đếm lên/ngược) rồi chốt: "count": 0.9, "count_from": 99
            import re as _re
            m_ = _re.search(r'\d+', main)
            if m_:
                tgt = int(m_.group()); frm = int(k.get('count_from', 0)); q = clamp((t - t0) / float(k['count']))
                q = 1 - (1 - q) ** 3
                v = int(round(frm + (tgt - frm) * q)); nd = len(m_.group())
                main = main[:m_.start()] + str(v).zfill(nd) + main[m_.end():]
        sp = G(main, 'display', sz)
        if k.get('count') and t - t0 < float(k['count']) + 0.3:   # chốt số: phóng nhẹ rồi hạ
            pq = (t - t0 - float(k['count'])) / 0.3
            if 0 <= pq <= 1:
                sc = 1 + 0.12 * np.sin(np.pi * pq)
                rs = lambda a_: cv2.resize(a_, (max(1, int(sp['w'] * sc)), max(1, int(sp['h'] * sc))), interpolation=cv2.INTER_LINEAR)
                sp2 = dict(sp); sp2['w'] = max(1, int(sp['w'] * sc)); sp2['h'] = max(1, int(sp['h'] * sc))
                for kk in ('a', 'fill', 'rgb'):
                    if isinstance(sp.get(kk), np.ndarray): sp2[kk] = rs(sp[kk])
                sp2['base'] = sp['base'] * sc; sp2['gx'] = sp.get('gx', 0) * sc
                sp = sp2
        gw = sp['w'] - 2 * sp.get('gx', 0)                # bề rộng glyph thật (bỏ lề bóng)
        lx = W * k.get('lm', self.A.get('kw_lm', 0.11)) if align == 'left' else W * k.get('x', 0.5) - gw / 2
        if k.get('stack') and getattr(self, '_ingot', False) and k.get('card', True):   # LIỆT KÊ = THẺ PHA LÊ (anh Vũ chốt 8/12)
            ce = ease((t - t0) / 0.45) * ko
            if ce > 0.01:
                from vr360.ov import crystal as _crystal
                _crystal(img, lx - sz * 0.42, by - sz * 0.92 + (1 - ce) * 24, gw + sz * 0.84, sz * 1.3, ce, r=int(sz * 0.32))
        lsz = k.get('sub_size', max(28, min(42, sz * 0.25)) * self.A.get('sub_scale', 1.0))
        trk = k.get('sub_tracking', self.A.get('sub_tracking', 0.2)); sf = self.A.get('sub_font', 'inter_medium')
        def small(txt, base, delay):
            ls = G(txt.upper(), sf, lsz, mat='minimal_sub', tracking=trk)
            lgw = ls['w'] - 2 * ls.get('gx', 0)
            lxx = lx if align == 'left' else W * k.get('x', 0.5) - lgw / 2 + lsz * trk / 2
            self._rise(img, ls, lxx, base, (t - t0 - delay) / 0.45, ko, lsz)
        if lab: small(lab, by - sz * 0.78 - lsz * 0.6, 0.0)          # label: nhãn ngữ cảnh ở trên (PHÁP LÝ, VỊ TRÍ…)
        p = (t - t0 - (0.08 if lab else 0)) / k.get('anim_d', 0.55)
        if an in ('slam', 'blur', 'wipe'):
            ad = k.get('anim_d', {'slam': 0.24, 'blur': 0.45, 'wipe': 0.5}[an])
            s2, am = _anim_sprite(sp, an, (t - t0) / ad)
            T.over(img, s2, lx + gw / 2 - s2['w'] / 2, by - s2['base'], ko * (1 - 0.4 * st) * (1 if an != 'slam' else min(1, (t - t0) / 0.08)), amask=am)
        elif an == 'fade':
            e = ease((t - t0) / 0.4); T.over(img, sp, lx - sp.get('gx', 0), by - sp['base'] + (1 - e) * sz * 0.15, e * ko)
        else:
            self._rise(img, sp, lx, by, p, ko * (1 - 0.4 * st), sz)
        if st > 0:
            T.hline(img, lx - gw * 0.03, by - sz * 0.34, gw * 1.06 * st, max(5, int(sz * 0.06)), 'white', ko)
        yb = by + sz * 0.24
        if sub:                                            # sub: dòng nhỏ IN HOA ngay dưới, giữ đúng thứ tự lời nói
            yb += lsz * 1.45; small(sub, yb, 0.15)
        # ô nhãn xanh rêu ở dưới
        if chp:
            csz = k.get('chip_size', max(26, min(36, sz * 0.22)))
            c = T.chip(chp.upper(), 'inter_semibold', csz, k.get('chip_fill', self.A.get('chip_fill', 'moss')), tracking=0.12)
            cx_ = lx if align == 'left' else W * k.get('x', 0.5) - c['w'] / 2
            pc = (t - t0 - 0.35) / 0.45
            if pc > 0:
                q = 1 if pc >= 1 else 1 - 2 ** (-10 * pc)
                xs = np.arange(c['w'], dtype=np.float32)
                am = np.clip((q * c['w'] - xs) / 4, 0, 1)[None, :].repeat(c['h'], 0).astype(np.float32)
                T.over(img, c, cx_, yb + lsz * 0.75, ko, amask=am)

    # —— 3a · PHỤ ĐỀ KIỂU VUCUT (anh Vũ 21/11): cả câu theo lời, chữ thường nhỏ + từ khoá to vàng cùng dòng, hiện từng chữ ——
    def subs(self, img, t):
        SB = self.A.get('subs')
        if not SB: return
        for cl in SB['clusters']:
            t0, t1 = cl['t0'], cl['t1']
            if not (t0 - 0.02 <= t <= t1): continue
            ko = clamp((t1 - t) / 0.14)
            fs, gs = SB.get('size', 44), SB.get('gold_size', 96); col = tuple(SB.get('color', (222, 226, 232)))
            gap = SB.get('gap', 0.30) * fs; maxw = W * SB.get('max_w', 0.80)
            toks = []
            for txt, ts, kind in cl['parts']:
                if kind == 'g': sp = G(txt.upper(), 'display', gs)
                else: sp = S(txt, SB.get('font', 'semibold'), fs, col, SB.get('tracking', 0.0), 0.8)
                cs = np.where(sp['a'].max(0) > 0.08)[0]
                l, r = (cs[0], cs[-1] + 1) if len(cs) else (0, sp['w'])
                toks.append((sp, ts, kind, l, r))
            lines, cur, cw = [], [], 0
            for tk in toks:
                w_ = tk[4] - tk[3]
                if cur and cw + gap + w_ > maxw: lines.append(cur); cur, cw = [], 0
                cw += (gap if cur else 0) + w_; cur.append(tk)
            if cur: lines.append(cur)
            asc = lambda ln: max((fs * 0.80 if k != 'g' else gs * 0.92) for _, _, k, _, _ in ln)   # chữ vàng có dấu + khối dày
            dsc = lambda ln: max((fs * 0.28 if k != 'g' else gs * 0.22) for _, _, k, _, _ in ln)
            rg = SB.get('row_gap', 0.16) * fs
            base = H * SB.get('y', 0.632); bases = []
            for ln in reversed(lines):
                bases.append(base); base -= dsc(ln) + rg + asc(ln)
            bases.reverse()
            scr = SB.get('scrim', self.A.get('kw_scrim', 0))
            if scr:
                top_ = bases[0] - asc(lines[0]); bot_ = bases[-1] + dsc(lines[-1]); cy = (top_ + bot_) / 2; hh = (bot_ - top_) * 0.5 + fs * 1.6
                a0, a1 = int(max(0, cy - hh * 1.6)), int(min(H, cy + hh * 1.6))
                yy = (np.arange(a0, a1, dtype=np.float32) - cy) / hh
                gm = (np.exp(-yy ** 2) * scr * ko * clamp((t - t0) / 0.2))[:, None, None]
                roi = img[a0:a1].astype(np.float32); roi *= (1 - gm); img[a0:a1] = roi.clip(0, 255).astype(np.uint8)
            for ln, b in zip(lines, bases):
                lw = sum(r - l for _, _, _, l, r in ln) + gap * (len(ln) - 1); x = W / 2 - lw / 2
                for sp, ts, kind, l, r in ln:
                    k = ease((t - ts + 0.04) / (0.16 if kind != 'g' else 0.22))
                    if k > 0:
                        dy = (1 - k) * (8 if kind != 'g' else 14)
                        xo = 0 if kind == 'g' else sp.get('xoff', 0)
                        T.over(img, sp, x - l - xo, b - sp['base'] + dy, k * ko)
                        if kind == 'g':
                            sk = (t - ts - 0.1) / 0.8
                            if 0 <= sk <= 1: T.over(img, shimmer(sp, sk), x - l, b - sp['base'] + dy, 0.6 * k * ko)
                    x += (r - l) + gap

    # —— 3b · ĐỒ HOẠ LÔ ĐẤT (ngang × dài): mặt đất phối cảnh nhẹ, viền vàng chạy quanh ranh, kích thước sáng theo lời ——
    def plot(self, img, t):
        for pl in self.A.get('plot', []):
            t0, t1 = pl['t0'], pl['t1']
            if not (t0 - 0.02 <= t <= t1 + 0.3): continue
            op = ease((t - t0) / 0.3) * (1 - eio((t - t1) / 0.3))
            if op <= 0: continue
            wm, lm = float(pl.get('w', 10)), float(pl.get('l', 15))
            Sm = pl.get('scale', 40.0) * 10 / max(wm, 1) * min(1.0, 15 / max(lm, 1) * 1.0)   # px / m ở mép trước
            cx = W * pl.get('x', 0.5); by = H * pl.get('y', 0.40) + (1 - ease((t - t0) / 0.45)) * 18
            fy = pl.get('tilt', 0.8); pers = pl.get('pers', 0.008)
            def P(x, y):                             # x: ngang (m), y: sâu (m, 0 = mặt tiền)
                f = 1 / (1 + y * pers); return (cx + (x - wm / 2) * Sm * f, by - y * Sm * fy * f)
            SS = 3; ov = np.zeros((H, W, 3), np.uint8); a = np.zeros((H, W), np.float32)
            def poly(pts, col, alpha):
                L = np.zeros((H, W), np.uint8); pp = np.round(np.array(pts) * 8).astype(np.int32)
                cv2.fillPoly(L, [pp], 255, cv2.LINE_AA, 3); m = L.astype(np.float32) / 255 * alpha
                for c in range(3): ov[..., c] = (ov[..., c] * (1 - m) + col[c] * m).astype(np.uint8)
                np.maximum(a, m, out=a)
            def line(pts, col, th, alpha):
                L = np.zeros((H, W), np.uint8); pp = np.round(np.array(pts) * 8).astype(np.int32)
                cv2.polylines(L, [pp], False, 255, th, cv2.LINE_AA, 3); m = L.astype(np.float32) / 255 * alpha
                for c in range(3): ov[..., c] = (ov[..., c] * (1 - m) + col[c] * m).astype(np.uint8)
                np.maximum(a, m, out=a)
            corners = [P(0, 0), P(wm, 0), P(wm, lm), P(0, lm)]
            # đường trước mặt tiền
            if pl.get('road', True):
                poly([P(-3, 0.4), P(wm + 3, 0.4), P(wm + 3, -4.2), P(-3, -4.2)], (52, 50, 48), 0.9)
                for x in np.arange(-2.4, wm + 2.6, 1.6):
                    line([P(x, -1.9), P(x + 0.8, -1.9)], (236, 214, 170), 2, 0.7)
            # mặt đất + lưới mờ
            poly([(x + 10, y + 14) for x, y in corners], (10, 8, 6), 0.35); poly(corners, (146, 108, 66), 0.88)
            for x in np.arange(1, wm, 1): line([P(x, 0), P(x, lm)], (236, 214, 170), 1, 0.22)
            for y in np.arange(1, lm, 1): line([P(0, y), P(wm, y)], (236, 214, 170), 1, 0.22)
            # viền ranh chạy quanh lô
            per = [P(0, 0), P(wm, 0), P(wm, lm), P(0, lm), P(0, 0)]
            dr = pl.get('draw', 0.8); kd = eio((t - t0 - 0.05) / dr)
            if kd > 0:
                pts = _cut_poly(np.array(per, np.float32), kd)
                line(pts, (24, 18, 12), 9, 0.45); line(pts, PALETTE['gold'], 5, 1.0); line(pts, (255, 247, 214), 2, 0.85)
            # mép nhấn (ngang / dài) sáng lên đúng lúc nói
            hl = {k: tt for k, tt in pl.get('hl', [])}
            le = (P(0, 0), P(0, lm)) if pl.get('l_side', 'right') == 'left' else (P(wm, 0), P(wm, lm))
            for key, (p1, p2) in (('w', (P(0, 0), P(wm, 0))), ('l', le)):
                if key in hl:
                    kh = ease((t - hl[key]) / 0.35)
                    if kh > 0: line([p1, p2], PALETTE['gold_hi'], 10, 0.9 * kh)
            np.clip(a, 0, 1, out=a); a *= op
            img[:] = (img.astype(np.float32) * (1 - a[..., None]) + ov.astype(np.float32) * a[..., None]).astype(np.uint8)
            # nhãn kích thước
            if 'w' in hl:
                kh = ease((t - hl['w']) / 0.35) * op
                x0, y0 = P(0, 0); x1, _ = P(wm, 0); yy = y0 + 64
                if kh > 0:
                    sp = G(pl.get('w_text', f'{wm:g} m'.replace('.', ',')), 'display', pl.get('dim_size', 70))
                    T.over(img, sp, (x0 + x1) / 2 - sp['w'] / 2, yy + 34 - sp['base'] + (1 - kh) * 8, kh)
                    if pl.get('front'):
                        lab = S(pl['front'].upper(), 'semibold', 26, 'cream', 0.3, 0.7)
                        T.over(img, lab, (x0 + x1) / 2 - lab['w'] / 2 - lab['xoff'], yy + 52, kh)
            if 'l' in hl:
                kh = ease((t - hl['l']) / 0.35) * op
                if kh > 0:
                    left = pl.get('l_side', 'right') == 'left'
                    (xa, ya), (xb, yb) = (P(0, 0), P(0, lm)) if left else (P(wm, 0), P(wm, lm))
                    sp = G(pl.get('l_text', f'{lm:g} m'.replace('.', ',')), 'display', pl.get('dim_size', 70))
                    x_ = (min(xa, xb) - 26 - sp['w'] - (1 - kh) * 10) if left else (max(xa, xb) + 26 + (1 - kh) * 10)
                    T.over(img, sp, x_, (ya + yb) / 2 + sp['h'] * 0.25 - sp['base'] + 10, kh)
            if pl.get('inside') and t >= pl.get('inside_t', t0):
                ki = ease((t - pl.get('inside_t', t0)) / 0.35) * op
                (xa, ya), (xb, yb) = P(0, lm * 0.5), P(wm, lm * 0.5)
                sp = G(pl['inside'], 'display', pl.get('inside_size', 58))
                sp = T.scaled(sp, min(1.0, (xb - xa) * 0.9 / sp['w']))
                T.over(img, sp, (xa + xb) / 2 - sp['w'] / 2, (ya + yb) / 2 + sp['h'] * 0.3 - sp['base'], ki)

    # —— 3c · KHUNG HOTLINE: nhãn LE PHONG VU (Cinzel như watermark) + số vàng nhũ chữ đậm, đặt trên đầu người nói ——
    def hotline(self, img, t):
        hc = self.A.get('hotline_card')
        if not hc or not (hc['t0'] - 0.02 <= t <= hc['t1'] + 0.3): return
        k = ease((t - hc['t0']) / 0.35); op = k * (1 - eio((t - hc['t1']) / 0.3))
        if op <= 0: return
        if MIN['on']:                                  # minimal: nhãn nhỏ + số lớn trắng + gạch mảnh, không thẻ kính/viền vàng
            nsz = hc.get('size', 96 if hc.get('size', 42) <= 42 else hc['size'])
            num = G(hc['number'], 'display', nsz)
            lab = G(hc.get('label', 'LE PHONG VU').upper(), hc.get('label_font', self.A.get('sub_font', 'inter_medium')), hc.get('label_size', 30), mat='minimal_sub', tracking=hc.get('label_tracking', 0.2))
            if 'y' in hc: base = H * hc['y']
            else:
                ht = self.head_top(hc['t0'], hc['t1']); base = (H * 0.30 if ht is None else ht - 70)
                base = max(H * SAFE[1] + nsz * 1.3, base)
            cx = W * hc.get('x', 0.5); gw = num['w'] - 2 * num['gx']; lw = lab['w'] - 2 * lab['gx']
            TFX['hotlabel'] = bool(hc.get('label_burg'))
            try: self._rise(img, lab, cx - lw / 2 + 3, base - nsz * 0.78 - 30, (t - hc['t0']) / 0.45, op, 30)
            finally: TFX['hotlabel'] = False
            TFX['tone'] = hc.get('tone')
            try: self._rise(img, num, cx - gw / 2, base, (t - hc['t0'] - 0.08) / 0.55, op, nsz)
            finally: TFX['tone'] = None
            T.hline(img, cx - 50 * k, base + nsz * 0.22 + 8, 100 * k, 3, tuple(hc.get('rule_color', (255, 255, 255))), op * 0.8)
            return
        num = G(hc['number'], hc.get('font', 'display'), hc.get('size', 42))
        lab = S(hc.get('label', 'LE PHONG VU').upper(), hc.get('label_font', 'business'), hc.get('label_size', 24), 'white', hc.get('label_tracking', 0.32), 0.5)   # nhãn = tên anh Vũ, font watermark (chốt 21/11)
        pad = hc.get('pad', 110 if hc.get('size', 42) > 70 else 40); pw = max(num['w'], lab['w']) + pad; ph = lab['h'] + num['h'] + pad * 0.55
        if 'y' in hc: y0 = H * hc['y']
        else:
            ht = self.head_top(hc['t0'], hc['t1']); y0 = (H * 0.30 if ht is None else ht - 40) - ph
            y0 = max(H * SAFE[1], y0)
        y0 += (1 - k) * 16; cx = W * hc.get('x', 0.5); x0 = min(max(cx - pw / 2, W * SAFE[0]), W * SAFE[2] - pw); cx = x0 + pw / 2
        T.glass(img, x0, y0, pw, ph, tint=(30, 24, 19), alpha=0.58, opacity=op, radius=int(min(30, ph * 0.22)))
        rm = np.zeros((int(ph), int(pw)), np.uint8)
        cv2.rectangle(rm, (2, 2), (int(pw) - 3, int(ph) - 3), 255, 2, cv2.LINE_AA)
        g = T.gradient(int(ph), int(pw), PALETTE['gold_hi'], PALETTE['gold'], PALETTE['gold_lo'])
        T.over(img, dict(rgb=g, a=rm.astype(np.float32) / 255 * 0.9, base=0, w=int(pw), h=int(ph), xoff=0), x0, y0, op)
        gy = pad * 0.22; T.over(img, lab, cx - lab['w'] / 2 - lab['xoff'], y0 + gy, op)
        T.hline(img, cx - 28, y0 + gy + lab['h'] + 6, 56, 2, 'gold', op)
        ny = y0 + gy + lab['h'] + 14; T.over(img, num, cx - num['w'] / 2, ny, op)
        ks = (t - hc['t0'] - 0.35) / 0.7
        if 0 <= ks <= 1: T.over(img, shimmer(num, ks), cx - num['w'] / 2, ny, 0.8 * op)

    # —— 4 · câu trích (2 tầng: kem + vàng nhũ nghiêng) ——
    def quote(self, img, t):
        q = self.A.get('quote')
        if not q or not (q['t0'] <= t <= q['t1']): return
        ko = clamp((q['t1'] - t) / 0.2)
        k1 = ease((t - q['t0']) / 0.35) * ko
        cline(img, q['l1'], 'semibold', q.get('size1', 62), W / 2, H * q.get('y1', 0.395) + (1 - k1) * 8, k1, 'cream', 0.01, 0.4)
        t2 = q.get('t2', q['t0'] + 0.6)
        if t >= t2:
            k2 = ease((t - t2) / 0.3) * ko
            gline(img, q['l2'], 'serif_xbi', fit(q['l2'], 'serif_xbi', q.get('size2', 116), W * 0.84), W / 2,
                  H * q.get('y2', 0.458) + (1 - k2) * 8, k2, (t - t2 - 0.1) / 0.8)

    # —— 5 · khối ưu đãi % ——
    def offer(self, img, t):
        o = self.A.get('offer')
        if not o or not (o['t0'] <= t <= o['t1']): return
        t0, t1 = o['t0'], o['t1']; s = o.get('scale', 1.28)
        k = ease((t - t0) / 0.35); op = clamp((t1 - t) / 0.15)
        warm_dim(img, 0.0, 0.42, 0.50 * k * op)
        val = float(o['value']); cnt = val * ease((t - t0) / 0.6)
        txt = (f'{cnt:.1f}'.replace('.', ',') if val != int(val) else str(int(round(cnt))))
        num = G(txt, 'display', int(210 * s)); pct = G(o.get('unit', '%'), 'display', int(110 * s))
        tw = num['w'] + pct['w'] - 12; x0 = W / 2 - tw / 2; base = H * o.get('y', 0.263)
        T.over(img, num, x0, base - num['base'], op * k)
        T.over(img, pct, x0 + num['w'] - 12, base - pct['base'] - 84 * s, op * k)
        ks = (t - t0 - 0.6) / 0.8
        if 0 <= ks <= 1: T.over(img, shimmer(num, ks), x0, base - num['base'], 0.7 * op)
        if o.get('pre'):
            kl = ease((t - t0 - 0.1) / 0.3) * op
            le = S(o['pre'], 'semibold', 46, 'cream', 0.02, 0.6)
            T.over(img, le, x0 + 10 - le['xoff'], base - 150 * s - le['base'] - (1 - kl) * 8, kl)
        kb = ease((t - t0 - 0.35) / 0.35) * op
        if o.get('label'):
            l1 = S(o['label'], 'semibold', 38, 'cream', 0.22, 0.6); y1 = base + 80
            T.over(img, l1, W / 2 - l1['w'] / 2 - l1['xoff'], y1 - l1['base'] + (1 - kb) * 10, kb)
            L = 80 * kb
            T.hline(img, W / 2 - l1['w'] / 2 - 26 - L, y1 - 13, L, 2, 'gold', kb)
            T.hline(img, W / 2 + l1['w'] / 2 + 26, y1 - 13, L, 2, 'gold', kb)
        if o.get('sub'):
            kk = ease((t - t0 - 0.5) / 0.35) * op
            gline(img, o['sub'], 'serif_xbi', 84, W / 2, base + 170 + (1 - kk) * 10, kk, (t - t0 - 0.9) / 0.8)

    # —— 6 · thẻ liệt kê (tag 2 cột hoặc danh sách đánh số) ——
    def tag(self, img, text, cx, base, op, dy):
        tx = S(text, 'semibold', 36, 'cream', 0.01, 0.0)
        pw, ph = int(tx['w'] + 66), 70
        x0, y0 = cx - pw / 2, base - ph + 14 + dy
        T.glass(img, x0, y0, pw, ph, tint=(24, 19, 15), alpha=0.58, opacity=op, radius=14)
        bar = dict(rgb=T.glitter_gold(ph - 24, 5, seed=3), a=np.ones((ph - 24, 5), np.float32), base=0, w=5, h=ph - 24, xoff=0)
        T.over(img, bar, x0 + 18, y0 + 12, op)
        T.over(img, tx, x0 + 38 - tx['xoff'], y0 + ph / 2 - tx['h'] / 2 - 1, op)

    def chips(self, img, t):
        for c in self.A.get('chips', []):
            if not (c['t'] <= t <= c['t'] + c['d']): continue
            eo = clamp((c['t'] + c['d'] - t) / 0.25); items = c['items']
            if c.get('numbered') or items[0]['text'][:2].isdigit():
                x0 = W * 0.11; rows = [H * 0.528, H * 0.584, H * 0.640][-len(items):] if len(items) <= 3 else \
                    [H * 0.640 - (len(items) - 1 - i) * H * 0.056 for i in range(len(items))]
                for i, (it, by) in enumerate(zip(items, rows)):
                    if t < it['t'] - 0.05: continue
                    k = ease((t - it['t'] + 0.05) / 0.35) * eo
                    n, txt = (it['text'][:2], it['text'][2:].strip()) if it['text'][:2].isdigit() else (f'{i + 1:02d}', it['text'])
                    ns = G(n, 'display', 56)
                    T.over(img, ns, x0 - (1 - k) * 30, by - ns['base'], k)
                    ts = S(txt, 'semibold', 40, 'cream', 0.01, 0.6)
                    tx = x0 + ns['w'] + 18 - (1 - k) * 30
                    T.over(img, ts, tx - ts['xoff'], by - ts['base'] - 4, k)
                    T.hline(img, tx, by + 14, ts['w'] * ease((t - it['t'] - 0.15) / 0.5), 2, 'gold', k * 0.8)
            else:
                rows = [items[i:i + 2] for i in range(0, len(items), 2)]
                base_rows = [H * 0.640 - (len(rows) - 1 - r) * H * 0.050 for r in range(len(rows))]
                for r, row in enumerate(rows):
                    widths = [int(S(it['text'], 'semibold', 36, 'cream', 0.01, 0.0)['w'] + 66) for it in row]
                    gap = 18; tot = sum(widths) + gap * (len(row) - 1); x = W / 2 - tot / 2
                    for it, wd in zip(row, widths):
                        if t >= it['t'] - 0.05:
                            k = ease((t - it['t'] + 0.05) / 0.3) * eo
                            self.tag(img, it['text'], x + wd / 2, base_rows[r], k, (1 - k) * 14)
                        x += wd + gap

    # —— 7 · dãy số liệu 3 cột ——
    def stats(self, img, t):
        s = self.A.get('stats')
        if not s or not (s['t0'] <= t <= s['t1']): return
        ko = clamp((s['t1'] - t) / 0.2); items = s['items']; n = len(items)
        colw = (W * 0.88) / n; x0 = W * 0.06
        for i, (v, lab) in enumerate(items):
            k = ease((t - s['t0'] - i * 0.35) / 0.35) * ko
            cx = x0 + colw * (i + 0.5)
            vs = S(v, 'bold', 44 if len(v) < 10 else 40, 'cream', 0.0, 0.5)
            ls = S(lab, 'medium', 20, 'gold_hi', 0.22, 0.4)
            T.over(img, ls, cx - ls['w'] / 2 - ls['xoff'], H * 0.590 - ls['base'] + (1 - k) * 6, k)
            T.over(img, vs, cx - vs['w'] / 2 - vs['xoff'], H * 0.632 - vs['base'] + (1 - k) * 6, k)
            if i < n - 1:
                T.over(img, dict(rgb=np.full((70, 1, 3), 220, np.float32), a=np.full((70, 1), 0.45, np.float32), base=0, w=1, h=70, xoff=0),
                       x0 + colw * (i + 1), H * 0.574, k)

    # —— 8 · nhãn đường chạy dọc con đường, bám flycam ——
    def road_layer(self):
        if 'pm' in self._road: return self._road
        r = self.road; cw, ch = 1000, 320; ly = 160
        cv = np.zeros((ch, cw, 3), np.float32); ca = np.zeros((ch, cw), np.float32)
        def paste(sp, x, y):
            h, w = sp['h'], sp['w']; x, y = int(round(x)), int(round(y))
            a = sp['a'][:, :, None]
            cv[y:y + h, x:x + w] = cv[y:y + h, x:x + w] * (1 - a) + sp['rgb'] * a
            ca[y:y + h, x:x + w] = ca[y:y + h, x:x + w] * (1 - a[..., 0]) + a[..., 0]
        title = G(r['title'], 'display', r.get('size', 104))
        paste(title, cw / 2 - title['w'] / 2, ly - 16 - title['base'])
        sub = T.sprite(T.nfc(r.get('sub', '')), 'semibold', 30, 'cream', tracking=0.16, shadow=0.7) if r.get('sub') else None
        lw = int(max(title['w'], sub['w'] if sub else 0) + 20)
        paste(dict(rgb=np.broadcast_to(np.array((240, 196, 96), np.float32), (4, lw, 3)).copy(), a=np.ones((4, lw), np.float32), w=lw, h=4),
              cw / 2 - lw / 2, ly - 2)
        if sub: paste(sub, cw / 2 - sub['w'] / 2 - sub.get('xoff', 0), ly + 14)
        ang = math.degrees(math.atan2(r['p2'][1] - r['p1'][1], r['p2'][0] - r['p1'][0]))
        cx = r['p1'][0] + (r['p2'][0] - r['p1'][0]) * r.get('at', 0.5); cy = r['p1'][1] + (r['p2'][1] - r['p1'][1]) * r.get('at', 0.5)
        M = cv2.getRotationMatrix2D((cw / 2, ly), -ang, 1.0); M[0, 2] += cx - cw / 2; M[1, 2] += cy - ly
        self._road['pm'] = cv2.warpAffine(cv * ca[..., None], M, (W, H)); self._road['a'] = cv2.warpAffine(ca, M, (W, H))
        self._road['orb'] = cv2.ORB_create(3000); self._road['H'] = {}
        return self._road

    def road_label(self, img, base, t):
        r = self.road
        if not r or not (r['t0'] <= t <= r['t1']): return
        e = ease((t - r['t0']) / 0.45) * clamp((r['t1'] - t) / 0.35)
        if e <= 0: return
        L = self.road_layer(); orb = L['orb']
        def gray(im):
            g = cv2.cvtColor(im, cv2.COLOR_RGB2GRAY); g[:int(H * 0.2)] = 0; return g
        if 'ref' not in L:
            ref = frame_at(os.path.join(self.da, 'base.mp4'), r['ref_t'])
            L['ref'] = orb.detectAndCompute(gray(ref), None)
        key = round(t * FPS)
        if key not in L['H']:
            kp, d = orb.detectAndCompute(gray(base), None); Hm = np.eye(3)
            if d is not None and L['ref'][1] is not None:
                m = cv2.BFMatcher(cv2.NORM_HAMMING, crossCheck=True).match(L['ref'][1], d)
                if len(m) >= 30:
                    a_ = np.float32([L['ref'][0][x.queryIdx].pt for x in m]); b_ = np.float32([kp[x.trainIdx].pt for x in m])
                    Hm2, _ = cv2.findHomography(a_, b_, cv2.RANSAC, 3.0)
                    if Hm2 is not None: Hm = Hm2
            L['H'][key] = Hm
        Hm = L['H'][key]
        pm = cv2.warpPerspective(L['pm'], Hm, (W, H)); a = cv2.warpPerspective(L['a'], Hm, (W, H)) * e
        sh = cv2.GaussianBlur(a, (0, 0), 6) * 0.45
        f = img.astype(np.float32) * (1 - sh[..., None]); f = f * (1 - a[..., None]) + pm * e
        img[:] = np.clip(f, 0, 255).astype(np.uint8)
        if MASK['on'] and MASK['m'] is not None: np.maximum(MASK['m'], a, out=MASK['m'])

    # —— 9 · chuyển cảnh chương + vệt sáng ——
    @staticmethod
    def _zoomed(img, sc):
        h, w = img.shape[:2]
        big = cv2.resize(img, (int(w * sc), int(h * sc)), interpolation=cv2.INTER_LINEAR)
        y0 = (big.shape[0] - h) // 2; x0 = (big.shape[1] - w) // 2
        return big[y0:y0 + h, x0:x0 + w]

    def transition(self, img, t):
        if not self.trans: return img
        c = min(self.trans, key=lambda c: abs(t - c)); d = t - c; R = 0.13
        if abs(d) > R: return img
        s = (1 - abs(d) / R) ** 1.4
        small = cv2.resize(img, (540, 960), interpolation=cv2.INTER_AREA).astype(np.float32)
        if self.trans[c] == 'whip':
            sh = int((-1 if d < 0 else 1) * 540 * 0.24 * s)
            small = cv2.warpAffine(small, np.float32([[1, 0, sh], [0, 1, 0]]), (540, 960), borderMode=cv2.BORDER_REFLECT)
            kk = 1 + int(80 * s); out = cv2.filter2D(small, -1, np.ones((1, kk), np.float32) / kk, borderType=cv2.BORDER_REFLECT)
        else:
            sc = 1 + 0.18 * s; acc = np.zeros_like(small)
            for j in range(6): acc += self._zoomed(small, sc * (1 + 0.06 * s * j / 5))
            out = acc / 6
        out = cv2.resize(out, (W, H), interpolation=cv2.INTER_CUBIC); a = min(1, s * 1.6)
        return (img.astype(np.float32) * (1 - a) + out * a).clip(0, 255).astype(np.uint8)

    def leak(self, img, t):
        lw, lh = 135, 240
        acc = None
        for t0, d, pk, dr, yc in self.leaks:
            if not (t0 <= t <= t0 + d): continue
            if acc is None:
                acc = np.zeros((lh, lw, 3), np.float32); self._yx = np.mgrid[0:lh, 0:lw].astype(np.float32)
            YY, XX = self._yx; k = (t - t0) / d
            amp = max(0.0, math.sin(math.pi * k)) ** 1.3 * pk
            cx = lw * (0.5 + dr * (-0.9 + 1.8 * k)); cy = lh * yc
            r1 = np.exp(-(((XX - cx) / (lw * 0.55)) ** 2 + ((YY - cy) / (lh * 0.42)) ** 2))
            r2 = np.exp(-(((XX - cx * 0.7 - lw * 0.15) / (lw * 0.25)) ** 2 + ((YY - cy - lh * 0.1) / (lh * 0.2)) ** 2))
            acc += (r1[..., None] * np.array([255, 150, 70], np.float32) * 0.85 + r2[..., None] * np.array([255, 214, 150], np.float32)) * amp
        if acc is None: return img
        lay = cv2.resize(np.clip(acc, 0, 255), (W, H), interpolation=cv2.INTER_CUBIC)
        a = img.astype(np.float32)
        return (255 - (255 - a) * (255 - lay) / 255).clip(0, 255).astype(np.uint8)

    # —— 10 · watermark SĐT trôi chậm ——
    def watermark(self, img, t):
        wmc = self.A.get('watermark')                  # chuỗi, hoặc {"text","font","size","tracking","opacity"}
        if wmc is False: return                         # "watermark": false = tắt
        cfg = wmc if isinstance(wmc, dict) else ({'text': wmc} if wmc else
              {'text': 'LE PHONG VU', 'font': 'business', 'size': 37, 'tracking': 0.32, 'opacity': 0.34, 'y_c': 0.72, 'y_a': 0.06})   # mặc định anh Vũ duyệt
        txt = cfg.get('text')
        if not txt: return
        if self.wm is None: self.wm = T.sprite(txt, cfg.get('font', 'medium_italic'), cfg.get('size', 30), cfg.get('color', 'cream'),
                                               tracking=cfg.get('tracking', 0.06), shadow=cfg.get('shadow', 0.35))
        x = W * 0.5 + W * 0.27 * math.sin(2 * math.pi * t / 26.0) - self.wm['w'] / 2
        y = H * cfg.get('y_c', 0.40) + H * cfg.get('y_a', 0.17) * math.sin(2 * math.pi * t / 37.0 + 1.1)   # y_c/y_a: dải trôi (anh Vũ 8/12: dời xuống dưới dải chữ)
        MASK['skip'] = True; T.over(img, self.wm, x, y, cfg.get('opacity', 0.38)); MASK['skip'] = False

    # —— 11 · khung kết ——
    def end_bg(self, t):
        b = self.end.get('bg')
        if not b: return None
        if not hasattr(self, '_eb'):
            vf = "crop=ih*9/16:ih:(iw-ih*9/16)*0.5:0,scale=1080:1920:flags=lanczos,fps=30"
            self._eb = reader(b['src'] if os.path.isabs(b['src']) else os.path.join(self.da, b['src']), vf=vf, ss=b.get('in', 0.0) + max(0, t - self.end_t))
        return next(self._eb, None)

    def end_card(self, img, t, t_end):
        en = self.end; k0 = t - self.end_t
        s = 1.0 + 0.05 * clamp(k0 / 3.4)
        if s > 1.0: img[:] = self._zoomed(img, s)
        a = img.astype(np.float32); ink = np.array(PALETTE['ink'], np.float32)
        a += (ink - a) * (0.45 * ease(k0 / 0.6)); img[:] = a.clip(0, 255).astype(np.uint8)
        e = lambda d, dur=0.5: ease((k0 - d) / dur)
        brand = self.A.get('brand', {})
        k = e(0.2, 0.9); y = H * 0.270
        sp = G(en.get('title', brand.get('name', '')), 'display', 140)
        T.over(img, sp, W / 2 - sp['w'] / 2, y - sp['base'], k)
        L = 300 * e(0.5, 0.7); T.hline(img, W / 2 - L / 2, y + 34, L, 2, 'gold', k)
        for i, ln in enumerate(en.get('lines', [])):
            if i == 0: cline(img, ln, 'medium', 28, W / 2, y + 92, e(0.7), 'cream', 0.14, 0.6)
            else: cline(img, ln, 'semibold', 38, W / 2, y + 150 + (i - 1) * 50, e(0.85), 'gold_hi', 0.0, 0.6)
        kp = e(1.1)
        if en.get('price') and kp > 0:
            pr = G(en['price'], 'display', 112)
            gf = S(en.get('price_tag', ''), 'black', 32, 'cream', 0.4) if en.get('price_tag') else None
            tw = pr['w'] + ((30 + gf['w'] + 52) if gf else 0); x = W / 2 - tw / 2; base = H * 0.468
            T.over(img, pr, x, base - pr['base'], kp)
            if gf:
                pill(img, x + pr['w'] + 30 + (gf['w'] + 52) / 2, base - 40, gf['w'] + 52, 62, kp, alpha=0.6)
                T.over(img, gf, x + pr['w'] + 30 + 26 - gf['xoff'], base - 40 - gf['h'] / 2 - 2, kp)
        kc = e(1.4)
        if en.get('cta') and kc > 0:
            cta = S(en['cta'], 'medium', 36, 'cream')
            cy = H * 0.535 + (1 - kc) * 12
            pill(img, W / 2, cy, cta['w'] + 100, 88, kc, alpha=0.5)
            T.over(img, cta, W / 2 - cta['w'] / 2 - cta['xoff'], cy - cta['h'] / 2 - 2, kc)
        kh = e(1.7); hot = en.get('hotline', brand.get('hotline'))
        if hot and kh > 0:
            hl = S('HOTLINE', 'semibold', 26, 'gold_hi', 0.4, 0.4); ph = G(hot, 'display', 84)
            tw = hl['w'] + 26 + ph['w']; x = W / 2 - tw / 2; base = H * 0.625 + (1 - kh) * 10
            T.over(img, hl, x - hl['xoff'], base - 22 - hl['base'], kh)
            T.over(img, ph, x + hl['w'] + 26, base - ph['base'], kh)
        fo = clamp((t_end - t) / 0.45)
        if fo < 1: img[:] = (img.astype(np.float32) * fo).astype(np.uint8)

    # —— ghép 1 khung ——
    def frame(self, base, matte, t, t_end):
        CUR['t'] = t
        img = base.copy()
        self.watermark(img, t)                       # lớp phủ chìm dưới cùng: nằm dưới mọi chữ, thẻ, đồ hoạ
        dc = self.cards.dim_amount(t)
        if dc > 0.001: img = cv2.addWeighted(img, 1 - dc, np.full_like(img, PALETTE['ink']), dc, 0)
        self.cards.draw(img, t)
        h = self.A.get('hook')
        if h and t < h['out'] + 0.4:
            bg = img.copy()
            MASK['skip'] = True; self.hook_bg(bg, t); MASK['skip'] = False
            if matte is not None and t < h.get('behind_until', 0) and self.is_aroll(t):
                a = cv2.GaussianBlur(matte, (5, 5), 0).astype(np.float32)[..., None] / 255
                img = (img.astype(np.float32) * a + bg.astype(np.float32) * (1 - a)).astype(np.uint8)
            else:
                img = bg
            self.hook_fg(img, t)
        if any(k.get('behind') and k['t0'] - 0.02 <= t <= k['t1'] for k in self.kw):   # CHỮ 3D SAU NGƯỜI (anh Vũ 30/11)
            bg = img.copy(); MASK['skip'] = True; self.keywords(bg, t, behind=True); MASK['skip'] = False   # qc không tính chữ sau người là đè đầu
            if matte is not None and self.is_aroll(t):
                a = solid_matte(matte)[..., None]
                img = (img.astype(np.float32) * a + bg.astype(np.float32) * (1 - a)).astype(np.uint8)
            else:
                img = bg
        self.wordmark(img, t)
        dim_all(img, self.darkness(img, t))
        self.plot(img, t)
        self.keywords(img, t)
        self.subs(img, t)
        self.hotline(img, t)
        self.offer(img, t)
        self.chips(img, t)
        self.quote(img, t)
        self.stats(img, t)
        self.road_label(img, base, t)
        img = self.transition(img, t)
        if self.end and t >= self.end_t:
            b = self.end_bg(t)
            if b is not None:
                kx = clamp((t - self.end_t) / 0.35)
                img = (img.astype(np.float32) * (1 - kx) + b.astype(np.float32) * kx).astype(np.uint8) if kx < 1 else b.copy()
            self.end_card(img, t, t_end)
        img = self.leak(img, t)
        return img

def guides(img):
    x0, y0, x1, y1 = SAFE
    cv2.rectangle(img, (int(W * x0), int(H * y0)), (int(W * x1), int(H * y1)), (255, 60, 60), 2)
    return img

def main():
    ap = argparse.ArgumentParser()
    ap.add_argument('da'); ap.add_argument('--frames'); ap.add_argument('--sheet', type=float)
    ap.add_argument('--guides', action='store_true'); ap.add_argument('--out')
    ap.add_argument('--draft', action='store_true', help='bản nháp nhanh: 540×960, 15 khung/s → DA/fx_draft.mp4')
    a = ap.parse_args()
    src = os.path.join(a.da, 'base.mp4')
    if not os.path.exists(src): die('Chưa có DA/base.mp4 — chạy `realcut.py base DA` trước')
    mp = os.path.join(a.da, 'matte.mp4'); has_m = os.path.exists(mp)
    t_end = probe(src)['dur']
    fx = FX(a.da)
    if a.frames or a.sheet:
        qc = os.path.join(a.da, 'qc'); os.makedirs(qc, exist_ok=True)
        ts = [float(x) for x in a.frames.split(',')] if a.frames else list(np.arange(0.2, t_end, a.sheet))
        ims = []
        for t in ts:
            for k in fx.kw:          # quyết định chế độ màu như lúc render (tại t0)
                if k.get('pos') == 'auto' and k['t0'] <= t <= k['t1'] + 0.35 and (k['t0'], k['main']) not in fx.mode:
                    b0 = frame_at(src, k['t0'] + 0.02); fx.kw_mode(b0, k)
            base = frame_at(src, t)
            m = frame_at(mp, t, gray=True, vf='scale=1080:1920') if has_m else None
            if fx.end and t >= fx.end_t and hasattr(fx, '_eb'): del fx._eb
            im = fx.frame(base, m, t, t_end)
            if a.guides: guides(im)
            if a.frames: cv2.imwrite(os.path.join(qc, f'fx_{t:06.2f}.jpg'), im[..., ::-1], [cv2.IMWRITE_JPEG_QUALITY, 90])
            ims.append(im)
        if a.sheet:
            cols, tw = 8, 216; th = int(tw * H / W); rows = [ims[i:i + cols] for i in range(0, len(ims), cols)]
            sheet = np.full((th * len(rows), tw * cols, 3), 20, np.uint8)
            for r, row in enumerate(rows):
                for c_, im in enumerate(row):
                    tile = cv2.resize(im, (tw, th), interpolation=cv2.INTER_AREA)
                    cv2.putText(tile, f'{ts[r * cols + c_]:.1f}', (6, 22), cv2.FONT_HERSHEY_SIMPLEX, 0.6, (255, 230, 120), 2)
                    sheet[r * th:(r + 1) * th, c_ * tw:(c_ + 1) * tw] = tile
            cv2.imwrite(os.path.join(qc, 'fx_sheet.jpg'), sheet[..., ::-1], [cv2.IMWRITE_JPEG_QUALITY, 85])
        print(f'✓ {len(ts)} khung → {qc}')
        return
    out = a.out or os.path.join(a.da, 'fx_draft.mp4' if a.draft else 'fx.mp4')
    step = 2 if a.draft else 1                        # nháp: vẽ 1/2 số khung, thu 540p, nén nhanh
    wr = Writer(out, W // 2, H // 2, FPS / 2, crf=26, preset='veryfast') if a.draft else Writer(out, W, H, FPS, crf=17, preset='medium')
    mt = reader(mp, gray=True, vf='scale=1080:1920') if has_m else None
    st = time.time(); n = int(round(t_end * FPS))
    for i, fr in enumerate(reader(src)):
        t = i / FPS
        m = next(mt, None) if mt else None
        if i % step: continue
        im = fx.frame(fr, m, t, t_end)
        if a.draft: im = cv2.resize(im, (W // 2, H // 2), interpolation=cv2.INTER_AREA)
        wr.write(np.ascontiguousarray(im))
        if i and i % max(300, n // 4) == 0: print(f'  chữ {i}/{n} · còn ~{(time.time() - st) / i * (n - i):.0f}s', flush=True)
    wr.close()
    print(f'✓ {out} (có chữ, chưa tiếng{" · NHÁP 540p" if a.draft else ""}) · {time.time() - st:.0f}s')

if __name__ == '__main__':
    main()
