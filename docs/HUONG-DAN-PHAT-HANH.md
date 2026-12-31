# Phát hành AvC

Tài liệu này dành cho người tạo bản phát hành: dựng lại kho từ, đóng gói bộ cài, cập nhật website và
publish feed đồng bộ. Tất cả chạy trên Windows, không cần quyền quản trị.

Thư mục nguồn trong tài liệu này là `C:\Users\trung\Documents\Qoder\2026-11-20\f92df9a9\avc`.

## 0. Chuẩn bị

```
py -3 --version          # cần 3.13 trở lên (máy này: 3.15.0)
py -3 -m pip install -r requirements.txt
```

Bốn nguồn thô phải có sẵn (không tải từ mạng khi dựng gói):

```
data/raw/oxford_3000.json     1.367.730 byte
data/raw/oxford_5000.json     2.190.147 byte
data/raw/octanove-c1c2.csv      46.462 byte
data/raw/vi-extract.jsonl.gz 34.424.532 byte   (425.353 dòng)
```

## 1. Dựng lại kho từ

```
python tools/lexicon/build_packs.py
```

Đầu ra:

- `data/packs/a1.json … c2.json` — sáu gói; mỗi gói có `format`, `level`, `source`, `license`,
  `attribution`, `built_at`, `words`, và mỗi từ đúng ba trường `en`, `vi`, `pos`.
- `build/vocab-qc.json` — số dòng đầu vào, số từ giữ lại/bỏ, cách chọn nghĩa từng từ.
- `build/vocab-suspect.tsv` — 13 dòng còn nghi ngờ, để người sau xem tiếp.

Bản `avcpack-1.2.0` hiện tại: **5.493 từ** (A1 813, A2 712, B1 604, B2 1.120, C1 1.654, C2 590).

Nghĩa viết tay nằm trong hai tệp được `build_packs.py` nạp theo thứ tự:

```
tools/lexicon/overrides.json         970 mục  (nghĩa sửa cho đúng)
tools/lexicon/overrides-short.json    33 mục  (nghĩa viết lại cho ngắn)
```

Mỗi mục ghi nhãn `curated`, độ tin cậy 9.9, để không bao giờ lẫn với dữ liệu tự động.

## 2. Kiểm tra chất lượng trước khi đóng gói

```
python tools/lexicon/qc_fit.py      # build/fit-cut.tsv: dòng nào thẻ còn cắt ở từng cỡ
python tests/test_pack_fit.py       # 7/7: cài hết 5.493 dòng, hiện hết ở cỡ mặc định
```

`test_pack_fit.py` phải chạy với `QT_QPA_PLATFORM=windows` (nó đo chữ bằng font Windows thật; nền
`offscreen` cho số đo sai hoàn toàn). Bài này chốt ba điều:

- không dòng nào bị bộ lọc phía máy từ chối,
- không dòng nào bị cắt ở thẻ 150 × 46 và 155 × 55,
- cỡ nhỏ nhất 105 × 35 nằm trong ngân sách ≤ 40 từ / ≤ 300 nghĩa bị rút gọn.

Kết quả bản hiện tại: **0 / 0** ở hai cỡ lớn, **36 / 263** ở cỡ nhỏ nhất.

## 3. Bump phiên bản (chỉ khi dữ liệu thật sự đổi)

```
app/avc_core/paths.py     PACK_VERSION = "avcpack-1.2.0"
website/dist/*.html       hai chỗ footer + các bảng số liệu
```

Tăng `PACK_VERSION` làm mọi máy đang cài nạp lại toàn bộ gói theo id cũ (giữ tiến độ học, cập nhật
nghĩa). Nếu chỉ sửa nghĩa vài từ mà không tăng phiên bản, đồng bộ vẫn nạp vì so bằng `sha256`, nhưng
đừng trông đợi cơ chế theo phiên bản làm việc hộ.

## 4. Phát hành feed từ vựng

```
python tools/publish_feed.py
```

Tệp này copy `data/packs/*.json` → `website/dist/v1/packs/`, rồi tính `sha256` và số byte **trên đúng
tệp đã copy** (không tính trên tệp nguồn, để không có đường nào cho lệch bản). Nó viết
`website/dist/v1/index.json`:

```
format, pack_version, updated, license, attribution, total_words,
packs[] = { level, url, bytes, words, sha256 }
```

Kiểm tra nhanh tính tự nhất quán:

```
python -c "import json,hashlib,pathlib; idx=json.loads(pathlib.Path('website/dist/v1/index.json').read_text(encoding='utf-8')); print(all(hashlib.sha256((pathlib.Path('website/dist/v1')/p['url']).read_bytes()).hexdigest()==p['sha256'] for p in idx['packs']), idx['total_words']==sum(p['words'] for p in idx['packs']))"
```

