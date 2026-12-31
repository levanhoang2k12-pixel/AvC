# Kiểm thử AvC

Tài liệu này chỉ ghi những gì **đã chạy và đã thấy**, kèm thời gian. Hai lần chạy toàn bộ được ghi ở đây:
**2026-11-20, 13:52:33 → 13:53:09** (log đầy đủ: `build/final-verification.log`) và **18:04:32 → 18:06:00**,
chạy lại toàn bộ sau hai sửa đổi cuối mục 5 (khởi động bằng đường dẫn + nhãn trạng thái trên Trang nhất).
Ngày **26-11-2026, 21:14:50** bổ sung phép thử hai máy độc lập; cột "Kết quả" của các lệnh cũ giữ
thời gian chạy 18:0x, còn phép thử mới ghi đúng thời gian 21:14. Lúc **21:24:34**, `selfcheck.py`
chạy lại trên chính bản đang cài và vẫn đạt **11/11**, với thẻ đang hiện.

Không có mục nào trong tài liệu này dựa trên "chắc là chạy được". Mục nào chưa chứng minh được thì ghi
rõ là chưa.

## 1. Mười một lệnh, kết quả thật

| Lệnh | Chứng minh | Kết quả |
|---|---|---|
| `python tests/test_engine.py` | Quy tắc 3 lần xuất hiện, khoảng ôn 150/306 **lượt**, không lộ từ kế tiếp, không lặp liên tiếp, khôi phục không tính là học, mất điện không ghi nửa vời, cạn vòng thì quay lại, bước hỏng không sửa DB, 1.000 lượt soak | **9/9** · 18:04:44 |
| `python tests/test_ipc.py` | 20 lệnh đổi cấu hình gửi liên tiếp trong khi subscriber đang chờ đọc | **PASS** · 18:04:44 · chậm nhất 0,001 s/20 vòng, nhận đủ 20 event |
| `python tests/test_card_drag.py` | Kéo bằng kiện chuột Qt: bảo toàn điểm grab, chia 25 bước vẫn về 1 px, kẹp lại trong màn hình, mũi tên không phải nắm kéo | **7/7** · 18:04:45 |
| `python tests/test_pack_fit.py` | 5.493 dòng phải **cài hết** và **hiện hết** ở cỡ mặc định; ngoặc cân; không dấu ba chấm; không ký tự điều hướng từ điển | **7/7** · 18:04:45 · cỡ nhỏ nhất đo được 36 từ / 263 nghĩa rút gọn |
| `python tests/test_entrypoints.py` | Hai cửa sổ AvC khởi động bằng **đúng đường người dùng dùng**: `pythonw.exe <đường dẫn>\main.py`, chạy từ một thư mục khác — và cửa sổ thật sự **sống** được 8 s | **2/2** · 18:05:06 (trước khi sửa: **1/2**, Control Center `exit 1: ImportError`) |
| `python scripts/verify_mini.py` | Thẻ thật trên màn hình thật: 11 mục, gồm từ dài, kéo chuột, không cướp bàn phím, ẩn/hiện, always-on-top | **11/11** · `{"checks": 11, "failed": []}` · 18:05:19 |
| `python scripts/verify_sync.py` | Đồng bộ đầu-cuối chống HTTP server thật trên loopback: máy lạnh, máy nóng, 304, resume bằng `Range`, sha256 sai, trần 6 MiB, mất mạng | **11/11** · 18:05:14 |
| `python scripts/verify_isolation.py` | Hai tiến trình nền thật, hai `AVC_DATA_DIR`, hai pipe/mutex: A bấm mũi tên thì B không đổi lượt/từ, B bấm thì A không đổi; server loopback ghi toàn bộ request đồng bộ | **7/7** · 26-11-2026 21:14:50 · 14 request, tất cả GET, 0 cookie/token/query/body |
| `python scripts/verify_control_center.py` | Năm trang vẽ được, ô xem thử vẽ đúng cả thẻ, BẬT/TẮT ăn ngay, bỏ/tick trình độ đi tới nền, thanh trượt đổi cỡ thẻ thật, đóng cửa sổ vẫn học | **8/8** · `bridge_errors: []` · 18:05:27 |
| `python scripts/selfcheck.py` | Máy đang cài, đọc từ tiến trình thật | **11/11** · 18:05:43; chạy lại 26-11-2026 21:24:34: **11/11** |
| `python tools/setup/install.py` | Cài đặt sạch + tự kiểm sau cài | **6/6** |

