# vr360 · dựng cảnh từ tour VR360 của anh Vũ (mẫu Làng Lò 717, 8/12/2026)

Bộ script dựng làm lần đầu cho video Thửa 717 Làng Lò — **còn gắn cứng đường dẫn của dự án đó** (/home/claude/vr, /home/claude/vrsrc, /home/claude/langlo). Dự án VR360 mới: chép thư mục này, sửa đường dẫn + toạ độ ở đầu mỗi file.

- Tải ảnh 360: `https://<tour>.pages.dev/tour.json`, `data.json` (lô, ranh `polygon_wgs84`, tiện ích, homestay), ô ảnh `tiles/<scene>/3/<f>/<y>/<x>.webp` (6 mặt × 8×8 ô 384 px) → ghép `face_<f>.jpg`.
- `cube.py`: dựng khung phối cảnh từ 6 mặt (yaw, pitch dương = nhìn xuống, vfov) + chiếu lat/lng → màn hình (giống `yawPitchFor` của tour).
- `clean.py`: xoá đồ hoạ cũ in sẵn trên mặt dưới (ranh, nhãn, đường ra biển): dán ảnh ranh sạch của anh theo homography 9 đỉnh ranh + inpaint đường vàng.
- `vrshot.py`: cảnh VR theo mốc camera + ghim + đường; cân màu về flycam (Reinhard Lab, `grade.json`).
- `ov.py`: đồ hoạ — **ghim lô mẫu E** (`prism_pin`: ranh chạy viền vàng → khối kính phát sáng mọc lên → nhãn "LÔ GÓC" vàng ánh kim + "362 m²" gradient sáng), `float_pin` (flycam, 1 điểm), thẻ pha lê `crystal` + `ink_text` (chữ xanh rêu đậm, vệt vàng), nhãn nhỏ Be Vietnam Pro Bold vàng ánh kim.
- `track.py`: bám 1 điểm (căn nhà) trên flycam bằng optical flow + homography; `b03pin.py` vẽ ghim lên flycam.
- `shots.py`/`shots2.py`/`hs.py`: các cảnh của video Làng Lò (bản đồ VR thay bản đồ vệ tinh, homestay hiện dần, cận góc 66 m, diện tích nhìn thẳng xuống).
