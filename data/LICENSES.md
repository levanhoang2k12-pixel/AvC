# Nguồn gốc và giấy phép của bộ từ vựng AvC

Tài liệu này trả lời thẳng câu hỏi trong phần XII của yêu cầu: **toàn bộ 5.493 từ AvC đóng gói
có nguồn gốc thật, không một từ nào do phần mềm tự bịa ra.** AvC chỉ lấy ba thứ cho mỗi từ:
từ tiếng Anh, trình độ CEFR và một nghĩa tiếng Việt ngắn. Không lấy định nghĩa, ví dụ, phiên âm
hay audio của bất kỳ từ điển nào.

Số liệu ở đây lấy từ `build/vocab-qc.json` (báo cáo kiểm tra chất lượng của bước xây gói) và từ
chính cơ sở dữ liệu mà AvC đang chạy.

## 1. AvC đóng gói gì

| Trình độ | Số từ trong gói | Số từ cài vào máy khi cài mới |
|---|---|---|
| A1 | 813 | 813 |
| A2 | 712 | 712 |
| B1 | 604 | 604 |
| B2 | 1.120 | 1.120 |
| C1 | 1.654 | 1.654 |
| C2 | 590 | 590 |
| **Tổng** | **5.493** | **5.493** |

Hai cột bằng nhau, và đó là một con số biết nói: `tests/test_pack_fit.py` dựng lại toàn bộ 5.493 dòng
qua đúng bộ lọc mà máy dùng để cài, và kết quả là **không một dòng nào bị từ chối**. Ở các bản trước
đây, bộ lọc phía máy nghiêm ngặt hơn bộ lọc phía dữ liệu nên 26 mục có thật (`ice cream`, `long-term`,
`at`, `in`, `t-shirt`, `no one`, ...) đã bị bỏ âm thầm khi cài — `avcpack-1.2.0` sửa lỗi đó.

Riêng máy đang chạy AvC, `selfcheck` báo 5.495 từ: 5.493 từ của gói hiện tại cộng hai từ
(`beer`, `pond`) còn sót từ bản gói thử nghiệm trước. AvC không xóa dữ liệu học của người dùng khi
một từ rời khỏi gói, nên lịch sử ôn của hai từ đó vẫn giữ nguyên.

Mỗi từ trong `data/packs/*.json` có đúng ba trường: `en` (từ tiếng Anh), `vi` (nghĩa tiếng Việt),
`pos` (từ loại). Ví dụ: `{"en": "abandon", "vi": "Từ bỏ, bỏ rơi, ruồng bỏ", "pos": "verb"}`.

## 2. Bốn nguồn dữ liệu

### a) Cặp "từ + trình độ CEFR" — Oxford Learner's Word Lists

- Tệp: `data/raw/oxford_3000.json`, `data/raw/oxford_5000.json`.
- Đây là danh sách từ vựng do Oxford University Press công bố công khai kèm nhãn CEFR (A1, A2, B1, B2).
- AvC dùng nó **làm bản đồ trình độ**, không dùng bất kỳ định nghĩa nào của Oxford.
- Vì nhãn CEFR của một từ có thể khác nhau giữa các nguồn, AvC lấy **trình độ thấp nhất** mà bất kỳ
  nguồn nào gán cho từ đó. Đây là lựa chọn an toàn: người học không bị ném vào một từ mà mọi nguồn
  đều cho là nâng cao.

### b) CEFR-J Word List

- Nguồn: Đại học Kyoto, giấy phép Creative Commons Attribution-ShareAlike (CC BY-SA).
- Cung cấp thêm cặp từ + trình độ cho dải A1–B2, chồng lên danh sách Oxford để tăng độ phủ.

### c) Octanove Vocabulary Profile — C1/C2

- Tệp: `data/raw/octanove-c1c2.csv`.
- Giấy phép: CC BY-SA 4.0, do Open Language Profiles / CEFR-J duy trì.
- Đây là nguồn duy nhất phủ dải C1–C2, vì Oxford 3000/5000 dừng ở B2.

### d) Wiktionary tiếng Việt qua kaikki.org (wiktextract)

