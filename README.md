# stock-skill

Code của skill `stock-research-analyzer` (bản tin sáng và phân tích sâu chứng khoán). Đây là nguồn duy nhất: mỗi lần chạy, skill trên claude.ai `git clone` kho này về `research/skill`.

- `references/` – hướng dẫn, đúng 4 file (mỗi người đọc đúng phần của mình):
  - `nguyen-tac.md`: nguyên tắc và nhãn ✔ ◐ ✖ ⊘ – mọi phiên và mọi agent đọc;
  - `phien-chinh.md`: phiên chính – phần chung (VND, giá, nhật ký, khi dừng, dự báo xác suất) + mục "Chế độ B: Bản tin sáng" + mục "Chế độ A: Phân tích sâu";
  - `thu-thap.md`: agent T và mọi agent thu thập – quy tắc chung, danh mục, trang web, phần theo mã, và các thẻ (T, B2, A2, A3, A4, A5, M-<MÃ>). Agent B (bản tin) làm B2 + mọi mã; A-chung làm A2–A4; A-ma làm mọi mã;
  - `tong-hop.md`: agent tổng hợp, kiểm tra chéo Opus, agent O (ghi chú Obsidian).
  - Một quy tắc chỉ nằm ở MỘT chỗ; chỗ khác nhắc tới thì trỏ sang, không chép lại.
- `scripts/` (chạy với `--help` để xem tham số):
  - điều phối: `chay.py` (một lệnh cho mỗi chặng: `bat-dau`, `gia`, `tinh`, `ghep`, `luu`, `ke-hoach`) · `nhat_ky.py` (nhật ký chạy từng bước, gợi ý sửa lỗi) · `chay_sau.py` (mọi script phân tích sâu cho mọi mã);
  - số quốc tế tự động: `lay_quoc_te.py` (chạy trên GitHub Actions, workflow `.github/workflows/quoc-te.yml`: chỉ số Mỹ/châu Á, lợi suất Mỹ, DXY, VIX, Brent, vàng, giá USD Vietcombank, mỗi số hai nguồn, tự gắn nhãn, ghi nhánh `du-lieu`) · `quoc_te.py` (trong lần chạy: tải file đó, áp lịch công bố – nhãn ⏳ –, điền `von-ngoai.csv`, in mục còn phải tìm trên web);
  - dữ liệu: `gia_vnd.py` (giá và chỉ số từ VND: lịch sử trong dự án + phiên mới, điều chỉnh sự kiện quyền, theo dõi thông báo và công cụ VND) · `kiem_tra_du_lieu.py` (kiểm tra file giá) · `du_an.py` (lưu file dự án ra đĩa đúng từng byte) · `nen_du_lieu.py` (nén nhật ký sang `luu-tru/<tên>.csv`, viết `TOM-TAT.md`);
  - bản tin và phân tích: `du_bao_xs.py` (xác suất tăng 5/20 phiên + vùng 80%, tự kiểm chứng trên lịch sử và tự chấm dự báo cũ trong `data/du-bao-xs.json`; thay cho kịch bản chính tự viết) · `forecast6.py` (vùng giá 6 phiên, chấm dự báo cũ) · `chart6.py` (biểu đồ 6 phiên kèm bản chữ) · `ap_luc_von_ngoai.py` (điểm áp lực khối ngoại) · `chuoi_truyen_dan.py` (chuỗi truyền dẫn vĩ mô);
  - chỉ phân tích sâu: `cycles.py` (chu kỳ) · `kiem_dinh.py` (`chu-ky`, `su-kien`, `du-bao`, `fdr`) · `risk.py` (rủi ro theo khung nắm giữ) · `indicators.py` (chỉ báo, khối `doc_bieu_do`) · `event_study.py` (căn giá theo ngày sự kiện) · `chart.py` (biểu đồ dài hạn, chỉ khi người dùng hỏi) · `common.py` (hàm đọc CSV dùng chung; phải nằm cùng thư mục với `indicators.py`, `cycles.py`).
- Dữ liệu (giá, nhật ký, báo cáo) KHÔNG nằm ở đây: nằm trong Project "Economy and trading" và vault Obsidian.

## Khi một lần chạy bị lỗi

Mỗi lần chạy ghi `research/nhat-ky-chay.txt` (script `scripts/nhat_ky.py`): mỗi bước một dòng `giờ | trạng thái | bước | chi tiết | Gợi ý: cách sửa`. Trạng thái: OK · CẢNH BÁO · LỖI · BỎ QUA · DỪNG. Nhật ký nằm ở cuối phụ lục bản tin / cuối báo cáo sâu (ghi chú Obsidian), và trong thông báo khi lần chạy DỪNG. Muốn sửa: gửi dòng không OK cho Claude. Gặp lỗi mới thì thêm mẫu vào bảng `GOI_Y` trong `nhat_ky.py`.

