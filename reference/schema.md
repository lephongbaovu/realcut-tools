# Cấu trúc file dự án realcut (cập nhật 8/12/2026)
Mọi mốc = GIÂY của `cut.mp4` (sau 1.1× và cắt lặng) — tra bằng `realcut.py phrases DA`.
Quyết định phong cách nằm ở SKILL.md; file này chỉ là khoá json. Mẫu đã duyệt: `templates/duan_*` (dự án), `templates/datnen_*` (lô 10×15, móc giá + đồ hoạ lô), `templates/eaning_*` (đất nền + bản đồ + extras) — chỉ mở khi cần xem một khoá. Mẫu làm thời chữ v2 nên từ khoá viết IN HOA; kiểu minimal viết thường, hoa đầu ý + tên riêng.
**Bỏ trống = mặc định script = bộ VÀNG THỎI XƯỚC (mục 2b, `style` mặc định `ingot` từ 8/12) cho chữ, ghim, đường, ranh, bản đồ, extras.** `"style": "minimal"` = bộ trắng cũ. Ghi chú cũ: (Inter trắng phẳng, nhãn nhỏ IN HOA, ô nhãn xanh rêu, màu chữ tự đổi theo nền — chốt 8/12), watermark, nhạc, mọi mức âm. `"style": "v2"` = bộ chữ cũ vàng xước LPV + bạch kim (chỉ khi anh yêu cầu). Chỉ ghi khoá khi anh Vũ yêu cầu đổi.

## 0 · Cách viết nhanh (đi lần lượt theo lời anh)
1. Câu nói giá → `hook` · tên dự án → `wordmark` hoặc keyword `big: true` · ý anh nhấn → `keywords` · liệt kê nhấn mạnh → keyword `stack` zigzag · con số → thẻ `stat` · kích thước lô → `plot` · chương → thẻ `chapter` · câu "anh chị nào quan tâm…" → `hotline_card`. Không dùng hiệu ứng nào mà lời không có chỗ cho nó.
2. `pos`: cảnh người nói → `top` (tự đặt trên đỉnh đầu); trên B-roll bỏ `pos` → tự nằm dải trên (y 0.25).
3. `transitions` ở điểm cắt cảnh trong nguồn + khi vào/ra bản đồ; `whip` cùng hướng chuyển động máy.
4. `audio.sfx` cho tiếng gắn tay (giá nhắc lại = `tinh_tien`, "tăng giá" = `apple_pay`).
5. B-roll: `in + d×speed` ≤ độ dài clip, quá là đứng hình không báo.

## 1 · `DA/edit.json` — tầng nền
```json
{
 "ratio": "9:16",
 "grade": {"preset": "neutral", "strength": 1.0, "sat": 1.03},   // neutral | warm | golden
 "end_hold": 0.3,                       // giữ sau lời cuối (không khung kết)
 "broll": [
   {"t": 14.49, "d": 2.2, "src": "B02",  // id trong DA/broll/index.json, "MAP1", hoặc đường dẫn file
    "in": 0.3, "speed": 1.4,             // flycam chậm 1.3–1.6; cảnh người 1.0
    "move": "push",                      // push | pull | left | right | up | down | rise | none (bản đồ: none)
    "xf": 0}                             // 0 = cắt cứng (mặc định)
 ],
 "aroll_zoom": [
   {"t": 8.54, "d": 1.3, "from": 1.0, "to": 1.05},       // đẩy chậm
   {"t": 9.86, "d": 2.0, "type": "punch", "scale": 1.12}  // cắt cận một nhịp (câu giá)
 ]
}
```