- Tệp: `data/raw/vi-extract.jsonl.gz` — 425.353 dòng, trích xuất từ `vi.wiktionary.org`.
- Giấy phép: CC BY-SA 3.0/4.0 của Wikimedia Foundation; bản trích xuất của kaikki.org cũng theo CC BY-SA.
- Đây là nguồn **nghĩa tiếng Việt**. AvC không dịch máy, không tự viết nghĩa.

Ba nguồn (a)–(c) trả lời câu "từ này thuộc trình độ nào"; nguồn (d) trả lời câu "từ này nghĩa là gì
bằng tiếng Việt". Gộp lại thành 11.884 dòng ứng viên, 6.655 từ khác nhau.

## 3. AvC đã lọc như thế nào, và đã bỏ bao nhiêu

Bộ lọc không "làm đẹp" số liệu — nó loại thật. Thống kê quyết định:

| Quyết định | Số từ |
|---|---|
| Giữ lại | 5.493 |
| Bỏ: không tìm được nghĩa tiếng Việt đáng tin | 312 |
| Bỏ: độ tin cậy thấp (nghĩa quá dài, lẫn tiếng Anh, lẫn ký tự lạ) | 838 |
| Bỏ: nghĩa không phải tiếng Việt | 12 |
| Viết nghĩa thủ công (có kiểm chứng) | 1.003 |

Cách chọn nghĩa, xếp theo độ tin cậy giảm dần:

| Cách | Số từ | Ý nghĩa |
|---|---|---|
| `witnesses-agree` | 1.385 | Nhiều mục Wiktionary khác nhau cho cùng một nghĩa → đáng tin nhất. |
| `english-entry-gloss` | 2.736 | Nghĩa lấy từ mục từ tiếng Anh trong Wiktionary tiếng Việt. |
| `curated` | 991 | Nghĩa do người viết kiểm tra và ghi tay trong `tools/lexicon/overrides*.json`. |
| `vietnamese-entry-translation` | 212 | Nghĩa lấy từ phần "bản dịch" của mục từ tiếng Việt. |
| `weak-gloss` | 169 | Chỉ một nguồn duy nhất, nghĩa ngắn; đã được người duyệt lại. |

1.003 từ được viết nghĩa tay nhưng chỉ 991 từ xuất hiện trong gói: 12 từ trong số đó rơi vào các bộ
lọc khác (nghĩa vẫn không đủ chất Việt) nên bị loại chứ không được nới tay.

Ngưỡng kỹ thuật: độ tin cậy tối thiểu 3.0, nghĩa dài tối đa 60 ký tự. 1.540 dòng được đưa ra
xem lại thủ công, trong đó 13 dòng vẫn bị đánh dấu nghi ngờ và đã được sửa hoặc loại.

Toàn bộ 1.003 nghĩa viết tay nằm trong hai tệp `tools/lexicon/overrides.json` (970 mục) và
`tools/lexicon/overrides-short.json` (33 mục) và được đánh dấu `curated` để lần xây gói sau
không nhầm chúng với dữ liệu tự động.

## 3b. Lớp lọc cuối: nghĩa phải hiển thị hết trên thẻ

Một nghĩa chỉ hữu ích nếu người học đọc được trọn nó trên thẻ 150 × 46 px. `tools/lexicon/qc_fit.py`
dựng từng dòng trong gói bằng đúng hàm co chữ mà thẻ dùng (`fit_font`/`fit_text`, font Windows thật)
và in ra danh sách những dòng vẫn bị cắt. Kết quả của `avcpack-1.2.0`:

| Cỡ thẻ | Từ tiếng Anh bị cắt | Nghĩa tiếng Việt bị cắt |
|---|---|---|
| 155 × 55 (lớn nhất) | 0 | 0 |
| 150 × 46 (mặc định) | 0 | 0 |
| 105 × 35 (nhỏ nhất) | 36 | 263 |

