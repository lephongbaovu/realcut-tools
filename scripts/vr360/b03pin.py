import sys, json, cv2, subprocess, numpy as np
sys.path.insert(0, '/home/claude/vr'); import ov
P = json.load(open('/home/claude/pin/b03.json'))['pts']
SRC = '/home/claude/langlo/broll_916/flycam_tram_916.mp4'
def make(a, b, out, label='THỬA 717', sub='Lô góc'):
    cap = cv2.VideoCapture(SRC); cap.set(cv2.CAP_PROP_POS_FRAMES, int(a * 30))
    w = subprocess.Popen(['ffmpeg', '-v', 'error', '-y', '-f', 'rawvideo', '-pix_fmt', 'bgr24', '-s', '1080x1920', '-r', '30', '-i', '-',
                          '-c:v', 'libx264', '-preset', 'veryfast', '-crf', '16', '-pix_fmt', 'yuv420p', out], stdin=subprocess.PIPE)
    for i in range(int(a * 30), int(b * 30)):
        ok, f = cap.read()
        if not ok: break
        x, y = P[i]; t = (i - a * 30) / 30; ov.NOW['t'] = t
        ov.float_pin(f, x, y, t - 0.3, stem=110, scale=1.0)
        w.stdin.write(f.tobytes())
    w.stdin.close(); w.wait(); print('ok', out)
make(0.0, 9.7, '/home/claude/vr/out/P1.mp4')
make(6.0, 8.8, '/home/claude/vr/out/P2.mp4')
make(8.5, 11.6, '/home/claude/vr/out/P3.mp4')