Hai giá trị phải là `True True`.

## 5. Ảnh chụp màn hình cho website

Không có script "chụp ảnh quảng cáo" riêng. Ảnh trên website lấy từ **chính hai script nghiệm thu**,
mỗi lần chạy nghiệm thu là một lần tái tạo ảnh:

```
python scripts/verify_mini.py              → build/shots/mini-01-live-word.png … mini-03-long-word.png
python scripts/verify_control_center.py    → build/shots/cc-1-HomePage.png … cc-6-settings.png
```

Ảnh thẻ từ (`website/dist/img/hero-card.png`, `card.png`, `card-long.png`) vẽ bằng
`avc_core/card_painter` — cùng bộ vẽ mà thẻ thật dùng — nên không có khoảng cách giữa "ảnh trong
website" và "thứ hiện trên màn hình". Ảnh Control Center là pixel thật của cửa sổ thật, chụp ở
1920 × 1080, tỷ lệ 125% (DPR 1,25).

Quy trình cập nhật ảnh: chạy hai script trên, mở `build/shots/`, chép tệp vừa ý sang
`website/dist/img/` với tên tương ứng, rồi chạy `tools/check_website.py` để bảo đảm không liên kết nào
trỏ vào tệp đã bị xóa.

## 6. Kiểm tra website

```
python tools/check_website.py   # liên kết nội bộ, số trang, kích thước tệp
python tools/sweep_text.py      # dấu câu / mã hóa tiếng Việt trong tệp văn bản
```

`check_website.py` hiện báo: `5 trang · 61 liên kết nội bộ đã soi → PASS`. Tổng dung lượng thay đổi
theo đúng gói cài đang nằm trong thư mục tải về nên không chốt một con số cố định trong tài liệu này.

## 7. Chạy lại toàn bộ nghiệm thu

```
python tests/test_engine.py                 # 9/9
python tests/test_ipc.py                    # 20 vòng pipe
python tests/test_card_drag.py              # 7/7
python tests/test_pack_fit.py               # 7/7
python tests/test_entrypoints.py            # 2/2, hai cửa sổ khởi động bằng đường dẫn
python scripts/verify_mini.py               # 11 mục, thẻ thật
python scripts/verify_sync.py               # 11/11, HTTP server thật trên loopback
python scripts/verify_isolation.py          # 7/7, hai nền thật, hai SQLite, GET không danh tính
python scripts/verify_control_center.py     # 8/8
python scripts/selfcheck.py                 # 11/11 trên máy đang cài
python tools/setup/install.py               # 6/6 kiểm tra cài đặt
```

`tests/test_entrypoints.py`, `verify_sync.py` và `verify_isolation.py` chạy cách ly
(`AVC_DATA_DIR` tạm, `AVC_INSTANCE_SUFFIX` cho mutex + ống đặt tên) nên không đụng tới AvC đang chạy của
người dùng. `verify_isolation.py` mở đồng thời hai tiến trình nền thật, đọc SQLite của từng máy và ghi lại
mọi request tới một HTTP server loopback; nó chốt rằng lượt học không nhảy qua máy và đồng bộ chỉ dùng
GET không cookie/token/query/body.
Ngược lại, `verify_mini.py` và `verify_control_center.py` **điều khiển đúng cửa sổ thật đang bật**: chúng
đổi màu nhấn, cỡ thẻ, trình độ và số lượt học trên máy đang cài. Chạy xong phải trả cấu hình về mặc định
qua ống IPC rồi mới được ghi kết quả:

```
python scripts/avcprobe.py call settings.set '{"levels": ["A1"], "mini_enabled": true, "background_color": "#FCF7E8", "foreground": "#23402B", "accent_color": "#7FA65B", "opacity": 1.0, "font_scale": 1.0, "width": 150, "height": 46}'
python scripts/avcprobe.py call mini.visibility '{"visible": true}'
python scripts/avcprobe.py call window.reset '{}'
```

Không được báo "xong" dựa trên kết quả cũ. Mỗi lần phát hành phải chạy lại và ghi thời gian in ra.

## 8. Đóng gói bộ cài

```
python tools/setup/install.py      # cài vào %LOCALAPPDATA%\Programs\AvC
python tools/setup/uninstall.py    # gỡ, có hỏi trước về lịch sử học
```

Bốn tệp `.bat` ở thư mục nguồn là lối tắt một cú nhấp cho người dùng:
`install-avc.bat`, `uninstall-avc.bat`, `run-avc.bat`, `check-avc.bat`. Chúng gọi `pythonw.exe` đã
được Windows tin cậy và **không** chứa mã tải từ internet.

### Về `AvC_Setup.exe` và Smart App Control

