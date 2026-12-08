"""Chất liệu VÀNG THỎI XƯỚC cho chữ (anh Vũ chốt 8/12/2026): mặt vàng khối vân xước ngang + dải phản chiếu chéo,
mép vát bắt sáng góc trên trái, độ dày khối đồng tối + bóng đổ. tone: 'gold' (vàng thỏi) | 'rose' (vàng hồng).
ingot(fill) nhận mặt nạ chữ (float 0..1, có lề) → (rgb float32 RGB, alpha)."""
import numpy as np, cv2
PAL = {'gold': [(255, 236, 170), (222, 170, 70), (150, 96, 28), (246, 206, 120)], 'gold_side': (92, 58, 16),
       'rose': [(255, 228, 214), (226, 148, 128), (136, 70, 62), (242, 190, 172)], 'rose_side': (84, 38, 34)}
_c = {}
def ingot(fill, tone='gold', key=None, SS=2):
    k = (key, tone, fill.shape) if key is not None else None
    if k is not None and k in _c: return _c[k]
    h0, w0 = fill.shape
    a = cv2.resize(fill, (w0 * SS, h0 * SS), interpolation=cv2.INTER_CUBIC).clip(0, 1); h, w = a.shape
    rows = np.where(a.max(1) > 0.3)[0]; th = (rows[-1] - rows[0] + 1) if len(rows) else h
    size = th / 0.72
    rng = np.random.default_rng(h * 31 + w)
    streak = cv2.GaussianBlur(rng.normal(0, 1, (h, w)).astype(np.float32), (0, 0), sigmaX=size * 0.9, sigmaY=0.6 * SS); streak /= streak.std() + 1e-6
    fine = cv2.GaussianBlur(rng.normal(0, 1, (h, w)).astype(np.float32), (0, 0), sigmaX=size * 0.25, sigmaY=0.35 * SS); fine /= fine.std() + 1e-6
    dt = cv2.distanceTransform((a > 0.5).astype(np.uint8), cv2.DIST_L2, 5)
    hg = np.clip(dt / max(1.5, size * 0.05), 0, 1)
    gy, gx = np.gradient(cv2.GaussianBlur(hg, (0, 0), SS * 0.5))
    n = np.dstack([-gx, -gy, np.full_like(gx, 0.25)]); n /= np.linalg.norm(n, axis=2, keepdims=True)
    L = np.array([-0.5, -0.7, 0.5]); L /= np.linalg.norm(L); Hh = L + np.array([0, 0, 1.0]); Hh /= np.linalg.norm(Hh)
    diff = np.clip((n * L).sum(2), 0, 1); spec = np.clip((n * Hh).sum(2), 0, 1) ** 20
    y0 = rows[0] if len(rows) else 0
    t = np.clip((np.arange(h, dtype=np.float32)[:, None] - y0) / max(1, th), 0, 1)
    c0, c1, c2, c3 = [np.array(p, np.float32) for p in PAL[tone]]
    base = np.where(t < 0.42, c0 + (c1 - c0) * (t / 0.42), np.where(t < 0.6, c1 + (c2 - c1) * ((t - 0.42) / 0.18), c2 + (c3 - c2) * ((t - 0.6) / 0.4)))
    base = np.broadcast_to(base.reshape(h, 1, 3), (h, w, 3))
    xx = np.linspace(0, 1, w, dtype=np.float32)[None, :]
    band = np.exp(-((xx * 0.9 - t * 0.6 - 0.18) / 0.16) ** 2)
    lum = 1.0 + 0.10 * streak + 0.06 * fine + 0.35 * band
    flat = (hg >= 0.999)[..., None]
    col = np.where(flat, base * lum[..., None], base * (0.35 + 1.15 * diff[..., None]) * (1 + 0.05 * streak[..., None]))
    col = np.clip(col + 255 * spec[..., None] * (1 - flat) * 0.9, 0, 255)
    side = np.clip(cv2.dilate(a, np.ones((max(2, int(size * 0.035)),) * 2)) - a, 0, 1)
    sh = cv2.GaussianBlur(np.roll(np.roll(a, max(2, int(size * 0.05)), 0), max(1, int(size * 0.03)), 1), (0, 0), max(2, size * 0.05)) * 0.7
    alpha = np.clip(a + side + sh * (1 - a) * (1 - side), 0, 1)
    rgb = col * a[..., None] + np.array(PAL[tone + '_side'], np.float32) * (side * (1 - a))[..., None] + np.array((6, 4, 2), np.float32) * (sh * (1 - a) * (1 - side))[..., None]
    rgb = rgb / np.maximum(alpha[..., None], 1e-4)
    rgb = cv2.resize(rgb, (w0, h0), interpolation=cv2.INTER_AREA); alpha = cv2.resize(alpha, (w0, h0), interpolation=cv2.INTER_AREA)
    out = (rgb.astype(np.float32), alpha.astype(np.float32))
    if k is not None:
        if len(_c) > 400: _c.clear()
        _c[k] = out
    return out