## Sơ đồ luồng

Đọc cùng nhật ký chạy: số bước dưới đây trùng số bước trong nhật ký. Dòng nhật ký báo lỗi ở bước nào thì xem bước đó ở đây để biết nó đọc file gì, ghi file gì và hướng dẫn nằm ở đâu.

Quy ước: `<W>` = `research/` (thư mục làm việc của lần chạy) · `<S>` = `research/skill/` (bản clone kho này) · "dự án" = `claude/chung-khoan/` trong Project · B = bản tin sáng · A = phân tích sâu (Ađ = bản đầy đủ cuối tuần, Ac = bản cập nhật giữa tuần).

```
 01 Tải code (+02b số quốc tế từ nhánh du-lieu) ──► 02–05 Giá (VND) ──► 03b quoc_te.py ──┐            ┌─► 09–17 Thu thập (Haiku, song song)
                 06 Agent T ───────┼─► (A: 07–08 vault, chấm dự báo) ─┤
                                   │            └─► 18 A5 kiểm chứng ─► 19 gắn nhãn
                                   │
 19 ─► 20–23 script (B)  hoặc  24 chay_sau.py (A) ─► (A: 25 tổng hợp ─► 26 Opus ─► 27 agent O)
     ─► 28 viết bản tin/báo cáo ─► 29 nén dữ liệu ─► 30 lưu vào dự án ─► 31 gửi điện thoại
 Lỗi ở 01–04 (code hoặc giá) = DỪNG cả lần chạy, chỉ gửi thông báo kèm nhật ký.
```

### Lệnh điều phối `scripts/chay.py`
Mọi bước script gom vào 5 lệnh, chạy đúng thứ tự: `python research/skill/scripts/chay.py <ban-tin|sau|sau-nhe> <lệnh>`.
- `bat-dau --ma …` → bước 01 (tạo nhật ký, in kế hoạch) và 02b (tải số quốc tế tự động). Gọi lại trong cùng lần chạy thì giữ nhật ký (`--moi` để làm lại từ đầu).
- `gia --phien … --cong-cu …` → bước 04–05 (sau 03 và 06). Mã thoát 2 = DỪNG.
- `quoc-te --phien …` → bước 03b (ngay sau `gia`): số quốc tế theo lịch công bố, điền `von-ngoai.csv`, danh sách `con_tim_tren_web` cho agent thu thập.
- `tinh` → B: bước 20–23 + `tb20.txt`; A: bước 24.
- `ghep` → bước 28 (B: phụ lục + ghi chú bản tin; A: thêm nhật ký vào `bao_cao.md`).
- `luu` → bước 29 + danh sách file cần `project_write` (`<W>/can-luu.json`), tính bằng so nội dung với lúc agent T vừa tải xong.
Các bước còn lại (VND MCP, agent, viết lời văn, `project_write`, gửi) là việc của phiên chính. `chay.py <chế độ> ke-hoach` in thứ tự đầy đủ.