## 2 · `DA/ads.json` — chữ, đồ hoạ, âm thanh gắn tay
```json
{
 "brand": {"name": "ERA City", "hotline": "0949.435.499"},

 "hook": {                               // MÓC GIÁ
   "price": "630 TRIỆU", "price_t": 3.38, // price_t = đầu câu "với mức giá…"
   "count": 0.7,                         // số chạy, chốt ngay trước khi anh đọc số (tinh_tien tự thêm lúc chốt)
   "pop": 0.18, "pop_d": 0.9,            // to lên lúc đọc số, hạ ở chữ đơn vị
   "out": 7.0,                           // rời ngay sau câu
   "price_size": 230, "price_y": 0.30,   // tuỳ chọn
   "strike": [["800 TRIỆU", 0.1, 0.9, 0.18]],   // tuỳ chọn: giá so sánh bị gạch [chữ, hiện, gạch, y]
   "tag": "GIÁ FULL", "tag_t": 4.1,      // tuỳ chọn, chỉ khi lời có
   "behind_until": 5.1                   // tuỳ chọn: trước mốc này giá nằm sau người (matte)
 },
 "wordmark": {"t0": 7.36, "t1": 8.56, "text": "ERA City", "label": "DỰ ÁN"},

 "keywords": [
   {"t0": 8.55, "t1": 9.87, "main": "Ưu đãi", "sub": "cực kỳ hấp dẫn", "pos": "top"},
   {"t0": 11.0, "t1": 13.2, "main": "Full thổ cư", "label": "Pháp lý", "chip": "Sổ riêng", "pos": "top"},
   {"t0": 14.1, "t1": 15.3, "main": "Bậc nhất", "size": 150, "anim": "slam", "sfx": "pop_punch"},
   {"t0": 20.0, "t1": 21.4, "main": "Cam kết", "sub": "bàn giao đúng hạn", "anim": "wipe", "sfx": "shimmer_soft"},
   {"t0": 30.1, "t1": 33.0, "main": "NHÌN THẤY", "stack": true, "x": 0.38, "y": 0.27, "size": 80, "pop": 0.2, "sfx": "thock"},
   {"t0": 60.2, "t1": 63.0, "main": "5×30", "stack": true, "small": true, "x": 0.62, "y": 0.33}
 ],
 //  pos: top = trên đỉnh đầu người nói (tự thu nhỏ nếu chạm mép) · bỏ trống trên B-roll = dải trên y 0.25
 //  MINIMAL (mặc định 8/12): main viết thường, hoa đầu ý + tên riêng ("Trung tâm Buôn Ma Thuột"; số giữ nguyên "5 × 30 m")
//    label = nhãn ngữ cảnh nhỏ IN HOA ở TRÊN chữ lớn (chỉ khi lời có: "Pháp lý", "Vị trí") · sub = dòng nhỏ IN HOA ở DƯỚI, theo đúng lời
//    chip = ô nhãn xanh rêu dưới cùng, 1–2 lần/video (FULL THỔ CƯ, số chương) · chip_fill (mặc định "moss")
//    align: left (mặc định trên B-roll, lề x 0.11 = kw_lm) | center (mặc định trên người / zigzag / có x)
//    anim bỏ trống = trồi lên từ sau mép (expo 0.55 s) · "fade" = mờ + nhích · slam | wipe | blur vẫn dùng được
//    màu chữ TỰ ĐỘNG theo nền dưới chữ: tối/vừa → trắng + bóng mềm (vừa sáng: bóng đậm hơn) · rất sáng → chữ xanh đen #141C18
//    legacy: true = vẽ mục này theo kiểu cũ
//  size: cấp 1 = 150, cấp 2 = 112 (minimal tự giới hạn 124, big 150 nếu bỏ trống) · sub_size · y · y_sub · x · max_w (≤ 0.78)
 //  big: true = tên dự án cực to · layout: "stack3" = main / & / sub cùng cỡ
 //  anim: slam | wipe | blur (bỏ trống = hiện mờ + nhích lên) · anim_d · có anim thì bỏ pop
 //  strike: giây gạch ngang chữ lớn (minimal: vạch trắng) (đi với sfx "swipe", sfx_t = strike)
 //  stack: true + x, y = dòng zigzag · small: true = chữ nhỏ IN HOA giãn (ý phụ, không tiếng)
 //  sfx / sfx_t / sfx_db: tiếng nhấn gắn theo chữ (bảng mục 7)

 "plot": [                               // ĐỒ HOẠ LÔ ĐẤT ngang × dài, đúng tỉ lệ
   {"t0": 10.9, "t1": 12.55, "w": 10, "l": 15, "x": 0.5, "y": 0.37, "scale": 38,
    "hl": [["w", 10.92], ["l", 11.46]],  // mép sáng + số đúng lúc anh đọc
    "front": "Mặt tiền", "inside": "FULL THỔ CƯ", "inside_t": 12.05, "l_side": "right", "draw": 0.8}
 ],
 "cards": [
   {"t": 26.8, "d": 2.8, "type": "stat", "value": "152", "unit": "căn", "label": "nhà phố thương mại", "y": 0.29},
   {"t": 52.4, "d": 1.3, "type": "chapter", "num": "01", "text": "Vay ngân hàng", "y": 0.30},   // chỉ thẻ chương tối nền · minimal: ô số rêu + tên chương chữ lớn + gạch trắng
   {"t": 52.5, "d": 7.9, "type": "source", "text": "Theo CSBH của CĐT", "y": 0.185, "font": "medium_italic"}
 ],
 "hotline_card": {"t0": 46.46, "t1": 48.67, "number": "0949.435.499", "x": 0.80, "y": 0.20},   // minimal: nhãn nhỏ "label" (mặc định LE PHONG VU) + số chữ lớn trắng + gạch mảnh, không thẻ kính
 "transitions": [[5.13, "zoom"], [26.80, "whip"]],

 "audio": {
   "sfx": [{"file": "tinh_tien", "t": 61.2}, {"file": "apple_pay", "t": 38.9}],   // tên trong thư viện hoặc đường dẫn; "db" khi cần
   "music_steps": [[0, 4], [5.3, -2]],   // tuỳ chọn: nâng/hạ nhạc theo đoạn (dB)
   "music_gain": 1.1                     // chỉ ghi khi anh chê nhạc to/nhỏ (bước ×0.7 / ×1.4)
 }
}
```
Khoá cũ vẫn chạy nhưng **không dùng** (trái mặc định đã chốt): `chips`, `quote`, `offer`, `stats`, `road`, `end`, `leaks`, `subs`, thẻ `label`/`spec`, `pos: "low"/"auto"`, `"style": "classic"`/`"v2"`, `display_font`, `sub_color`, `big_material`, `sub_material`.


