# Cài AvC – từng bước một

Áp dụng cho Windows 10 và Windows 11, 64-bit. Không cần quyền quản trị (Administrator).

## 0. Kiểm tra trước: đã có Python chưa

Nhấn `Windows` + `R`, gõ `cmd`, Enter, rồi gõ:

```
py -3 --version
```

- Nếu thấy `Python 3.13.x` trở lên → sang bước 1.
- Nếu báo `'py' is not recognized...` → mở `https://www.python.org/downloads/`, tải bản mới nhất,
  chạy tệp vừa tải, ở màn hình đầu tiên **tích “Use admin privileges when installing py.exe”** rồi
  bấm **Install Now** (mặc định cài cho riêng bạn là đủ). Cài xong mở lại `cmd` và kiểm tra lần nữa.
- Máy này hiện đang có `C:\Users\trung\AppData\Local\Python\pythoncore-3.15-64\pythonw.exe`.

Cần thêm một thư viện duy nhất (Qt cho Python). Trong `cmd`:

```
py -3 -m pip install -r "%LOCALAPPDATA%\Programs\AvC\requirements.txt"
```

Nếu chưa cài gì, chỉ cần `py -3 -m pip install PySide6==6.12.0`.

## 1. Cài đặt

Vào thư mục nguồn của AvC (máy này: `C:\Users\trung\Documents\Qoder\2026-11-20\f92df9a9\avc`),
**nhấp đúp vào tệp `install-avc.bat`**. Cửa sổ dòng lệnh sẽ hiện ra và tự chạy năm bước:

```
[1/5] Dừng thẻ từ đang chạy (nếu có)
[2/5] Chép tệp chương trình          → C:\Users\<bạn>\AppData\Local\Programs\AvC
[3/5] Tạo lối tắt                    → Start Menu
[4/5] Đăng ký khởi động cùng Windows → HKEY_CURRENT_USER\...\Run
[5/5] Ghi vào Apps & features
```

Rồi tự kiểm tra lại và in 6 dòng `[OK ]`. Dòng cuối là:

```
Cài đặt hoàn tất.
```

Nếu một dòng in `X` thay vì `[OK ]`, hãy đọc dòng mô tả ngay dưới nó — thường là thiếu PySide6
(bước 0) hoặc Python quá cũ. Bộ cài không tự đổi gì trong Windows ngoài ba mục nó liệt kê, và không
cần quyền quản trị.

Nếu Windows hiện hộp “Windows protected your PC” (SmartScreen): bấm **More info** → **Run anyway**.
Tệp `.bat` chỉ gọi `pythonw.exe` đã được Windows tin cậy; nó không chứa mã tải từ internet.

## 2. Mở AvC Control Center

Ba cách, chọn một:

1. Nhấn `Windows`, gõ `AvC Control Center`, Enter.
2. Chạy `run-avc.bat` trong thư mục nguồn (cách này chỉ bật thẻ từ, không mở bảng điều khiển).
3. Nhấn `Windows` + `R`, dán đúng dòng này rồi Enter (dùng khi lối tắt Start Menu không thấy đâu):

```
%LOCALAPPDATA%\Python\pythoncore-3.15-64\pythonw.exe %LOCALAPPDATA%\Programs\AvC\app\avc_control_center\main.py
```

Đừng nhấp đúp thẳng vào `main.py`: trên máy này phần mở rộng `.py` **không có mục liên kết nào**
(`assoc .py` báo “File association not found”), nên Windows không biết chạy bằng gì và cũng không hiện
lỗi. Tương tự, `logo.png` và `avc.ico` là ảnh — mở lên chỉ thấy hình quả bơ, không phải là AvC chạy.

Cách 1 và cách 3 đã kiểm trên máy này lúc 17:56 và 17:59: đúng `pythonw.exe` + đúng đường dẫn
`avc_control_center\main.py` tạo tiến trình mới (pid 5448, rồi 19192) với cửa sổ mang tiêu đề
`AvC Control Center`. Hai cách đó là một lời gọi — hộp `Run` cũng chỉ làm đúng việc mà lối tắt làm.

