# AvC – Tiny English Learning

Thẻ từ tiếng Anh siêu nhỏ luôn nổi trên màn hình Windows 10/11. Một từ, một nghĩa tiếng Việt,
một mũi tên `›`. Học một lần, ôn lại đúng hai lần, rồi từ đó rời vòng học.

- Phiên bản chương trình: **1.0.0**
- Phiên bản gói từ vựng: **avcpack-1.2.0** (5.493 từ trong gói, cài vào máy đúng 5.493 từ — 0 từ bị lọc bỏ)
- Chỉ chạy trên Windows. Không cần quyền quản trị, không mở cổng mạng, không có thiết bị nào khác
  kết nối vào máy.

Bốn tài liệu đi kèm nằm trong `docs/`:

| Tệp | Dùng khi |
|---|---|
| `docs/HUONG-DAN-CAI-DAT.md` | Cài lần đầu, cài lại, hoặc gỡ |
| `docs/HUONG-DAN-SU-DUNG.md` | Biết cách học sau khi cài xong |
| `docs/KIEM-THU.md` | Muốn xem cái gì đã được kiểm chứng, bằng lệnh nào |
| `docs/HUONG-DAN-CAP-NHAT.md` | Muốn lấy mã mới nhất và cập nhật máy đang cài |
| `docs/HUONG-DAN-PHAT-HANH.md` | Muốn tạo bản phát hành, dựng lại kho từ, publish website |

## Tải nhanh từ GitHub

```
git clone https://github.com/levanhoang2k12-pixel/AvC.git
cd AvC
python -m pip install -r requirements.txt
run-avc.bat
```

Không có bản thử giới hạn, không đăng ký tài khoản, không gửi dữ liệu học lên mạng.

## 1. Chạy ngay từ thư mục này (không cài)

```
run-avc.bat
```

Bat tự đi tìm `pythonw.exe` (Python 3.13+), bật tiến trình nền và mở thẻ từ. Không có cửa sổ
nào khác — thẻ từ chính là giao diện. Muốn mở bảng điều khiển:

```
"C:\Users\<bạn>\AppData\Local\Python\pythoncore-3.15-64\pythonw.exe" app\avc_control_center\main.py
```

Yêu cầu duy nhất: `pip install -r requirements.txt` (PySide6).

## 2. Hai tiến trình, tách rời nhau theo thiết kế

| Tiến trình | Tệp | Sống ra sao |
|---|---|---|
| **AvC Background** | `app/avc_background/main.py` | Sở hữu thẻ từ, cơ sở dữ liệu, hàng đợi ôn tập, bộ đồng bộ. Chạy không có cửa sổ (`pythonw.exe`), một instance duy nhất. |
| **AvC Control Center** | `app/avc_control_center/main.py` | Chỉ là cửa sổ cấu hình + thống kê. Đóng nó bằng nút X **không** làm dừng việc học. |

Chúng nói chuyện qua một **named pipe** `\\.\pipe\AvC.Background.v1`, mỗi lệnh một dòng JSON, chỉ
người dùng hiện tại mở được. Ống dùng I/O chồng lấn (overlapped) với `CancelIoEx`, nên một subscriber
đang chờ đọc không bao giờ làm chết lệnh ghi của cửa sổ cấu hình — đây là lỗi từng xảy ra và giờ có
bài kiểm tra riêng (`tests/test_ipc.py`).

Cửa sổ Control Center không bao giờ chạm vào SQLite. Mọi thay đổi đi qua nền, nền là nơi duy nhất ghi.

## 3. Cấu trúc thư mục nguồn