## 2b · Bộ chữ VÀNG THỎI XƯỚC (mặc định từ 8/12/2026 — video Làng Lò 717) — script tự đặt các khoá dưới (ghi ra để đổi)
```json
"text_ingot": "gold", "display_font": "lpv", "sub_font": "lpv", "sub_scale": 1.12, "sub_tracking": 0.14,
"text_light": true, "text_neg_all": false, "text_neg_auto": false, "text_sub_gold": false
```
- Mọi chữ lớn + nhỏ: font LPV Display, chất liệu vàng thỏi xước (`scripts/ingot.py`: vân xước ngang, dải phản chiếu chéo, vát cạnh bắt sáng góc trên trái, độ dày khối đồng tối, bóng đổ).
- **Tông tự gán** (`auto_tone` trong adsfx.py): chữ lớn có số → vàng thỏi; có từ cảm xúc/trải nghiệm/lối sống (homestay, nghỉ dưỡng, ở ngay, đi bộ, du lịch, văn hoá, ẩm thực, thương lượng, mới, đẹp…) → vàng hồng; còn lại vàng thỏi. Ghi `tone` chỉ khi muốn đè.
- Từng keyword `"tone": "gold"` (thông tin cứng: tên, số, giá, diện tích, mặt tiền, hotline) | `"rose"` (vàng hồng xước: cảm xúc/trải nghiệm — homestay, nghỉ dưỡng, ở ngay, đi bộ ra biển, thương lượng). Móc giá `hook.tone`, hotline `hotline_card.tone`.
- Vệt sáng chỉ ở 3–4 điểm nhấn: keyword `"shine": true`, `hook.shine`.
- Không ô nhãn xanh rêu (`chip` → đổi thành `sub`). Gạch dưới hotline `hotline_card.rule_color: [214,158,60]`.
- LE PHONG VU cuối: `hotline_card`: `"label_font": "business", "label_burg": true, "label_size": 44, "label_tracking": 0.32` (font watermark, đỏ rượu vang + vệt vàng ánh kim).
- Đồ hoạ VR/flycam (`scripts/vr360/ov.py`): ranh lô, ghim, que, đường đi, vòng lan đều tông vàng (`LGOLD`, `LWHITE` = vàng nhạt); chữ trong đồ hoạ cũng vàng thỏi (`INGOT['tone']`, cảnh tiện ích/homestay/thẻ pha lê dùng `rose`).
- Mẫu đầy đủ: `templates/langlo_ads.json`, `templates/langlo_edit.json`.