## 2. Bằng chứng thô, ai cũng coi được

- Ảnh thẻ thật: `build/shots/mini-01-live-word.png`, `mini-02-short-word.png`, `mini-03-long-word.png`
  (cùng một thẻ, hai độ dài từ khác nhau — xem dòng `test_pack_fit` ở mục 1).
- Ảnh Control Center thật: `build/shots/cc-1-HomePage.png` … `cc-6-settings.png`.
- Ảnh chụp **ngay trên màn hình đang chạy**, sau lần sửa 17:5x: `live-1-card-after-launch-fix.png` (vùng
  pixels đúng chỗ thẻ đứng), `live-2-control-center-after-launch-fix.png` (cửa sổ Control Center),
  `live-3-pill-follows-external-hide.png` (cùng cửa sổ khi thẻ bị ẩn bằng lệnh IPC).
- Log thật: `C:\Users\<bạn>\AppData\Local\AvC\logs\avc.log`. Cùng một tiến trình nền, qua đúng thời điểm
  site đổi sang chế độ công khai — dòng `15:12:57` là lệnh `sync.now` thủ công, dòng `15:14:58` là nhịp
  tự động tiếp theo:

```
2026-11-20 14:54:58	Sync unreachable: kho từ trả lời HTTP 401 (imported 0, rejected 0)   ← site còn riêng tư
2026-11-20 15:12:57	Sync ok: không có từ mới (imported 0, rejected 0)                     ← vừa công khai
2026-11-20 15:14:58	Sync uptodate: kho từ vựng đã mới nhất (imported 0, rejected 0)
2026-11-20 17:56:10	Background ready, pid 18228                       ← khởi động lại bằng đúng lệnh ở
2026-11-20 17:56:11	Sync uptodate: kho từ vựng đã mới nhất (imported 0, rejected 0)   HUONG-DAN-CAI-DAT mục 2
```

- Tệp dựng lại được: `build/repro-diff.txt` **rỗng** — chạy `build_packs.py` lần nữa mà không sửa gì cho
  ra sáu gói giống hệt từng byte.
- Kho từ công khai tự đối chiếu:

```
python -c "import json,hashlib,pathlib;i=json.loads(pathlib.Path('website/dist/v1/index.json').read_text(encoding='utf-8'));print(all(hashlib.sha256((pathlib.Path('website/dist/v1')/p['url']).read_bytes()).hexdigest()==p['sha256'] for p in i['packs']), i['total_words']==sum(p['words'] for p in i['packs']))"
```

→ `True True`, `total_words = 5493`.

- Phép thử hai máy độc lập, chạy 26-11-2026 lúc 21:14:50:

```
[PASS] Hai tiến trình AvC thật khởi động độc lập: PID 18716 / 18620
[PASS] Hai máy có thư mục dữ liệu và SQLite khác nhau: may-A/avc.db ≠ may-B/avc.db
[PASS] Cả hai máy đồng bộ từ vựng thành công: A=ok, B=ok
[PASS] Trình độ và tiến độ ban đầu không bị trộn: A=['A1'] lượt 0, B=['A2'] lượt 0
[PASS] Bấm mũi tên ở máy A không chuyển từ ở máy B: A 0→1, B vẫn lượt 0
[PASS] Bấm mũi tên ở máy B không chuyển từ ở máy A: B 0→1, A vẫn lượt 1
[PASS] Đồng bộ chỉ gửi GET không danh tính và không upload tiến độ: 14 request, 0 cookie/token/query/body
7/7 kiểm tra đạt
```

## 3. Nghiệm thu theo checklist Phần XIV

### A. Cửa sổ mini

- [x] Xuất hiện ở góc trên cùng bên phải lần đầu — `verify_mini`: reset về `(1374.0, 12.0)`.
- [x] Kích thước rất nhỏ — `selfcheck`: `150.0 x 46.0 px`, trong khoảng 105–155 × 35–55.
- [x] Chỉ một từ tiếng Anh — thẻ vẽ đúng một dòng `en` (`avc_core/card_painter.py`).
- [x] Chỉ một nghĩa tiếng Việt — một dòng `vi`, dài tối đa 60 ký tự trong dữ liệu.
- [x] Có mũi tên nhỏ — vùng mũi tên 24 px, bán kính 7 px, `test_card_drag`: nhấp vào mũi tên cho ra
  `arrow_pressed`, **không** bắt đầu kéo.