### Chuẩn bị (cả B và A)
- **01 Tải code GitHub** – lệnh `git clone` ở mục 0 của SKILL.md. Ghi `<S>`. Lỗi → DỪNG (chưa có nhật ký, thông báo kèm nguyên văn lỗi).
- **02 VND health và công cụ** – MCP `mcp__VND__health`, nạp công cụ bằng ToolSearch `mcp__VND__`. Hướng dẫn: mục "VND MCP" của `phien-chinh.md`. Lỗi sau một lần thử lại → DỪNG.
- **03 VND lịch, giá, chỉ số, khối ngoại sàn** – MCP `get_trading_calendar`, `get_stock_price_by_date`, `get_vnmarket_prices` (mỗi chỉ số một lần), `get_foreign_trading` (VNINDEX), `get_change_prices` (Brent, vàng). Ghi `<W>/gia/vnd.json`.
- **04 gia_vnd.py** – đọc `<W>/gia/vnd.json`, `<W>/du-an/data/<MÃ>.csv`, `VNINDEX.csv`, `VN30.csv`, `vnd-cong-cu.txt`. Ghi `<W>/gia/gia_<MÃ>_ctck.csv`, `gia_VNINDEX_ctck.csv`, `gia_VN30_ctck.csv`, `<W>/gia/ket-qua.json`. Mã thoát 2 → DỪNG (mục "Khi DỪNG" của `phien-chinh.md`). Cần bước 06 xong trước (lịch sử giá).
- **05 kiem_tra_du_lieu.py** – đọc các file `gia_*_ctck.csv`. Có `loi` thì phiên đó không dùng cho dự báo.
- **02b Số quốc tế (GitHub)** – trong `bat-dau`: `git fetch origin du-lieu`, chép `quoc-te/quoc-te.csv`, `moi-nhat.json` vào `<W>/quoc-te/`. Lỗi → CẢNH BÁO, agent tìm số quốc tế trên web như trước.
- **03b quoc_te.py** – đọc `<W>/quoc-te/quoc-te.csv`, lịch công bố (bảng `LICH` trong script), ghi `<W>/quoc_te.md` (đầu mục "Thế giới đêm qua" của phụ lục), `<W>/quoc_te.json`; điền ô trống `dxy, ust10y, ust2y, vix, lam_phat_ky_vong_5y, usd_vnd_nh_ban` của `<W>/du-an/data/von-ngoai.csv`.
- **06 Agent T** (Haiku) – `project_read` các file dự án, rồi `du_an.py luu` ghi ra `<W>/du-an/` (cùng cấu trúc với dự án). Danh sách file: Thẻ T của `thu-thap.md` (chế độ A thêm file). Lỗi → bước sau báo "Thiếu file".

### Chỉ phân tích sâu
- **07 Đồng bộ và liệt kê vault** – skill `dong-bo-obsidian`, máy tính của người dùng. Ghi ghi chú người dùng tự sửa vào `<W>/vault/`. Máy tắt → CẢNH BÁO, chạy tiếp bằng dữ liệu dự án.
- **08 Chấm dự báo kỳ trước** – đọc `<W>/du-an/<MÃ>/nhat-ky-du-bao.md` và giá mới; ghi thêm dòng Đúng/Sai/Chưa rõ vào cuối file đó.

### Thu thập (Haiku)
Hướng dẫn: `nguyen-tac.md` + `thu-thap.md` (mục "Agent nào làm thẻ nào"). File kết quả giữ tên theo thẻ (`ket_qua_<thẻ>.md`, `danh_muc_<thẻ>.md`, `nguon_<thẻ>.md`) để `chay.py ghep` tìm thấy.
- **09 Agent B** (B; agent thu thập duy nhất của bản tin) – làm thẻ B2 (tỷ giá trung tâm và USD tự do, tin chung, chỉ những số quốc tế còn trong `con_tim_tren_web`, lịch 3 phiên, doanh nghiệp tham chiếu; tự doanh, liên ngân hàng, OMO đã chuyển sang A3 theo tuần → `ket_qua_B2.md`, `tham_chieu_B2.csv`) rồi phần theo mã cho mọi mã (→ `<W>/ma/<MÃ>.md`, `<W>/ma/su_kien_<MÃ>.csv`, `danh_muc_M.md`, `nguon_M.md`).
- **11 Agent A-chung** (A) – lần lượt thẻ A2 (lịch 10 ngày, sự kiện quá khứ chung, tham chiếu → `ket_qua_A2.md`, `su_kien_A2.csv`, `tham_chieu_A2.csv`), A3 (tự doanh, ngành, vĩ mô, quốc tế, Fed, ETF, khu vực → `ket_qua_A3.md`, `su_kien_A3.csv`), A4 (chỉ bản đầy đủ: NHNN, trái phiếu, đầu tư công và FDI → `ket_qua_A4.md`).
- **14 Agent A-ma** (A; song song với 11) – phần theo mã cho mọi mã, tự gọi VND phần theo mã (→ `<W>/ma/<MÃ>.md`, `<W>/ma/su_kien_<MÃ>.csv`, `danh_muc_M-<MÃ>.md`, `nguon_M-<MÃ>.md`).
- **18 Agent A5** – đọc `<W>/can_kiem_chung.md`, tìm nguồn thứ hai, ghi `<W>/kiem_chung.md`. A: luôn chạy; B: khi còn số quan trọng ◐/✖/⊘ do agent B tìm trên web (số ⏳ và số tự động không đưa vào), không còn thì BỎ QUA.
- **19 Gắn nhãn và ghi nhật ký CSV** – phiên chính, Python. Thêm dòng vào `<W>/du-an/data/kiem-chung.csv`, `von-ngoai.csv`, `tham-chieu.csv`, `<W>/du-an/su-kien-nen-tang.csv` (A thêm `<W>/du-an/<MÃ>/su-kien.csv`).