## 3 · Thứ tự vẽ mỗi khung
nền → watermark (chìm dưới cùng) → thẻ → móc giá (lớp sau người qua matte) → wordmark → tối nền (thẻ chương) → đồ hoạ lô → từ khoá → hotline → chuyển cảnh → vệt sáng.

## 4 · File sinh ra trong DA
`words.json`, `words_cut.json`, `cut.mp4`, `segments.json`, `matte.mp4`, `head.json` (prep) · `broll_916/`, `broll/index.json`, `broll/sheet_*.jpg` (broll) · `broll_916/MAP*.mp4`, `*_sfx.json`, `geo_cache.json` (map/extras) · `base.mp4` → `fx.mp4` / `fx_draft.mp4` → `final.mp4` / `draft.mp4` · `qc/` (ảnh thử, qc_report.txt, qc_flags.jpg, levels.txt).

## 5 · `DA/map.json` — bản đồ khoảng cách (`map`)
```json
{"maps": [{
  "id": "MAP1", "t": 20.0, "d": 8.0,          // giây trên video, độ dài
  "home": {"name": "", "at": "12.6680, 108.0380",
           "thumb": "thumb_lo.jpg", "thumb_w": 300,       // sơ đồ phân lô bung ra từ ghim rồi thu về
           "thumb_t": [[7.4, 9.6]], "thumb_pos": "right"}, // giây TRONG bản đồ, đúng câu nói về lô; phía không có đường
  "zoom": 3.0,                                 // zoom gần lô, chạy theo đầu tuyến, cuối lùi toàn cảnh
  "items": [                                   // thứ tự & giây theo lời anh
    {"name": "Nút giao cao tốc", "t": 21.3, "at": "12.666, 108.155", "km": 2},   // km anh đưa → hiện đúng số đó
    {"name": "Chợ trung tâm", "t": 25.8}                                          // at bỏ trống → tra OSM (hay nhầm, phải soát)
  ],
  "dist": "road",                              // road = đường bộ OSRM | line = chim bay
  "show_min": false,                           // true = "≈ N phút" (chỉ khi anh muốn)
  "rings": [1, 3]                              // tuỳ chọn: vòng bán kính km
}]}
```
- Vệ tinh Google mặc định (`"tiles": "bing"` để đổi). `at` nhận `"12.68, 108.05"`, link Google Maps, `[lat, lon]`.
- **Luôn `map DA --check` trước**, đưa anh bảng vị trí + km xác nhận (km lệch > 25 % → script cảnh báo). `map DA --frames 21,26` xem thử → `map DA` dựng → thêm vào edit.json `{"t": 20.0, "d": 8.0, "src": "MAP1", "move": "none"}`. Chạy `map` **sau** `broll`.
- `mix` tự thêm tiếng chạy ranh theo tuyến + tiếng lùi toàn cảnh (tắt: `audio.map_sfx: false`). Lúc bản đồ hiện không đặt chữ ads.json đè lên.
- Mỗi tiện ích ~1.3–1.5 s; > 5–6 tiện ích → tách 2 bản đồ.