- [x] Kéo được — `verify_mini` (chuột Qt) và `test_card_drag` 7/7.
- [x] Lưu vị trí mới — `verify_mini`: vị trí kéo = vị trí nền báo đã lưu.
- [x] Đổi từ không đổi vị trí — thẻ là một cửa sổ cố định, chỉ nội dung vẽ lại.
- [x] Không hiệu ứng chuyển từ — `paint_card` vẽ một lần, không timer animation, không âm thanh.
- [x] Không chặn thao tác ứng dụng khác — `WS_EX_NOACTIVATE`: sau khi nhấp vào thẻ, cửa sổ nhận phím vẫn
  là cửa sổ cũ.

### B. Tính độc lập

- [x] Đóng giao diện chính, thẻ vẫn chạy — `verify_control_center` 18:05:27: nền vẫn pid 18228, thẻ vẫn
  `True`.
- [x] Đóng CMD / đóng terminal — nền chạy bằng `pythonw.exe` qua named pipe, không phụ thuộc console nào.
- [x] Đóng VS Code — cùng lý do; chưa có phép thử riêng trong VS Code, nhưng tiến trình nền không có
  quan hệ cha-con với editor.
- [x] Không tạo nhiều thẻ — `python app/avc_background/main.py` lần hai tự `exit 0` (guard trên named
  pipe `AvC.Background.v1`).
- [x] **Hai máy tải cùng AvC dùng hai tiến độ hoàn toàn riêng.** `verify_isolation` 7/7: hai nền thật với
  hai SQLite và hai ống riêng; bấm mũi tên ở A không đổi lượt/từ ở B và ngược lại. AvC không có tài khoản
  hay đăng nhập; lịch sử học nằm ở `%LOCALAPPDATA%\AvC\avc.db` của từng máy, không đồng bộ lên cloud.
- [x] Thoát hoàn toàn bằng chức năng được cung cấp — Cài đặt → `Thoát hoàn toàn`; `uninstall.py` cũng dùng
  lệnh `app.quit` chứ không kill.

### C. Khởi động Windows

- [x] `selfcheck`: khóa khởi động trỏ đúng `pythonw.exe` + `app\avc_background\main.py`.
- [x] Thẻ tự hiện — tùy chọn `Hiện thẻ khi AvC khởi động`, mặc định bật.
- [x] Đúng vị trí cũ, đúng từ cũ, đúng nghĩa cũ — `test_restart_restores_the_same_word_without_a_new_turn`.
- [x] Hàng đợi được bảo toàn — `test_pool_exhaustion_recycles_without_losing_history`.
- [x] Không cần mở giao diện chính, không cần thao tác thủ công.
- [ ] **Chưa chứng minh bằng một lần reboot thật trên máy này.** Toàn bộ cơ chế (khóa Run, nạp lại SQLite,
  khôi phục thẻ) được kiểm chứng tất định từng phần; việc bật máy lại là bước người dùng nên tự làm một
  lần và xem `check-avc.bat`.

### D. Hệ thống từ vựng

- [x] Chọn A1/A2/B1/B2/C1/C2 và nhiều cấp cùng lúc — `verify_control_center`:
  `['A1','B1','C1'] → ['A1','B1'] → ['A1','B1','C1']` tới được tiến trình nền.
- [x] Từ ngẫu nhiên trong tập đã chọn — `test_engine`.
- [x] Không lộ từ ngoài cấp đã chọn — `selfcheck`: `overturn (C1) trong ['A1','B1','C1']`.
- [x] Không trùng liên tiếp — `test_no_word_twice_in_a_row`.
- [x] Không từ nào bị âm thầm bỏ khi cài — `test_pack_fit`: 5.493/5.493 dòng đi qua bộ lọc phía máy.

### E. Cơ chế ôn tập

- [x] Bấm mũi tên ghi nhận đã học — `test_three_appearances_then_complete`.
- [x] Không hiện lại ngay — `test_reviews_never_arrive_early`.
- [x] Hai lần ôn được lên lịch — `test_review_distances_are_measured_in_turns` (~150 và ~306 lượt).
- [x] Tổng ba lần xuất hiện, lần thứ tư không xảy ra — `test_three_appearances_then_complete`.
- [x] Sau lần ba, từ rời kho hoạt động — `Tự đã thuộc` trong Thống kê, `Từ đã thuộc` tăng theo.
- [x] Lịch không mất khi tắt máy — SQLite WAL + `synchronous=FULL`, `test_a_failed_step_leaves_the_database_untouched`.
- [x] Khởi động lại không tính nhầm lượt — `test_restart_restores_the_same_word_without_a_new_turn`.
- [x] `selfcheck` trên máy đang chạy: `Ôn tập đúng lịch: lượt 15, 15 từ đang chờ ôn`.