### Tính toán
- **20 ap_luc_von_ngoai.py** (B) – đọc `von-ngoai.csv`, ghi `<W>/ap_luc.txt`.
- **21 chuoi_truyen_dan.py** (B) – đọc `von-ngoai.csv`, `gia_VNINDEX_ctck.csv`, ghi `<W>/chuoi.txt`.
- **22–23 forecast6/chart6 MBB, TCB** (B) – đọc file giá và lịch sử dự báo (`MBB/du-bao-6-phien.json`, `TCB/du-bao-6-phien-dieu-chinh.json`). Ghi `<W>/<MÃ>-6-phien.png`, `<W>/<MÃ>-6-phien.txt`, thêm dòng vào lịch sử dự báo. Khi ≥ 30 phiên đã chấm mà vùng 80% chứa giá thật lệch 80% quá 5 điểm, vùng tự nhân thêm một bội số (`he_so_tu_lich_su`); lịch sử lưu cả hệ số gốc (`he_so_goc`).
- **25a du_bao_xs.py** (B và A, trong `chay.py tinh`) – đọc mọi `gia_<MÃ>_ctck.csv` và `gia_VNINDEX_ctck.csv`, chấm rồi ghi thêm vào `<W>/du-an/data/du-bao-xs.json`; ghi `<W>/du_bao_xs.txt`, `<W>/du_bao_xs.json` (A: nối vào cuối `tom_tat_script.md`).
- **24 chay_sau.py** (A) – `chay.py tinh` trước tiên ghép sự kiện mới (`ma/su_kien_<MÃ>.csv`, `su_kien_A2.csv`, `su_kien_A3.csv`) vào `<W>/du-an/<MÃ>/su-kien.csv`, rồi một lệnh chạy cycles, indicators, risk, kiem_dinh, forecast6, chart6, ap_luc, chuoi cho mọi mã; mỗi script con ghi một dòng nhật ký riêng (`chay_sau · <MÃ> <script>`). Ghi `<W>/<MÃ>/*.json`, `<W>/tom_tat_script.md`, `<W>/moc_nhap.md`, `<W>/ap_luc.txt`, `<W>/chuoi.txt`.

### Viết và kiểm tra (chỉ A cho 25–27)
- **25 Agent tổng hợp** (Sonnet) – `nguyen-tac.md`, `tong-hop.md`. Đọc `tom_tat_script.md`, kết quả thu thập, `<W>/vault/`. Ghi `<W>/bao_cao.md`.
- **26 Kiểm tra chéo Opus** – `tong-hop.md` (mục "Kiểm tra chéo cuối cùng"). Đọc `bao_cao.md` và các JSON. Có lỗi thì gửi lại agent 25 sửa.
- **27 Agent O** (Sonnet) – `tong-hop.md` (Thẻ O). Ghi `<W>/du-an/obsidian/Báo cáo sâu/<ngày> Phân tích sâu.md` và sửa các ghi chú sống (`Mã/`, `Vĩ mô & dòng vốn/`, `00 Tổng quan.md`).
- **28 Viết bản tin/báo cáo và phụ lục** – B: `<W>/ban_tin.md`, `<W>/phu_luc.md`, ghép thành `<W>/du-an/obsidian/Bản tin/<ngày> Bản tin.md`. A: nối `bao_cao.md` vào ghi chú báo cáo. Cuối phụ lục/báo cáo luôn có "Nhật ký chạy".

### Lưu và gửi
- **29 nen_du_lieu.py** – đọc các nhật ký CSV trong `<W>/du-an/`. Ghi `data/TOM-TAT.md`, chuyển dòng cũ sang `luu-tru/<tên>.csv`, in danh sách `can_ghi_lai_vao_du_an`.
- **30 Lưu vào dự án** – `project_write` với `local_path`, đúng danh sách ở mục "Lưu" của chế độ trong `phien-chinh.md`. Mỗi lần chạy chỉ một file mới (ghi chú Obsidian); còn lại ghi đè. File nào lỗi thì ghi đường dẫn file đó vào nhật ký.
- **31 Gửi người dùng** – PushNotification hoặc câu trả lời cuối, kèm ảnh `MBB-6-phien.png`, `TCB-6-phien.png` (SendUserFile).