## 6 · `DA/extras.json` — đồ hoạ bản đồ mở rộng (`extras DA [pair|ranh|zone|cards|all]`, chạy sau `map`)
```json
{
 "pair": {"id": "sodo_ghep", "top": "<toàn cảnh.jpg>", "top_crop": [0.12, 0.43, 0.99, 0.995], "bottom": "<sơ đồ cận.jpg>", "labels": ["TOÀN CẢNH", "SƠ ĐỒ PHÂN LÔ"], "d": 8},
 "ranh": {"id": "EANING", "xa": "Ea Ning", "map": "MAP1", "d": 2.65},
 "zone": {"id": "QH1", "d": 7.98, "poly": ["12.63, 108.22", "…"], "home": "12.633029, 108.220984",
          "image": "<phối cảnh.jpg>", "image_pts": [[x, y], [x, y], [x, y]], "poly_pts": [[0, 14], 10, 9],
          "t_draw": [1.0, 2.9], "t_reveal": [3.25, 4.25], "thumb_t": [[0.4, 1.9]], "label": "PHỐI CẢNH MINH HOẠ"},
 "cards": {"MAP1": [{"item": 0, "src": "nutgiao.jpg", "crop": [0, 380, 436, 625]}, {"item": 1, "src": "trungtam.mov", "in": 4.0, "stem": "elbow"}]}
}
```
- `pair` → `broll_916/<id>.mp4`: nền than ấm, 2 khung viền (minimal: trắng) + nhãn nhỏ. Câu nói số lô/diện tích; dùng lần 2 thì `"in": 4.3`.
- `ranh` → ranh xã/phường (dữ liệu 2025, tự tải) line sáng chạy → zoom liền mạch vào lô, khung cuối trùng khung đầu `map` (nối không thấy cắt). Đặt ngay trước bản đồ; keyword tên xã dải trên.
- `zone` → khu quy hoạch: ranh `poly` (lat,lon theo bản vẽ, canh theo đường thật trên vệ tinh) line chạy (`t_draw`) → vạch sáng quét lộ phối cảnh (`t_reveal`; thêm `audio.sfx` shimmer_soft lúc t + t_reveal[0]). `image_pts` = 3 điểm trên ảnh ↔ `poly_pts` (chỉ số đỉnh, hoặc [i, j] = trung điểm). Luôn ghi "PHỐI CẢNH MINH HOẠ".
- `cards` → thẻ ảnh/video bật ra từ điểm đến lúc đường chạy tới, dây nối (minimal: trắng), tự né đường/ghim/thẻ km, thu về trước đoạn kế. `t0/t1` bỏ trống = tự tính; ảnh dọc thì `crop` lấy phần 16:9. `map` chạy lại thì chạy lại `extras cards`.

## 7 · Thư viện tiếng (`sfx` theo chữ / `audio.sfx`)
| tên | dùng cho |
|---|---|
| `tinh_tien` | mọi chỗ **giá** (móc giá tự thêm; giá nhắc lại gắn tay) — file anh Vũ, `assets/sfx_user/` |
| `apple_pay` | ý "tăng giá": mua sỉ, tăng trưởng bền vững — file anh Vũ |
| `pop_punch` | chữ cấp 1 đi với `slam`: thông số, giá trị |
| `boom_tail` | 1 lần/video: ý chốt / câu kết |
| `riser_hit` | vào đoạn/chương lớn (đỉnh rơi đúng `sfx_t`) |
| `shimmer_soft` | chữ `wipe`, quét phối cảnh |
| `swipe` | vạch `strike` |
| `vip_reveal` | khí dâng → chốt cửa trầm + hợp âm ấm ngân (không chuông) — chữ về đẳng cấp/riêng tư: PHÒNG VIP, khu khách hàng thân thiết |
| `thock` / `puff` / `bubble` | dòng zigzag — chọn 1 loại cả video (mặc định thock; puff sang/chậm; bubble nhanh/trẻ) |
Tiếng nhấn chính 3–7/video, cách ≥ 2.5 s, không đè whoosh. Whoosh chuyển cảnh và tiếng chạy ranh tự thêm. Không "ting"/chuông nào khác.

## 8 · Âm thanh & đo
- Mặc định (`mix.py`): nhạc "Life is a Dream" (Mixkit 837) chạy liền, tự tải, drop tự đặt lúc chốt giá; có lời nhạc ~15–17 dB dưới giọng, lúc ngừng tự dâng; giọng EQ rõ chữ + nén nhẹ; tổng −14 LUFS.
- Bộ nhạc khác (chỉ khi anh muốn): `audio.music` = `raising_me_higher` · `motivating_mornings` · `smile` · `a_new_life`, hoặc đường dẫn file; `false` = không nhạc.
- **Đo**: `realcut.py levels DA [--video fx_draft.mp4]` → `qc/levels.txt` (nhạc dưới giọng từng 10 s, từng SFX dưới giọng, cờ ⚠). Đích: nhạc 15–17 dB, whoosh 4–8 dB, tiếng nhấn/giá 6–10 dB dưới giọng.