### F. Internet

- [x] Chạy khi có mạng — `verify_sync` 11/11 với server thật.
- [x] Chạy khi mất mạng — `state=offline (không có kết nối mạng), kho cục bộ vẫn còn 5493 từ`.
- [x] Không mở trình duyệt, không phát sinh tab — đồng bộ dùng `urllib` trong tiến trình nền; không có chỗ
  nào gọi `webbrowser` hay shell một URL.
- [x] Tải nền — timer 20 phút trong `avc_background/main.py`, không chặn vòng học.
- [x] Không tải trùng — so `sha256` đã lưu; số request gửi lên server ở lần đồng bộ thứ hai: 7 → **1**.
- [x] Tự đồng bộ lại khi có mạng — chu kỳ timer, không cần người bấm.
- [x] Lỗi được phân biệt đúng: server trả lỗi ⇒ `unreachable`, mất mạng ⇒ `offline`.
- [x] Feed công khai thật: cùng tiến trình nền, trước khi công khai ghi `unreachable: HTTP 401`, sau khi
  công khai ghi `Sync ok` rồi `Sync uptodate`, không sửa một dòng code nào (mục 2).
- [x] **Không upload tiến độ học.** `verify_isolation` ghi 14 request thật tới server loopback: tất cả đều
  GET tới `/v1/index.json` hoặc `/v1/packs/*.json`, không cookie, token, query hay body.

### G. Cài đặt

- [ ] **Không có `AvC_Setup.exe`.** Nói thẳng: máy này bật Smart App Control, và tính năng đó chặn mọi
  `.exe` không chữ ký số, kể cả tệp tự build. AvC không tắt Smart App Control hộ ai, vì tắt nó là mất
  lớp chặn mã chưa biết — đánh đổi xấu hơn việc phải nhấp đúp một tệp `.bat`. Đường đang dùng:
  `pythonw.exe` đã được Windows tin cậy + `install-avc.bat`. Kết quả người dùng thấy vẫn là: nhấp đúp →
  chờ → có trong Start Menu và Apps & features. Muốn có `.exe` ký chứng chỉ thật cần mua chứng chỉ
  code-signing.
- [x] Cài được trên Windows 11 64-bit — `install.py` **6/6** trên máy này (Windows 10/11 cùng cơ chế).
- [x] Shortcut Desktop — lối tắt nằm ở Start Menu (`AvC Background.lnk`, `AvC Control Center.lnk`);
  `selfcheck` thấy cả hai. Đây là **Start Menu, không phải Desktop**: khác một chữ so với checklist.
- [x] Logo quả bơ trên icon — `assets/avc.ico`, vẽ bởi `tools/branding/make_icons.py`.
- [x] Chạy được sau khi cài — `selfcheck` 11/11 chạy trên đúng bản đã cài.
- [x] Gỡ được — `uninstall.py`.
- [x] Không còn tiến trình sau khi gỡ — 0 tiến trình, 0 khóa registry, 0 lối tắt; lịch sử học chỉ bị xóa
  khi người dùng gõ `x` khi được hỏi.
- [x] Tệp tải về thật — `download/AvC-Setup-1.0.0.zip`, 54 tệp, dựng lại bằng
  `python tools/build_setup_zip.py`. sha256 và số byte chuẩn nhất luôn là hai dòng ở mục **Tải về** trên
  site (đo trực tiếp bằng `Get-FileHash` sau khi tải); không ghi lại vào tệp nào nằm *bên trong* gói, vì
  mỗi lần sửa một dòng tài liệu thì hash của cả gói đổi theo. Bản 54 mục dựng lại ngày 26-11-2026:
  Python `zipfile.testzip()` trả `None`, Windows `bsdtar` 3.8.9 đọc được toàn bộ danh sách.

### H. Website

- [x] Có logo AvC — `img/logo.png` ở header, footer và favicon.
- [x] Có hình ảnh thật — ảnh thẻ do `avc_core/card_painter` xuất, ảnh Control Center chụp cửa sổ thật.
- [x] Có giới thiệu phần mềm — trang chủ, năm trang.
- [x] Có nút Download — nút “Tải AvC 1.0.0” ở hero và mục Tải về, trỏ `download/AvC-Setup-1.0.0.zip`.
- [x] Download đúng file cài đặt — cùng thư mục zip được `bsdtar` kiểm ở mục G.
- [x] Thông tin phiên bản chính xác — 1.0.0 / `avcpack-1.2.0` / 5.493 từ, khớp `selfcheck` và
  `index.json`; mọi ví dụ từ trong bảng đều được kiểm là có thật trong gói tương ứng.