### Nơi dữ liệu sống
- **Kho này (GitHub):** nhánh `main` chỉ code và hướng dẫn. Nhánh `du-lieu` (không sửa tay) chỉ chứa số thị trường quốc tế công khai do workflow `quoc-te` ghi: `quoc-te/quoc-te.csv` (400 ngày gần nhất), `quoc-te/luu-tru/quoc-te-<năm>.csv`, `quoc-te/moi-nhat.json` (giờ lấy, nguồn lỗi). Phân tích sâu bản đầy đủ chép file này vào vault mỗi tuần (`Stock data/Dữ liệu/Quốc tế/`). Workflow lỗi thì xem tab Actions; chạy tay: Actions → quoc-te → Run workflow (ô "bu" = số ngày lấy bù).
- **Dự án (Project):** trạng thái giữa các lần chạy: lịch sử giá `data/<MÃ>.csv`, các nhật ký CSV, `TOM-TAT.md`, `MOC-THEO-DOI.md`, lịch sử dự báo, ghi chú Obsidian 14 ngày gần nhất.
- **Vault Obsidian trên máy tính** (`Documents\Data\Stock data`): kho lưu trữ lâu dài, đồng bộ bằng skill `dong-bo-obsidian`.
- **`<W>` trong phiên chạy:** tạm thời, mất khi phiên kết thúc; cái gì cần giữ phải qua bước 30.

## Bản ổn định (nhánh `on-dinh`)

- Nhánh `on-dinh` trỏ vào bản code đã chạy được. Không ai commit thẳng vào nhánh này; chỉ dời nó tới một commit của `main`. (Dùng nhánh thay cho tag vì phiên làm việc không được đẩy tag lên GitHub.)
- **Tự quay về:** lần chạy gặp lỗi code (nhật ký ghi "LỖI CODE của skill" – lỗi cú pháp, sai tham số, thiếu hàm…) thì làm theo mục "Khi code mới lỗi" của SKILL.md: chép nhật ký sang `research/nhat-ky-ban-moi.txt`, chuyển bản clone sang `on-dinh`, làm lại lần chạy theo hướng dẫn của bản đó, báo rõ đã dùng bản ổn định. Lỗi dữ liệu hay VND không phải lỗi code: không quay về.
  ```bash
  git -C research/skill fetch -q --depth 1 origin on-dinh && git -C research/skill checkout -q FETCH_HEAD
  ```
- **Tự ghi bản chạy tốt:** `chay.py … luu` thấy nhật ký không có dòng LỖI/DỪNG nào thì thêm commit đang chạy vào `data/ban-chay-tot.txt` trong dự án.
- **Dời `on-dinh` (Claude làm mỗi khi sửa kho, trước commit đầu tiên):** đọc dòng cuối của `claude/chung-khoan/data/ban-chay-tot.txt`; commit đó khác và mới hơn `on-dinh` thì
  ```bash
  git fetch --depth=50 origin main on-dinh && git push -f origin <commit>:refs/heads/on-dinh
  ```
  rồi thêm một dòng vào lịch sử dưới đây. Không bao giờ dời `on-dinh` tới commit chưa có trong `ban-chay-tot.txt`, trừ lần đặt đầu tiên.

Lịch sử `on-dinh` (mới nhất ở cuối):
- 2026-11-22 → `dc9be80` – đặt TẠM: bản chỉ lấy giá từ VND cuối cùng trước khi thêm nhật ký và chay.py. Chưa có lần chạy thật trọn vẹn trên bản này (bản chạy thật gần nhất, `3ef948d`, còn lấy giá KBS/Vietcap nên không dùng làm bản ổn định được). Sẽ được thay bằng commit đầu tiên ghi trong `ban-chay-tot.txt`.
- 2026-12-08 → `678058d` – bản tin sáng chạy trọn không lỗi 01, 02, 03, 04 và 08/12 (`ban-chay-tot.txt`); dời trước khi sửa trên nhánh `toi-uu-thu-thap`.

Mỗi thay đổi là một commit có ghi lý do. Muốn quay lại bản trước: `git revert`.

**Cách đưa thay đổi lên (quyết định của người dùng 10/12/2026):** sửa nhỏ về hướng dẫn, quy tắc thu thập, sửa lỗi rõ ràng → Claude commit thẳng vào `main` (hoặc tạo PR rồi gộp ngay), không chờ người dùng xem trước, rồi báo lại đã đổi gì và commit nào. Lần chạy kế tiếp tự dùng bản mới vì bước 01 luôn clone `main`. Chỉ tạo PR chờ duyệt khi thay đổi lớn: đổi nguồn dữ liệu, đổi cách tính dự báo, thêm/bỏ bước hay agent, đổi lịch chạy. Đổi bước, thêm script hay đổi file đầu vào/đầu ra thì sửa luôn sơ đồ này và danh sách tên bước ở mục "Nhật ký chạy" của `phien-chinh.md`.