## 9 · Cận người nói & cắt theo phách
- `realcut.py cut AROLL DA --zoom 1.6 --head-y 0.47`: cắt khung cận từ nguồn độ phân giải cao (DJI 1728×3072 → 1080×1920 không mất nét), đỉnh đầu ở 0.47 khung.
- `realcut.py beatsnap DA [--max 0.15] [--lock t,…]`: dời điểm cắt B-roll (+ chuyển cảnh trùng) về phách nhạc ±0.15 s, chữ giữ theo lời. Chạy sau khi chốt edit.json, trước `base`; bản cũ lưu `*_prebeat.json`.

## 10 · Chữ sau người & khối chữ 3D phối cảnh (thêm 30/11/2026 — ERA City nhà bán hàng, chờ anh Vũ chốt)
Thêm vào từng mục `keywords`:
- `"behind": true` — chữ nằm SAU người nói: vẽ ở lớp riêng, người phủ lên qua matte (đã lấp lỗ thủng + nới mép). Không đặt `aroll_zoom` trong đoạn có chữ sau người (matte không theo zoom).
- (kiểu v2 — minimal hạn chế dùng, khối ra màu bạch kim) `"persp": {"yaw": 28, "pitch": 0, "depth": 22, "swing": 55, "swing_p": 0, "drift": 7, "drift_p": 2.5}` — KHỐI CHỮ 3D XOAY PHỐI CẢNH (nâng cấp 30/11: khối đùn dày dần ra sau khi hiện, tự xoay trôi nhẹ `drift` độ suốt lúc hiện cho cảm giác khối thật, mép trước có viền sáng, vệt sáng chỉ quét mặt chữ; `swing_p` = vào bằng ngả từ trên xuống — dùng cho chữ chốt cuối): khối vàng xước đùn dày theo hướng xa, xoay như bảng chữ gắn nghiêng; vào bằng xoay bản lề (`swing` độ, 0.55 s) rồi vệt sáng chéo chạy qua. `main` xếp tầng bằng `|` ("PHÒNG|VIP"), `sub` = dòng bạch kim dưới (`sub_size`), `size` cỡ dòng (~60–100), `x`/`y` = tâm khối. yaw > 0 khi đặt bên TRÁI (mặt quay vào giữa), < 0 bên phải; `pitch` âm/dương = ngả theo trần/sàn.
- Tư duy đặt (anh Vũ 30/11): chữ KHÔNG che điểm nổi bật của cảnh (màn LED, logo, cửa, sa bàn, màn cảm ứng) — xem khung sạch đầu/giữa/cuối đoạn, chọn khoảng trống hai bên/trần; cỡ vừa với bối cảnh, không quá to.
- Ví dụ: `{"t0": 42.6, "t1": 47.4, "main": "PHÒNG|VIP", "sub": "RIÊNG TƯ TUYỆT ĐỐI", "size": 96, "sub_size": 26, "x": 0.25, "y": 0.47, "behind": true, "persp": {"yaw": 30}}`
- (chỉ kiểu `"style": "v2"`) Màu chữ lớn thay thế (ads.json gốc `"big_material"`): `gold_brushed` (mặc định của v2) · `gold_deep` (vàng đậm hổ phách — anh Vũ chốt cho ERA City nhà bán hàng 30/11: nội thất sáng/kem/nhiều chi tiết vàng thì vàng đậm tách nền tốt hơn) · `bronze_brushed` (đồng tối) · `champagne_brushed` (nhạt, khó đọc trên nền kem).
- Chữ ngay SAU ĐẦU (kiểu bìa tạp chí): `behind: true`, không `persp`, `y` ≈ ngang mặt (đỉnh đầu + ~0.07), chọn cảnh người đứng yên giữa khung, sau đầu là mảng trơn — vd mở đầu ĐỊA ĐIỂM HOT.

## 11 · Cân sáng cảnh ngược sáng (`edit.json` → `relight`, thêm 30/11/2026)
`"relight": [{"t0": 72.4, "t1": 87.0, "shadow": 0.45, "person": 0.55, "sat": 0.12, "fade": 0.8}]` — nâng vùng tối/trung (giữ cửa kính sáng, cuộn sáng mềm không cháy), `person` = sáng thêm riêng người nói qua matte, cộng sáng đều 3 kênh nên không ám màu. Chạy lại `base`.