Trên màn hình sẽ xuất hiện **thẻ từ** ở góc trên bên phải. Toàn bộ việc học diễn ra trên thẻ đó.

## 3. Xác nhận AvC thật sự chạy

Trong thư mục nguồn, nhấp đúp `check-avc.bat`. Phải thấy 11 dòng `[OK]`, ví dụ:

```
[OK] AvC chạy nền đang sống: ống đặt tên AvC.Background.v1
[OK] Thẻ từ đang hiện trên màn hình: overturn – Đổ, đổ nhào
[OK] Kho từ vựng đã cài đủ: 5495 từ: A1 814, A2 712, B1 604, B2 1120, C1 1655, C2 590
[OK] AvC không mở cổng mạng nào: tiến trình nền không sở hữu cổng nghe nào
11/11 mục đạt – AvC sẵn sàng dùng
```

Dòng “5495 từ” là bình thường: gói hiện tại có 5.493 từ, máy này giữ thêm hai từ (`beer`, `pond`) còn
sót từ một bản gói thử trước, vì AvC không xóa dữ liệu học khi một từ rời khỏi gói. Một máy cài mới
hoàn toàn sẽ in 5493.

## 4. Sau khi cài, AvC nằm ở đâu

| Thứ | Đường dẫn |
|---|---|
| Chương trình | `C:\Users\<bạn>\AppData\Local\Programs\AvC` |
| Dữ liệu học (SQLite) | `C:\Users\<bạn>\AppData\Local\AvC\avc.db` |
| Log | `C:\Users\<bạn>\AppData\Local\AvC\logs\avc.log` |
| Cache tải từ vựng | `C:\Users\<bạn>\AppData\Local\AvC\sync` |
| Lối tắt | Start Menu → thư mục `AvC` (hai tệp: `AvC Background`, `AvC Control Center`) |
| Self-check | `C:\Users\<bạn>\AppData\Local\Programs\AvC` + chạy `check-avc.bat` ở thư mục nguồn |

Xóa thư mục `Programs\AvC` sẽ làm AvC mất chức năng. Xóa `AppData\Local\AvC` sẽ **xóa toàn bộ lịch sử
học**. Muốn sao lưu, chỉ cần tắt AvC (Control Center → Cài đặt → Thoát hoàn toàn) rồi trở tệp
`avc.db` sang nơi khác.

## 5. Gỡ cài đặt

Cách 1 (khuyên dùng): nhấp đúp `uninstall-avc.bat` trong thư mục nguồn. Nó sẽ:

1. Dừng tiến trình nền một cách lịch sự (không kill thô).
2. Xóa khóa khởi động cùng Windows, mục Apps & features, hai lối tắt Start Menu.
3. Xóa thư mục `Programs\AvC`.
4. **Hỏi bạn** về lịch sử học:

```
Gõ x rồi Enter để xóa, chỉ Enter để giữ lại: _
```

Chỉ Enter → dữ liệu học nằm lại `AppData\Local\AvC` để lần cài sau học tiếp. Gõ `x` → xóa hẳn.

Cách 2: `Settings → Apps → Installed apps → AvC – Tiny English Learning → Uninstall`.

Gỡ xong, kiểm tra bằng mắt: không còn cửa sổ/pythonw nào tên AvC, không còn `Programs\AvC`, không còn
lối tắt trong Start Menu. Bộ gỡ tự in ba dòng xác nhận cuối cùng.

## 6. Cài lại / nâng cấp

Chạy lại `install-avc.bat`. Nó dừng bản cũ, chép tệp mới, và **không đụng vào** `AppData\Local\AvC`,
nên toàn bộ tiến độ học và cấu hình còn nguyên. Xem thêm `docs/HUONG-DAN-CAP-NHAT.md`.