```
app/
  avc_core/          phần lõi, không có cửa sổ: db, engine, packs, sync, ipc, placement,
                     card_painter (bộ vẽ thẻ dùng chung cho thẻ thật, ô xem thử và ảnh website)
  avc_background/    main.py (vòng lặp, pipe server, đồng bộ) + mini.py (cửa sổ thẻ)
  avc_control_center/ main.py + pages.py + theme.py (năm trang: Trang nhất, Trình độ,
                     Thẻ từ, Thống kê, Cài đặt)
data/packs/          sáu gói từ vựng avcpack-1.2.0 (a1..c2.json) — cài offline, không tải gì
data/LICENSES.md     nguồn gốc + giấy phép của từng từ (bản web: website/dist/du-lieu.html)
data/raw/            nguồn thô để dựng lại gói từ; không bắt buộc cho bản chạy
tools/lexicon/       build_packs.py: dựng data/packs từ nguồn thô
tools/setup/         install.py, uninstall.py (bộ cài và bộ gỡ thật)
tools/               check_website.py, sweep_text.py, publish_feed.py, build_setup_zip.py, branding/
scripts/             avcprobe.py (điều khiển chuột/cửa sổ), verify_mini.py,
                     verify_control_center.py, verify_sync.py, verify_isolation.py, selfcheck.py
tests/               test_engine.py, test_ipc.py, test_card_drag.py, test_pack_fit.py,
                     test_entrypoints.py
assets/              logo AvC bo góc, avc.ico, các kích thước icon
docs/                bốn tài liệu + hướng dẫn phát hành
```

Dữ liệu học **không** nằm cạnh chương trình:

- `C:\Users\<bạn>\AppData\Local\AvC\avc.db` — SQLite (WAL, `synchronous=FULL`), một giao dịch cho mỗi
  lần bấm mũi tên.
- `C:\Users\<bạn>\AppData\Local\AvC\logs\avc.log` — log vòng đời, mỗi sự kiện một dòng, chỉ lớn lên
  vài KB mỗi ngày và không tự xoay tệp.
- `C:\Users\<bạn>\AppData\Local\AvC\sync\` — cache tải dở, xoá khi dùng xong.

Cài đặt thì nằm ở `C:\Users\<bạn>\AppData\Local\Programs\AvC`, registry chỉ ở
`HKEY_CURRENT_USER` (khóa `Run` cho tự khởi động, khóa `Uninstall\AvC` cho Apps & features).

## 4. Ba quyết định đáng biết trước khi sửa code

**a. Ôn tập tính bằng lượt từ, không tính bằng giờ.** Một từ hiện ra lần đầu, được hẹn lại sau
~150 lượt thẻ (±25) và một lần nữa ở ~306 lượt (±40), để cả một lô từ không cùng rơi vào một màn
hình. Bấm mũi tên lần thứ ba thì từ rời vòng
học. Toàn bộ bộ máy nằm trong `app/avc_core/engine.py` và chỉ dùng số lượt, nên học 20 từ hay 2.000 từ
một ngày thì nhịp ôn vẫn ra đúng ý.

**b. Khôi phục không được tính là đã học.** Khi thẻ hiện lại sau khi khởi động máy, không có lượt nào
được đếm và không từ nào bị tính thêm lần xuất hiện (`test_restart_restores_the_same_word_without_a_new_turn`).

**c. Thẻ không bao giờ to thêm.** `card_painter` giữ khung 105–155 × 35–55 px và *giảm cỡ chữ* với từ
dài, cắt cả nghĩa thừa với nghĩa dài. Cùng một hàm vẽ đó được dùng cho ô xem thử trong Control Center
và cho ảnh trên website, nên ảnh quảng cáo không thể lệch khỏi phần mềm.

## 5. Vì sao không có `AvC_Setup.exe`

Máy phát triển bật **Smart App Control**, tính năng này chặn mọi `.exe` chưa ký số — kể cả tệp vừa tự
build. Tắt nó để đổi lấy một file cài đặt là đánh đổi sai lầm. Bộ cài của AvC vì vậy chạy bằng
`pythonw.exe` (tệp đã được Windows tin cậy): bạn nhấp đúp `install-avc.bat`, và AvC vẫn có đầy đủ
shortcut Start Menu, mục trong Apps & features, khóa tự khởi động và bộ gỡ.

## 6. Kiểm tra nhanh trước khi báo lỗi

```
check-avc.bat
```

In ra 11 dòng tự kiểm (nền sống, thẻ hiện, đủ từ, đúng giới hạn kích thước, không cổng mạng, khóa
khởi động, lối tắt, Apps & features, log…). Nếu một dòng báo X, hãy chạy tiếp bài kiểm tương ứng ở
`docs/KIEM-THU.md` thay vì đoán.