Ở cỡ mặc định, không một từ nào trong 5.493 từ bị bỏ dở. Để đạt điều đó, 23 nghĩa viết theo kiểu
định nghĩa từ điển ("Nói lời chào tạm biệt khi chia tay một ai đó", "Sự lầm to",
"Giấy biên nhận, biên lai (nhận tiền... )") đã được người viết lại thành nghĩa ngắn
("Lời chào tạm biệt", "Tội ác man rợ, sự tàn bạo", "Giấy biên nhận, biên lai") — đúng quy tắc đã
tuyên bố: AvC không lấy định nghĩa. Hai quy tắc mới trong `tools/lexicon/build_packs.py` giữ cho lần
xây sau không tái phạm: dấu ba chấm trong ngoặc được viết thành ", v.v.)", và phần nghĩa bị cắt
không bao giờ để lại một ngoặc đơn mở treo.

Cỡ nhỏ nhất vẫn phải cắt, vì một dòng 63 px không thể chứa "Chủ nghĩa phân biệt chủng tộc" hay từ
"accommodation" ở cỡ chữ còn đọc được. Đó là đánh đổi mà người dùng tự chọn khi kéo thanh kích thước
xuống cuối dải. `tests/test_pack_fit.py` giữ hai con số 36 và 263 làm trần: bất kỳ thay đổi nào làm
số dòng bị cắt tăng lên đều khiến bài kiểm tra báo đỏ.

## 4. Giấy phép và nghĩa vụ của người dùng lại

- Gói dữ liệu AvC là **tác phẩm phái sinh (derivative work)** của Wiktionary tiếng Việt và Octanove,
  nên nó được phân phối theo **CC BY-SA 4.0**.
- CC BY-SA bắt buộc hai điều: **ghi nhận nguồn** và **phát hành lại tác phẩm phái sinh cũng theo
  CC BY-SA**. Nghĩa vụ này chỉ phát sinh khi ai đó phân phối lại gói dữ liệu, không áp dụng cho việc
  dùng AvC để học trên máy cá nhân.
- AvC ghi đúng thông tin nguồn vào metadata của từng gói (`source`, `license`, `attribution` trong
  `data/packs/*.json`) và vào màn "Nguồn dữ liệu" trên website.
- Oxford 3000/5000 là danh sách công bố công khai của Oxford University Press; AvC chỉ dùng cặp
  từ + trình độ và không sao chép nội dung giải thích của Oxford.

## 5. Kiểm chứng lại độc lập

Bất kỳ ai cũng có thể tự dựng lại toàn bộ con số trên, đi từ tệp thô đến trang web:

```
python tools/lexicon/build_packs.py    # dựng lại data/packs/*.json và build/vocab-qc.json
python tools/lexicon/qc_fit.py         # build/fit-cut.tsv: dòng nào thẻ còn cắt ở từng cỡ
python tests/test_pack_fit.py          # 5.493 dòng phải cài hết và hiện hết ở cỡ mặc định
python tools/publish_feed.py           # website/dist/v1/index.json + sha256 của đúng tệp đã copy
```

Tệp `build/vocab-qc.json` ghi lại số dòng đầu vào, số từ giữ lại, số từ bỏ và cách chọn nghĩa của
từng từ. Tệp `build/vocab-suspect.tsv` liệt kê 13 dòng nghi ngờ còn sót để người sau xem tiếp.

Điều kiện "dựng lại được" đã được kiểm chứng thật, không chỉ tuyên bố. Hai phép thử đã chạy trên máy:

- Chạy `build_packs.py` thêm một lần nữa **mà không sửa gì**: `diff -r` giữa gói cũ và gói mới cho ra
  `build/repro-diff.txt` rỗng, tức sáu tệp JSON giống hệt từng byte. Bộ dựng không phụ thuộc thứ tự
  duyệt từ điển hay giờ trên máy.
- Chạy `build_packs.py` ngay sau khi duyệt nghĩa: số dòng lệch đúng bằng số nghĩa người duyệt viết
  tay trong lần đó. Bản chỉnh cuối sửa bốn ngoặc bị cắt (`button`, `realize`, `receipt`,
  `illustrate`) và phép so sánh cho ra đúng bốn dòng đó, không dòng nào khác đổi.

Các lần dựng trung gian được giữ nguyên trong `build/packs-before/`, `build/packs-1.3/`,
`build/packs-1.4/` và `build/packs-final/` để ai muốn có thể tự đối chiếu lại.