Máy người dùng bật Smart App Control (mặc định trên Windows 11 mới) sẽ **chối chạy một `.exe` chưa ký
được**. Đây là giới hạn của nền tảng, không phải lỗi đóng gói. AvC không tắt Smart App Control và không
khuyên người dùng tắt nó — tắt thì mất luôn lớp chắn chống mã độc chưa biết, chỉ để đổi lấy một tệp
`.exe`. Con đường đang dùng: `pythonw.exe` tin cậy + tệp `.bat` ASCII/CRLF + `.lnk`, không cần quyền
quản trị, không cài gì vào `Program Files`, ghi registry đúng `HKEY_CURRENT_USER`.

Muốn có `.exe` ký chứng chỉ thật thì cần mua code-signing certificate và hạ tầng ký — đó là quyết định
chi phí của người phát hành, nằm ngoài phạm vi bản này.

## 9. Publish website (nguồn đồng bộ)

Website được publish qua Qoder Sites. Đường dẫn feed mà ứng dụng tin là:

```
https://avo-tiny-english-y9p0xle8zbe.qoder.website/v1/index.json
```

Hai điều kiện để đồng bộ thật sự chạy được trên máy người dùng:

1. `v1/index.json` và `v1/packs/*.json` phải nằm trên site đã publish.
2. Site phải **công khai** (ai cũng đọc được). Khi site còn ở chế độ riêng tư, ứng dụng ghi
   `unreachable: HTTP 401` — hành vi đúng (phân biệt lỗi server với mất mạng), nhưng đồng bộ không tải
   được gì. Đổi chế độ công khai là quyết định của chủ site và cần được cho phép rõ ràng.

Sau khi publish, kiểm chứng bằng đúng đường dẫn ứng dụng dùng:

```
curl -I https://avo-tiny-english-y9p0xle8zbe.qoder.website/v1/index.json
curl  https://avo-tiny-english-y9p0xle8zbe.qoder.website/v1/index.json | python -m json.tool
```

Trạng thái hiện tại của bản 1.0.0: cả hai điều kiện đều đã đạt — site đã publish và đang công khai
(đo lúc 15:11: `index.json` → HTTP 200, `packs/a1.json` → 200, `AvC-Setup-1.0.0.zip` → 200), và tiến
trình nền đang sống chuyển từ `unreachable: HTTP 401` sang `Sync ok` mà không sửa dòng code nào.

### 9.1 Những thứ dành cho con bot tìm kiếm

`website/dist` có thêm ba thứ không liên quan tới đồng bộ nhưng thuộc về việc được tìm thấy:

| Tệp / thẻ | Nội dung |
|---|---|
| `robots.txt` | `User-agent: * / Allow: /` + đường dẫn sitemap |
| `sitemap.xml` | năm URL, mỗi URL một `<lastmod>` |
| Mỗi trang | `<link rel="canonical">` + `og:*` + `twitter:card` |
| `index.html` | một khối JSON-LD `SoftwareApplication` (bản 1.0.0, Windows 10/11, giá 0) |

**Mỗi lần phát hành phải sửa `<lastmod>` trong `sitemap.xml`** thành ngày dựng, nếu không con bot có lý
do bỏ qua trang đã đổi. Kiểm trước khi bấm publish:

```
python tools/check_website.py
curl -s https://avo-tiny-english-y9p0xle8zbe.qoder.website/robots.txt
curl -s https://avo-tiny-english-y9p0xle8zbe.qoder.website/sitemap.xml | python -c "import sys,xml.etree.ElementTree as E;print(len(E.fromstring(sys.stdin.read().encode())))"
```

Ba dòng đó chứng minh **được phép bò và đã được thông báo**, không chứng minh Google đã index. Muốn biết
thật thì vào `https://search.google.com/search-console/` với tài khoản sở hữu tên miền và xem trạng thái
index — đó là việc của người phát hành, AvC không tự làm được.

## 10. Checklist trước khi bấm phát hành

- [ ] `build_packs.py` chạy sạch, `vocab-qc.json` khớp số liệu sẽ công bố.
- [ ] `test_pack_fit.py` 7/7, 0 từ bị cắt ở cỡ mặc định.
- [ ] `publish_feed.py` chạy sau cùng, `True True` khi đối chiếu sha256.
- [ ] `PACK_VERSION`, README, website và footer cùng một phiên bản.
- [ ] Mười lệnh nghiệm thu ở mục 7 chạy lại trong lần phát hành này.
- [ ] `install.py` 6/6 trên máy sạch, `uninstall.py` để lại 0 tiến trình / 0 khóa / 0 lối tắt.
- [ ] Site đã publish và trả về `index.json` với HTTP 200 (không phải 401).
- [ ] `<lastmod>` trong `sitemap.xml` là ngày của lần dựng này; `robots.txt` và `sitemap.xml` trả 200 từ
  Internet.