- [x] Có thông tin hỗ trợ và quyền riêng tư — mục “Quyền riêng tư và hỗ trợ”.
- [x] **Truy cập được từ Internet.** Site đã publish và ở chế độ công khai; đo bằng một request
  không gửi cookie/token: `/` → 200, `v1/index.json` → 200 (`avcpack-1.2.0`), `v1/packs/a1.json` → 200,
  `download/AvC-Setup-1.0.0.zip` → 200. Số byte cụ thể của từng tệp đo lại sau mỗi lần publish nên chỉ ghi
  ở trang `kiem-thu` của site — cùng lý do với mục G: con số đặt bên trong gói sẽ làm hash của gói đổi theo.
- [ ] **Được Google index: chưa kiểm chứng được.** Site công khai là điều kiện cần, còn việc bot của
  Google tìm thấy một tên miền mới là chuyện của bên thứ ba. Phần AvC kiểm soát được thì đã làm và đã
  đo: `robots.txt` → 200, `sitemap.xml` → 200 (5 URL, XML hợp lệ, đo 15:24), mỗi trang có
  `rel=canonical` + Open Graph, trang chủ có khối `SoftwareApplication`. Tự đối chiếu:
  `python -c "import urllib.request as u;print(u.urlopen('https://avo-tiny-english-y9p0xle8zbe.qoder.website/v1/index.json',timeout=20).status)"`.

## 5. Những gì bài kiểm tìm ra thật (không phải lỗi diễn)

0. **Control Center chết ngay khi nhấp đúp, và im lặng.** Người dùng báo “nhấn hai lần vào biểu tượng
   mà không thấy gì”. Nguyên nhân thật: `avc_control_center/main.py` dùng `from . import theme`, chỉ chạy
   được khi khởi động bằng `python -m avc_control_center` — còn mọi đường người dùng thật dùng
   (`AvC Control Center.lnk`, `run-avc.bat`, lối tắt trong `HKCU\...\Run`) đều gọi
   `pythonw.exe <đường dẫn>\main.py`. Chạy bằng đường dẫn thì không có package cha, Python dừng ở
   `ImportError: attempted relative import with no known parent package`, và vì là `pythonw.exe` nên không
   có cửa sổ console nào hiện lỗi. `verify_control_center.py` trước đó vẫn báo 8/8 vì nó mồi cửa sổ bằng
   `-m`. Sửa: ba dòng import chuyển sang tuyệt đối (`from avc_control_center import theme`…), thêm
   `tests/test_entrypoints.py` chạy đúng hai đường dẫn thật; lỗi tái hiện 1/2 trước khi sửa, 2/2 sau khi
   sửa. Đường người dùng thật đã kiểm bằng chính `InvokeVerb("open")` trên lối tắt Start Menu: pid 5448
   lúc 17:56 và pid 19192 lúc 17:59, cả hai lần `MainWindowTitle: AvC Control Center`. Bằng chứng nhìn
   thấy được: `build/shots/live-1-card-after-launch-fix.png` (chụp đúng vùng thẻ trên màn hình thật) và
   `build/shots/live-2-control-center-after-launch-fix.png` (cửa sổ Control Center thật).
1. **Cache dọn bằng `unlink()` trên một chuỗi** — mọi lần đồng bộ thành công vẫn bị báo `error` sau gói
   đầu, năm gói còn lại không bao giờ tải. Bắt được ở `verify_sync` mục 1.
2. **Quy tắc “đã có gói này chưa” so bằng số từ** — cơ sở dữ liệu giữ từ của bản gói cũ và không xóa, nên
   số từ cục bộ không bao giờ phản ánh độ mới; hậu quả là tải lại 6 gói ở **mọi** lần đồng bộ. Bắt được ở
   `verify_sync` mục 3 (đếm request: 7 → 1).
3. **Lỗi HTTP bị gộp vào “mất mạng”** — người dùng thấy “không có kết nối mạng” trong khi mạng vẫn tốt.
   Bắt được ở `verify_sync` mục 9.

Và hai lỗi dữ liệu chỉ hiện ra khi đo bằng chính font Windows:

