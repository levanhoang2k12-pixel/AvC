# Cập nhật AvC

Có hai thứ có thể cập nhật, và chúng đi hai đường khác nhau.

| Thứ | Đường cập nhật | Mất tiến độ học không |
|---|---|---|
| Chương trình (mã Python, biểu tượng, lối tắt) | Chạy lại `install-avc.bat` | Không |
| Kho từ vựng | AvC tự đồng bộ, hoặc bấm `Đồng bộ từ vựng ngay` | Không |

## 1. Cập nhật chương trình

1. Mở Control Center → Cài đặt → `Thoát hoàn toàn`.
2. Vào thư mục nguồn (`C:\Users\trung\Documents\Qoder\2026-11-20\f92df9a9\avc`), nhấp đúp
   `install-avc.bat`.
3. Chờ in xong 6 dòng `[OK ]` rồi `Cài đặt hoàn tất.`
4. Mở lại `AvC Control Center` từ Start Menu.

Bộ cài chỉ thay nội dung `C:\Users\<bạn>\AppData\Local\Programs\AvC`. Nó **không** đụng tới
`C:\Users\<bạn>\AppData\Local\AvC` — tức `avc.db`, lịch sử học, vị trí thẻ, màu sắc, trình độ đã chọn
đều giữ nguyên.

Nếu trước đó bạn bỏ tích vài trình độ hoặc kéo thẻ sang góc khác, sau khi cập nhật vẫn y như vậy.

## 2. Cập nhật kho từ vựng tự động

Tiến trình nền kiểm tra kho từ mỗi **20 phút** một lần, bằng một request HTTP đi ra ngoài tới:

```
https://avo-tiny-english-y9p0xle8zbe.qoder.website/v1/index.json
```

Cách hoạt động, theo đúng thứ tự:

1. Hỏi danh mục kèm `If-None-Match`. Danh mục không đổi → server trả `304`, AvC kết luận
   `uptodate` và **không tải gì thêm**.
2. Danh mục đổi → với từng gói, so `sha256` khai trong danh mục với hash đã lưu của lần tải trước.
   Khớp nghĩa là đã có đúng gói đó → bỏ qua.
3. Gói nào lạ thì tải về `AppData\Local\AvC\sync\`. Trần dung lượng: **6 MB cho mỗi gói**,
   **24 MB cho mỗi lần chạy**. Vượt trần là từ chối trước khi ghi đĩa.
4. Kiểm `sha256` của tệp vừa tải. Không khớp → bỏ tệp, ghi log, sang gói khác.
5. Nạp vào SQLite theo từng giao dịch.

Kết quả ghi vào log và hiển thị ở Cài đặt, dưới dạng một trong bốn trạng thái:

| Trạng thái | Nghĩa |
|---|---|
| `ok` | Có gói mới, đã tải và nạp xong |
| `uptodate` | Danh mục không đổi, không tải gì |
| `offline` | Không có mạng, lần sau thử lại |
| `unreachable` | Có mạng nhưng server trả lỗi (404/401…) — phân biệt rõ với `offline` |

### Tóm lại về chi phí

Một máy đã cập nhật rồi, trong một ngày không có dữ liệu mới, sẽ gửi **một request danh mục mỗi 20
phút** và không tải byte nào. Đó là con số đã đo bằng `scripts/verify_sync.py` (đếm request thật gửi
lên server: 7 → 1 sau khi sửa lỗi so sánh số từ).

## 3. Bấm đồng bộ thủ công

Control Center → **Cài đặt** → `Đồng bộ từ vựng ngay`. hữu ích khi vừa có gói mới và bạn không muốn
chờ tới chu kỳ 20 phút. Trong lúc đang chạy, nút báo `busy` và không cho bấm chồng.

Nếu bạn tắt `Tự tải từ vựng mới khi có mạng`, AvC chỉ đồng bộ khi bạn bấm nút này.

## 4. Điều gì xảy ra với từ đã học khi kho đổi

Đây là điểm cần hiểu rõ, vì nó giải thích vì sao một máy có thể báo số từ khác số từ trong gói:

- AvC **không bao giờ xóa** một từ khỏi cơ sở dữ liệu chỉ vì từ đó không còn trong gói mới. Lịch sử ôn
  của nó vẫn còn, và nó vẫn có thể hiện lại nếu sau này từ đó quay lại gói.
- Khi nhà phát hành tăng `PACK_VERSION` (trong `app/avc_core/paths.py`), bản nạp lại được kích hoạt cho
  toàn bộ gói, và nghĩa của những từ đã đổi được cập nhật **theo đúng id cũ** — nghĩa là tiến độ học
  (`lượt đã học`, `đã thuộc`, lịch hẹn ôn) không bị reset.
- Vì vậy `selfcheck` trên máy đang dùng có thể in ví dụ 5495 từ trong khi gói hiện tại có 5.493 từ.

## 5. Tự dựng lại kho từ từ nguồn thô

Chạy trong thư mục nguồn (cần Python 3.13+; không cần mạng vì bốn nguồn thô nằm trong `data/raw/`):

```
python tools/lexicon/build_packs.py    # dựng data/packs/*.json + build/vocab-qc.json
python tools/lexicon/qc_fit.py         # build/fit-cut.tsv: dòng nào thẻ còn cắt ở từng cỡ
python tests/test_pack_fit.py          # 5.493 dòng phải cài hết và hiện hết ở cỡ mặc định
python tools/publish_feed.py           # website/dist/v1/index.json + sha256 của đúng tệp đã copy
```

Muốn bản dựng mới thật sự tới máy người dùng, sau bước trên:

1. Tăng `PACK_VERSION` trong `app/avc_core/paths.py` (ví dụ `avcpack-1.2.0` → `avcpack-1.2.1`).
2. Chạy lại `tools/publish_feed.py` để `index.json` mang phiên bản mới.
3. Cập nhật website (xem `docs/HUONG-DAN-PHAT-HANH.md`).

Không tăng `PACK_VERSION` thì máy đang cài vẫn nạp các gói mới, nhưng phần so sánh theo phiên bản gói
sẽ coi là cùng bản và bỏ qua bước cập nhật nghĩa.

## 6. Lùi về bản cũ

- Chương trình: chạy `install-avc.bat` từ thư mục nguồn của bản cũ. `avc.db` không bị chạm.
- Từ vựng: không có nút "lùi" trong ứng dụng, vì AvC không xóa dữ liệu. Cách an toàn là copy `avc.db`
  đã sao lưu trước đó (xem hướng dẫn sử dụng, mục 8) và chạy lại bản gói cũ:

```
cp build/packs-final/a1.json data/packs/   # ví dụ: lấy lại bản đã phát hành gần nhất
```

Các bản dựng snapshot nằm trong `build/packs-before/`, `build/packs-1.3/`, `build/packs-1.4/`,
`build/packs-final/`.

## 7. Kiểm tra sau khi cập nhật

Nhấp đúp `check-avc.bat`. Phải thấy 11 dòng `[OK]`. Riêng dòng kho từ phải in số từ của bản gói mới,
ví dụ bản `avcpack-1.2.0`:

```
[OK] Kho từ vựng đã cài đủ: 5493 từ: A1 813, A2 712, B1 604, B2 1120, C1 1654, C2 590
```

Máy đã dùng từ lâu có thể in cao hơn một hai từ do dữ liệu cũ còn giữ lại — xem mục 4.