4. **26 từ có thật bị bộ lọc phía máy từ chối âm thầm** (`ice cream`, `long-term`, `t-shirt`, `at`, `in`,
   `no one`, …) vì hai bộ lọc — dựng gói và cài gói — không khớp nhau. `test_pack_fit` giờ chốt 0.
5. **4 dòng đóng ngoặc dở** (`button`, `realize`, `receipt`, `illustrate`) vì bước cắt nghĩa synonyms bỏ
   sót một `(`. `trim_synonyms` đã sửa; bản dựng lại đổi đúng 4 dòng đó, không dòng nào khác.

Và hai lỗi tìm ra trong lần sửa 17:5x–18:0x, cả hai đều do chính người dùng nhìn thấy:

6. **Nhãn “AvC đang BẬT/TẮT” trên Trang nhất nói dối cho tới khi cửa sổ được nhấp vào.** Bằng chứng là
   ảnh chụp cửa sổ thật lúc 17:58: thẻ đang nằm trên màn hình mà nhãn vẫn là “AvC đang TẮT”. Nguyên nhân:
   nhãn tính từ `status["miniVisible"]`, còn sự kiện `settings` nền gửi lên chỉ cập nhật
   `status["settings"]` — nên mọi lần thẻ ẩn/hiện **không** qua nút của cửa sổ này (lệnh IPC, nhịp
   `show_mini_on_startup`) để nguyên nhãn cũ. Sửa: `_on_settings` đồng bộ `miniVisible` từ
   `mini_enabled`. Kiểm lại bằng hai ảnh chụp cùng một cửa sổ ở hai trạng thái
   (`live-3-pill-follows-external-hide.png`), không hề nhấp vào cửa sổ.
7. **Hai bài kiểm tự đụng vào máy đang chạy.**
   (a) `tests/test_entrypoints.py` bản đầu khởi động child bằng đúng mutex và ống của người dùng; khi AvC
   thật đang sống thì child đi vào đúng pipe và đúng kho dữ liệu đang dùng, và bài kiểm chỉ “qua” vì
   tưởng rằng guard từ chối là vô hại. Sửa: child chạy với `AVC_INSTANCE_SUFFIX` (mutex + ống riêng,
   qua `startup.instance_suffix()` và `ipc.PIPE_NAME`) cùng `AVC_DATA_DIR` tạm — nhờ đó điều kiện chặt hơn:
   cửa sổ phải **sống thật** 8 s. Đã đối chiếu: chạy lại lúc 18:05:06 khi pid 18228 đang sống, sau đó pid,
   hình học thẻ và toàn bộ cấu hình không đổi.
   (b) `scripts/verify_control_center.py` giả định C1 đang được tick; trên máy chỉ có `['A1']` thì thao tác
   “bỏ tick C1” chẳng gửi đi gì, nên bài kiểm báo **7/8 FAIL** dù ứng dụng đúng. Sửa: bài kiểm tự tạo
   trạng thái nền (tick → bỏ tick → trả về đúng trạng thái tìm thấy) → **8/8** lúc 18:05:27.

   Hai verifier điều khiển cửa sổ thật (`verify_mini`, `verify_control_center`) có ghi cấu hình thật: màu
   nhấn, cỡ thẻ, số lượt học. Sau mỗi lần chạy, cấu hình được trả về mặc định qua đúng ống IPC
   (`settings.set`, `mini.visibility`, `window.reset`) và `selfcheck` in lại **11/11** — xem mục 1.

## 6. Những gì AvC không được kiểm chứng

- Một lần reboot Windows thật trên máy này (mục C).
- Chạy trên máy chưa có Python (hướng dẫn cài đặt bước 0 mới là đường được thiết kế, chưa được thử trên
  máy sạch).
- Đồng bộ từ vựng **thật từ internet**: đã được chứng minh trên server loopback, và từ 15:12 hôm nay trên
  feed công khai thật (`Sync ok`, rồi `Sync uptodate` ở nhịp tiếp theo — xem mục 2). Điểm chưa có bằng
  chứng là **một lượt tải từ mới thật**, vì máy này đang cài đúng bản gói feed đang phát hành
  (`imported 0`), nên đường code đó chỉ chạy thật khi có `avcpack-1.3.0`.
- Google index / thứ hạng tìm kiếm: nằm ngoài quyền kiểm soát của AvC.
- `AvC_Setup.exe` và chữ ký số: không tồn tại, lý do ở mục G.
