#!/usr/bin/env python3
"""LẤY SỐ QUỐC TẾ bằng máy chủ GitHub Actions (có internet đầy đủ), ghi vào nhánh `du-lieu` của kho.

Vì sao: môi trường chạy bản tin trên claude.ai chặn mọi trang số liệu (FRED, Yahoo, stooq, Vietcombank…),
còn tìm bài báo bằng WebSearch lúc 5 giờ sáng hay ra bài năm cũ hoặc chưa có bài. Script này chạy trên
GitHub (lịch ở .github/workflows/quoc-te.yml), lấy mỗi số từ HAI nguồn độc lập và tự gắn nhãn theo
nguyen-tac.md; bản tin chỉ việc đọc file (scripts/quoc_te.py).

Nguồn: nasdaq.com, CNBC (số mới nhất), Bộ Tài chính Mỹ (lợi suất), Cboe (VIX), Nikkei Inc., Vietcombank (giá USD);
Yahoo Finance và FRED làm dự phòng (thường chặn máy chủ GitHub).

Cách dùng (trên GitHub Actions; chạy tay cũng được nếu máy có internet):
    python scripts/lay_quoc_te.py --thu-muc du-lieu/quoc-te            # cập nhật 10 ngày gần nhất
    python scripts/lay_quoc_te.py --thu-muc du-lieu/quoc-te --bu 90    # lấy bù 90 ngày (lần đầu)

Ghi trong --thu-muc:
    quoc-te.csv      mỗi dòng một số: ngay,muc,gia_tri,thay_doi_pct,nhan,nguon_1,gia_tri_1,nguon_2,gia_tri_2,ghi_chu,lay_luc_utc
                     (ngay = ngày PHIÊN của thị trường đó; giữ 400 ngày, cũ hơn chuyển sang luu-tru/quoc-te-<năm>.csv)
    moi-nhat.json    giờ chạy, nguồn nào đọc được / lỗi, số mới nhất của từng mục
Chỉ dùng thư viện chuẩn của Python. Không lấy giá cổ phiếu Việt Nam (chỉ VND MCP).
"""
import argparse
import concurrent.futures as cf
import csv
import threading
import datetime as dt
import json
import os
import sys
import time
import urllib.error
import urllib.parse
import urllib.request
import xml.etree.ElementTree as ET
from zoneinfo import ZoneInfo

UA = "Mozilla/5.0 (X11; Linux x86_64) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/124.0 Safari/537.36"
COT = ["ngay", "muc", "gia_tri", "thay_doi_pct", "nhan", "nguon_1", "gia_tri_1", "nguon_2", "gia_tri_2", "ghi_chu", "lay_luc_utc"]
GIU_NGAY = 400

# Mục: (tên hiển thị, kiểu so khớp, múi giờ + giờ đóng cửa của thị trường, danh sách nguồn (loại, mã, cấp))
# kiểu so khớp theo nguyen-tac.md "Số quốc tế": chi_so = % thay đổi lệch ≤ 0,1 điểm %; loi_suat = lệch ≤ 2 điểm cơ bản;
# gia = lệch ≤ 0,5% (dầu, DXY, vàng). Cấp 1 (FRED chuỗi của Fed/Bộ Tài chính Mỹ, trang của chính Vietcombank): một nguồn là ✔.
MUC = {
    "sp500":       ("S&P 500", "chi_so", ("America/New_York", 16, 0),
                    [("cnbc", ".SPX", 2), ("wsj", "SPX", 2), ("yahoo", "^GSPC", 2), ("fred", "SP500", 2)]),
    "nasdaq":      ("Nasdaq Composite", "chi_so", ("America/New_York", 16, 0),
                    [("nasdaq", "COMP", 1), ("cnbc", ".IXIC", 2), ("yahoo", "^IXIC", 2), ("fred", "NASDAQCOM", 2)]),
    "dow":         ("Dow Jones", "chi_so", ("America/New_York", 16, 0),
                    [("cnbc", ".DJI", 2), ("wsj", "DJIA", 2), ("yahoo", "^DJI", 2), ("fred", "DJIA", 2)]),
    "nikkei":      ("Nikkei 225", "chi_so", ("Asia/Tokyo", 15, 30),
                    [("nikkei", "N225", 1), ("cnbc", ".N225", 2), ("yahoo", "^N225", 2), ("fred", "NIKKEI225", 2)]),
    "hang_seng":   ("Hang Seng", "chi_so", ("Asia/Hong_Kong", 16, 10), [("yahoo", "^HSI", 2), ("cnbc", ".HSI", 2)]),
    "shanghai":    ("Shanghai Composite", "chi_so", ("Asia/Shanghai", 15, 0), [("yahoo", "000001.SS", 2), ("cnbc", ".SSEC", 2)]),
    "kospi":       ("Kospi", "chi_so", ("Asia/Seoul", 15, 30), [("yahoo", "^KS11", 2), ("cnbc", ".KS11", 2)]),
    "ust10y":      ("Lợi suất Mỹ 10 năm (%)", "loi_suat", ("America/New_York", 16, 0),
                    [("treasury", "10 Yr", 1), ("fred", "DGS10", 1), ("cnbc", "US10Y", 2), ("yahoo", "^TNX", 2)]),
    "ust2y":       ("Lợi suất Mỹ 2 năm (%)", "loi_suat", ("America/New_York", 16, 0),
                    [("treasury", "2 Yr", 1), ("fred", "DGS2", 1), ("cnbc", "US2Y", 2)]),
    "breakeven5y": ("Breakeven Mỹ 5 năm (%)", "loi_suat", ("America/New_York", 16, 0), [("fred", "T5YIE", 1)]),
    "dxy":         ("DXY", "gia", ("America/New_York", 17, 0), [("yahoo", "DX-Y.NYB", 2), ("cnbc", ".DXY", 2)]),
    "vix":         ("VIX", "gia", ("America/New_York", 16, 15), [("cboe", "VIX", 1), ("cnbc", ".VIX", 2), ("yahoo", "^VIX", 2), ("fred", "VIXCLS", 2)]),
    "brent":       ("Brent kỳ hạn gần (USD/thùng)", "gia", ("Europe/London", 19, 30), [("yahoo", "BZ=F", 2)]),
    # Brent: CNBC ghi ngày giao dịch mới ngay sau giờ chốt của ICE → không dùng; Brent chính lấy từ VND.
    "vang":        ("Vàng kỳ hạn gần (USD/ounce)", "gia", ("America/New_York", 17, 0), [("yahoo", "GC=F", 2), ("cnbc", "@GC.1", 2)]),
    "usd_vcb_ban": ("Giá bán USD Vietcombank (đồng)", "dung_so", ("Asia/Ho_Chi_Minh", 23, 59), [("vcb", "USD", 1)]),
}
# Nguồn (thử 08/12/2026 trên máy chủ GitHub): đọc được CNBC, treasury.gov, Cboe, Vietcombank; Yahoo (429) và FRED (hết giờ)
# chặn máy chủ GitHub – vẫn giữ làm nguồn dự phòng; stooq đòi apikey → bỏ. CNBC chỉ có số MỚI NHẤT (một lần gọi cho mọi mã).
# Nơi công bố gốc là cấp 1: Bộ Tài chính Mỹ (lợi suất), Cboe (VIX), Nasdaq (Nasdaq Composite), Nikkei Inc. (Nikkei 225).
# Thử 08/12: nasdaq.com không có SPX/INDU (400), Cboe giá trong ngày 403 → bỏ. WSJ đang thử nghiệm.
KHAC_DINH_NGHIA = set()
NGUONG = {"chi_so": 0.1, "loi_suat": 0.02, "gia": 0.5}


# ---------- tải ----------
PCT = {}             # % thay đổi do nguồn tự công bố (CNBC): (loại:mã, ngày) → %
HOST_LOI = {}          # số lần lỗi theo tên miền: trang chặn máy chủ GitHub thì bỏ nhanh, không chờ từng mã
HOST_KHOA = threading.Lock()
HET_GIO = [None]       # mốc dừng tải (giới hạn tổng thời gian của cả lượt)


def tai(url, lan=2, cho=3, cho_doc=15, them_header=None):
    host = urllib.parse.urlparse(url).netloc
    loi = None
    for i in range(lan):
        with HOST_KHOA:
            if HOST_LOI.get(host, 0) >= 3:
                raise RuntimeError(f"{host}: bỏ qua sau 3 lần lỗi liên tiếp ({loi or 'trang chặn hoặc không phản hồi'})")
        if HET_GIO[0] and time.time() > HET_GIO[0]:
            raise RuntimeError(f"{host}: hết thời gian của lượt chạy")
        try:
            req = urllib.request.Request(url, headers={"User-Agent": UA, "Accept": "*/*", **(them_header or {})})
            with urllib.request.urlopen(req, timeout=cho_doc) as r:
                s = r.read().decode("utf-8", "replace")
            with HOST_KHOA:
                HOST_LOI[host] = 0
            return s
        except (urllib.error.URLError, TimeoutError, ConnectionError, OSError) as e:
            loi = e
            with HOST_KHOA:
                HOST_LOI[host] = HOST_LOI.get(host, 0) + 1
            if i + 1 < lan:
                time.sleep(cho)
    raise RuntimeError(f"{url}: {loi}")


def phien_da_dong(ngay, mui, gio, phut, bay_gio):
    """Phiên của ngày `ngay` đã đóng cửa (cộng 15 phút) theo giờ thị trường chưa."""
    tz = ZoneInfo(mui)
    dong = dt.datetime(ngay.year, ngay.month, ngay.day, gio, phut, tzinfo=tz) + dt.timedelta(minutes=15)
    return bay_gio >= dong


def yahoo(ma, ngay_bat_dau):
    p1 = int(dt.datetime.combine(ngay_bat_dau, dt.time(), dt.timezone.utc).timestamp())
    q = f"/v8/finance/chart/{urllib.parse.quote(ma)}?period1={p1}&period2={int(time.time()) + 86400}&interval=1d"
    try:
        j = json.loads(tai("https://query2.finance.yahoo.com" + q))
    except RuntimeError:
        j = json.loads(tai("https://query1.finance.yahoo.com" + q))
    j = j["chart"]["result"][0]
    tz = ZoneInfo(j["meta"].get("exchangeTimezoneName") or "UTC")
    q = j["indicators"]["quote"][0]
    out = {}
    for ts, c in zip(j.get("timestamp") or [], q.get("close") or []):
        if c is not None:
            out[dt.datetime.fromtimestamp(ts, tz).date()] = float(c)
    return out


def fred(ma, ngay_bat_dau):
    s = tai(f"https://fred.stlouisfed.org/graph/fredgraph.csv?id={ma}&cosd={ngay_bat_dau.isoformat()}", cho_doc=45)
    out = {}
    for r in csv.reader(s.splitlines()[1:]):
        if len(r) >= 2 and dt.date.fromisoformat(r[0]) < ngay_bat_dau:
            continue
        if len(r) >= 2 and r[1] not in (".", ""):
            try:
                out[dt.date.fromisoformat(r[0])] = float(r[1])
            except ValueError:
                continue
    return out


def so(x):
    return float(str(x).replace(",", "").replace("%", "").strip())


CNBC_CACHE = {}


def cnbc(ma, ngay_bat_dau):
    """Số mới nhất của CNBC (cấp 2): một lần gọi lấy mọi mã của MUC; ngày = ngày của last_time theo giờ sàn."""
    if "j" not in CNBC_CACHE:
        ds = sorted({m for _, _, _, ng in MUC.values() for l, m, _ in ng if l == "cnbc"})
        url = ("https://quote.cnbc.com/quote-html-webservice/restQuote/symbolType/symbol?symbols="
               + urllib.parse.quote("|".join(ds)) + "&requestMethod=itv&noform=1&partnerId=2&fund=1&exthrs=1&output=json")
        CNBC_CACHE["j"] = json.loads(tai(url))
    qs = CNBC_CACHE["j"]["FormattedQuoteResult"]["FormattedQuote"]
    q = next((x for x in qs if x.get("symbol") == ma), None)
    if not q or not q.get("last"):
        raise RuntimeError(f"cnbc {ma}: không có trong kết quả")
    t = (q.get("last_time") or "").strip()
    try:
        ngay = dt.date.fromisoformat(t[:10])   # "2026-12-07T17:15:00.000-0500" hoặc "2026-12-07"
    except ValueError:
        raise RuntimeError(f"cnbc {ma}: không đọc được ngày {t!r}")
    # KHÔNG dùng change_pct của CNBC: quanh giờ giao phiên nó về 0 (thử 08/12/2026); % tính từ số đã lưu ở các lần trước.
    return {ngay: so(q["last"])}


def treasury(cot, ngay_bat_dau):
    """Lợi suất danh nghĩa (par yield curve) do Bộ Tài chính Mỹ công bố – cấp 1."""
    out = {}
    for nam in sorted({ngay_bat_dau.year, dt.date.today().year}):
        url = ("https://home.treasury.gov/resource-center/data-chart-center/interest-rates/daily-treasury-rates.csv/"
               f"{nam}/all?type=daily_treasury_yield_curve&field_tdr_date_value={nam}&page&_format=csv")
        k = ("treasury", nam)
        if k not in CNBC_CACHE:
            CNBC_CACHE[k] = list(csv.DictReader(tai(url, cho_doc=45).lstrip("\ufeff").splitlines()))
        for r in CNBC_CACHE[k]:
            try:
                out[dt.datetime.strptime(r["Date"], "%m/%d/%Y").date()] = float(r[cot])
            except (KeyError, ValueError):
                continue
    if not out:
        raise RuntimeError(f"treasury {cot}: không đọc được bảng")
    return out


def cboe(ma, ngay_bat_dau):
    """Lịch sử chỉ số do Cboe (nơi tính VIX) công bố – cấp 1."""
    s = tai(f"https://cdn.cboe.com/api/global/us_indices/daily_prices/{ma}_History.csv", cho_doc=45)
    out = {}
    for r in csv.DictReader(s.lstrip("\ufeff").splitlines()):
        try:
            d = dt.datetime.strptime(r["DATE"], "%m/%d/%Y").date()
        except (KeyError, ValueError):
            continue
        if d >= ngay_bat_dau:
            out[d] = float(r["CLOSE"])
    if not out:
        raise RuntimeError(f"cboe {ma}: không đọc được bảng")
    return out


def nasdaq(ma, ngay_bat_dau):
    """Lịch sử chỉ số trên nasdaq.com (Nasdaq Composite: nơi công bố gốc)."""
    url = (f"https://api.nasdaq.com/api/quote/{ma}/historical?assetclass=index&fromdate={ngay_bat_dau.isoformat()}"
           f"&todate={dt.date.today().isoformat()}&limit=60")
    j = json.loads(tai(url, them_header={"Accept": "application/json, text/plain, */*", "Origin": "https://www.nasdaq.com",
                                          "Referer": "https://www.nasdaq.com/"}))
    rows = (((j.get("data") or {}).get("tradesTable") or {}).get("rows")) or []
    out = {}
    for r in rows:
        try:
            out[dt.datetime.strptime(r["date"], "%m/%d/%Y").date()] = so(r["close"])
        except (KeyError, ValueError):
            continue
    if not out:
        raise RuntimeError(f"nasdaq {ma}: không có dòng ({str(j.get('status'))[:80]})")
    return out


def wsj(ma, ngay_bat_dau):
    """Bảng giá lịch sử của Wall Street Journal (thử nghiệm; trang có thể chặn máy chủ)."""
    url = (f"https://www.wsj.com/market-data/quotes/index/{ma}/historical-prices/download?MOD_VIEW=page&num_rows=30"
           f"&range_days=30&startDate={ngay_bat_dau:%m/%d/%Y}&endDate={dt.date.today():%m/%d/%Y}")
    s = tai(url)
    out = {}
    for r in csv.DictReader(s.lstrip("\ufeff").splitlines()):
        r = {k.strip(): v for k, v in r.items() if k}
        try:
            out[dt.datetime.strptime(r["Date"].strip(), "%m/%d/%y").date()] = so(r["Close"])
        except (KeyError, ValueError, AttributeError):
            continue
    if not out:
        raise RuntimeError(f"wsj {ma}: không đọc được bảng ({s[:60]!r})")
    return out


def nikkei(ma, ngay_bat_dau):
    """Bảng giá đóng cửa hằng ngày do Nikkei Inc. công bố (cấp 1)."""
    s = tai("https://indexes.nikkei.co.jp/nkave/historical/nikkei_stock_average_daily_en.csv", cho_doc=30)
    out = {}
    for r in csv.reader(s.lstrip("\ufeff").splitlines()[1:]):
        if len(r) < 2:
            continue
        for f in ("%Y/%m/%d", "%Y-%m-%d", "%m/%d/%Y"):
            try:
                d = dt.datetime.strptime(r[0].strip(), f).date()
                break
            except ValueError:
                d = None
        if d and d >= ngay_bat_dau:
            try:
                out[d] = so(r[1])
            except ValueError:
                continue
    if not out:
        raise RuntimeError("nikkei: không đọc được bảng")
    return out


def vcb(ma, ngay_bat_dau):
    """Bảng tỷ giá XML của Vietcombank: số hiện tại kèm giờ cập nhật (giờ Việt Nam)."""
    s = tai("https://portal.vietcombank.com.vn/Usercontrols/TVPortal.TyGia/pXML.aspx")
    goc = ET.fromstring(s.strip().lstrip("﻿"))
    t = (goc.findtext("DateTime") or "").strip()
    luc = None
    for f in ("%m/%d/%Y %I:%M:%S %p", "%d/%m/%Y %I:%M:%S %p", "%m/%d/%Y %H:%M:%S", "%d/%m/%Y %H:%M:%S"):
        try:
            luc = dt.datetime.strptime(t, f)
            break
        except ValueError:
            continue
    if luc is None:
        raise RuntimeError(f"vcb: không đọc được giờ {t!r}")
    for e in goc.iter("Exrate"):
        if e.get("CurrencyCode") == ma:
            ban = float((e.get("Sell") or "").replace(",", ""))
            return {luc.date(): ban}, luc.strftime("%H:%M")
    raise RuntimeError("vcb: không có dòng USD")


DOC = {"yahoo": yahoo, "fred": fred, "cnbc": cnbc, "treasury": treasury, "cboe": cboe,
       "nasdaq": nasdaq, "nikkei": nikkei, "wsj": wsj}
TEN_NGUON = {"yahoo": "Yahoo Finance", "fred": "FRED", "vcb": "vietcombank.com.vn", "cnbc": "CNBC",
             "treasury": "treasury.gov", "cboe": "Cboe", "nasdaq": "nasdaq.com", "wsj": "WSJ",
             "nikkei": "indexes.nikkei.co.jp"}
GIAN_CACH = {"yahoo": 1.5, "fred": 0.5, "nasdaq": 1.0}   # giây giữa hai lần gọi cùng nguồn (Yahoo trả 429 khi gọi dồn)


# ---------- gắn nhãn ----------
LICH_SU = {}   # muc → {ngày: số đã lưu} từ quoc-te.csv (để tính % khi nguồn chỉ có số mới nhất, như CNBC)


def pct(chuoi, ngay, khoa=None, muc=None):
    if khoa and (khoa, ngay) in PCT:
        return PCT[(khoa, ngay)]
    truoc = [d for d in chuoi if d < ngay]
    if not truoc and muc in LICH_SU:
        chuoi = {**LICH_SU[muc], ngay: chuoi[ngay]}
        truoc = [d for d in chuoi if d < ngay and (ngay - d).days <= 7]
    if not truoc:
        return None
    c0 = chuoi[max(truoc)]
    return (chuoi[ngay] / c0 - 1) * 100 if c0 else None


def khop(kieu, a, b, pa, pb):
    if kieu == "chi_so":
        if pa is None or pb is None:  # thiếu phiên trước để tính %: so mức điểm, lệch ≤ 0,1%
            return bool(b) and abs(a / b - 1) * 100 <= NGUONG["chi_so"]
        return abs(pa - pb) <= NGUONG["chi_so"] and (pa >= 0) == (pb >= 0)
    if kieu == "loi_suat":
        return abs(a - b) <= NGUONG["loi_suat"] + 1e-9
    if kieu == "gia":
        return abs(a / b - 1) * 100 <= NGUONG["gia"] if b else False
    return a == b


def gan_nhan(muc, kieu, nguon_co, ngay):
    """Như _gan_nhan; lợi suất ghi thay đổi bằng điểm cơ bản (ghi_chu) thay cho %."""
    r = _gan_nhan(muc, kieu, nguon_co, ngay)
    if r and kieu == "loi_suat":
        r["thay_doi_pct"] = None
        s = next(s for l, m, c, s in sorted(nguon_co, key=lambda x: x[2]) if ngay in s)
        truoc = [d for d in s if d < ngay]
        if truoc:
            bp = round((s[ngay] - s[max(truoc)]) * 100)
            r["ghi_chu"] = (f"{bp:+d} điểm cơ bản so với {max(truoc):%d/%m}; " + r["ghi_chu"]).strip("; ")
    return r


def _gan_nhan(muc, kieu, nguon_co, ngay):
    """nguon_co: list (loại, mã, cấp, chuỗi {ngày: số}). Trả về dòng CSV cho (ngày, mục) hoặc None."""
    co = [(l, m, c, s) for l, m, c, s in nguon_co if ngay in s]
    if not co:
        return None
    co.sort(key=lambda x: x[2])  # cấp cao (số nhỏ) trước
    l1, m1, c1, s1 = co[0]
    v1, p1 = s1[ngay], pct(s1, ngay, f"{l1}:{m1}", muc)
    dong = {"ngay": ngay.isoformat(), "muc": muc, "gia_tri": round(v1, 4), "thay_doi_pct": None if p1 is None else round(p1, 2),
            "nguon_1": f"{TEN_NGUON[l1]} {m1}", "gia_tri_1": round(v1, 4), "nguon_2": "", "gia_tri_2": "", "ghi_chu": ""}
    doc_lap = [(l, m, c, s) for l, m, c, s in co[1:] if (muc, l) not in KHAC_DINH_NGHIA and l != l1]
    if c1 == 1:
        dong["nhan"] = "✔"
        dong["ghi_chu"] = "nguồn cấp 1"
        for l2, m2, _, s2 in doc_lap:  # nguồn đối chiếu: chỉ ghi khi khớp, lệch thì ghi chú (số cấp 1 vẫn ✔)
            v2 = s2[ngay]
            if khop(kieu, v1, v2, p1, pct(s2, ngay, f"{l2}:{m2}", muc)):
                dong["nguon_2"], dong["gia_tri_2"] = f"{TEN_NGUON[l2]} {m2}", round(v2, 4)
                break
            dong["ghi_chu"] += f"; {TEN_NGUON[l2]} {m2} lệch ({round(v2, 4)})"
        return dong
    if not doc_lap:
        dong["nhan"] = "◐"
        dong["ghi_chu"] = "một nguồn"
        return dong
    l2, m2, _, s2 = doc_lap[0]
    v2, p2 = s2[ngay], pct(s2, ngay, f"{l2}:{m2}", muc)
    dong["nguon_2"], dong["gia_tri_2"] = f"{TEN_NGUON[l2]} {m2}", round(v2, 4)
    if khop(kieu, v1, v2, p1, p2):
        dong["nhan"] = "✔"
    else:
        # thử nguồn thứ ba trước khi kết luận mâu thuẫn
        for l3, m3, _, s3 in doc_lap[1:]:
            v3, p3 = s3[ngay], pct(s3, ngay, f"{l3}:{m3}", muc)
            if khop(kieu, v1, v3, p1, p3):
                dong["nguon_2"], dong["gia_tri_2"], dong["nhan"] = f"{TEN_NGUON[l3]} {m3}", round(v3, 4), "✔"
                dong["ghi_chu"] = f"{TEN_NGUON[l2]} lệch ({round(v2, 4)})"
                break
        else:
            dong["nhan"] = "✖"
            dong["ghi_chu"] = (f"lệch: % {None if p1 is None else round(p1, 2)} vs {None if p2 is None else round(p2, 2)}"
                               if kieu == "chi_so" else f"lệch: {round(v1, 4)} vs {round(v2, 4)}")
    return dong


# ---------- đọc / ghi file ----------
def doc_csv(path):
    if not os.path.isfile(path):
        return []
    with open(path, newline="", encoding="utf-8") as f:
        return list(csv.DictReader(f))


def ghi_csv(path, rows):
    os.makedirs(os.path.dirname(path) or ".", exist_ok=True)
    with open(path, "w", newline="", encoding="utf-8") as f:
        w = csv.DictWriter(f, fieldnames=COT, extrasaction="ignore")
        w.writeheader()
        w.writerows(rows)


def so_nguon(r):
    return (1 if r.get("nguon_1") else 0) + (1 if r.get("nguon_2") else 0)


def main():
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--thu-muc", required=True)
    ap.add_argument("--bu", type=int, default=10, help="số ngày gần nhất cần ghi/ghi lại (mặc định 10)")
    ap.add_argument("--gioi-han-giay", type=int, default=240, help="giới hạn tổng thời gian tải (giây)")
    a = ap.parse_args()

    bay_gio = dt.datetime.now(dt.timezone.utc)
    bat_dau = (bay_gio - dt.timedelta(days=a.bu + 10)).date()   # thêm 10 ngày để tính % phiên đầu
    tu_ngay = (bay_gio - dt.timedelta(days=a.bu)).date()
    lay_luc = bay_gio.strftime("%Y-%m-%d %H:%M")
    ket_qua_nguon, moi = {}, []
    for r in doc_csv(os.path.join(a.thu_muc, "quoc-te.csv")):
        try:
            LICH_SU.setdefault(r["muc"], {})[dt.date.fromisoformat(r["ngay"])] = float(r["gia_tri"])
        except (KeyError, ValueError):
            continue
    HET_GIO[0] = time.time() + a.gioi_han_giay
    # tải song song mọi (nguồn, mã) một lần
    viec = {f"{l}:{m}": (l, m) for _, _, _, ng in MUC.values() for l, m, _ in ng}

    cache, gio_vcb = {}, [None]

    def mot_nguon(loai):
        """Mỗi nguồn một luồng, gọi lần lượt từng mã (tránh bị chặn vì gọi dồn)."""
        for k, (l, m) in viec.items():
            if l != loai:
                continue
            try:
                if l == "vcb":
                    cache[k], gio_vcb[0] = vcb(m, bat_dau)
                else:
                    cache[k] = DOC[l](m, bat_dau)
            except Exception as e:  # noqa: BLE001 – ghi lỗi từng nguồn, không dừng cả lượt
                ket_qua_nguon[k] = f"LỖI: {str(e)[:160]}"
            time.sleep(GIAN_CACH.get(l, 0))

    with cf.ThreadPoolExecutor(max_workers=8) as ex:
        list(ex.map(mot_nguon, sorted({l for l, _ in viec.values()})))
    gio_vcb = gio_vcb[0]
    for muc, (ten, kieu, (mui, gio, phut), nguon) in MUC.items():
        nguon_co = []
        for loai, ma, cap in nguon:
            k = f"{loai}:{ma}"
            if k not in cache:
                continue
            # bỏ phiên chưa đóng cửa (số đang chạy trong phiên)
            s = {d: v for d, v in cache[k].items() if loai == "vcb" or phien_da_dong(d, mui, gio, phut, bay_gio)}
            nguon_co.append((loai, ma, cap, s))
            ket_qua_nguon[k] = f"ok ({len(s)} ngày, mới nhất {max(s) if s else '—'})"
        ngay_co = sorted({d for _, _, _, s in nguon_co for d in s if d >= tu_ngay})
        for d in ngay_co:
            r = gan_nhan(muc, kieu, nguon_co, d)
            if r:
                if gio_vcb and muc == "usd_vcb_ban":
                    r["ghi_chu"] = f"cập nhật {gio_vcb} giờ Việt Nam; nguồn cấp 1 (trang của chính ngân hàng)"
                r["lay_luc_utc"] = lay_luc
                moi.append(r)

    # gộp với file cũ: dòng mới thay dòng cũ cùng (ngày, mục) trừ khi dòng mới có ít nguồn hơn
    path = os.path.join(a.thu_muc, "quoc-te.csv")
    cu = {(r["ngay"], r["muc"]): r for r in doc_csv(path)}
    thay = them = 0
    for r in moi:
        k = (r["ngay"], r["muc"])
        if k not in cu:
            them += 1
            cu[k] = r
        elif so_nguon(r) >= so_nguon(cu[k]) and any(str(r[c]) != str(cu[k].get(c, "")) for c in COT if c != "lay_luc_utc"):
            thay += 1
            cu[k] = r
    gioi_han = (bay_gio - dt.timedelta(days=GIU_NGAY)).date().isoformat()
    tat_ca = sorted(cu.values(), key=lambda r: (r["ngay"], r["muc"]))
    giu = [r for r in tat_ca if r["ngay"] >= gioi_han]
    cu_qua = [r for r in tat_ca if r["ngay"] < gioi_han]
    for nam in sorted({r["ngay"][:4] for r in cu_qua}):
        pa = os.path.join(a.thu_muc, "luu-tru", f"quoc-te-{nam}.csv")
        old = {(r["ngay"], r["muc"]): r for r in doc_csv(pa)}
        old.update({(r["ngay"], r["muc"]): r for r in cu_qua if r["ngay"][:4] == nam})
        ghi_csv(pa, sorted(old.values(), key=lambda r: (r["ngay"], r["muc"])))
    ghi_csv(path, giu)

    moi_nhat = {}
    for r in giu:
        moi_nhat[r["muc"]] = {k: r[k] for k in ("ngay", "gia_tri", "thay_doi_pct", "nhan")}
    with open(os.path.join(a.thu_muc, "moi-nhat.json"), "w", encoding="utf-8") as f:
        json.dump({"lay_luc_utc": lay_luc, "nguon": ket_qua_nguon, "moi_nhat": moi_nhat}, f, ensure_ascii=False, indent=1)
    loi = [k for k, v in ket_qua_nguon.items() if v.startswith("LỖI")]
    print(f"{lay_luc} UTC: thêm {them} dòng, sửa {thay} dòng, {len(giu)} dòng trong file; nguồn lỗi: {', '.join(loi) or 'không'}")
    for k, v in ket_qua_nguon.items():
        print(f"  {k}: {v}")
    # chỉ báo lỗi (mã 1) khi KHÔNG nguồn nào đọc được
    return 1 if len(loi) == len(ket_qua_nguon) else 0


if __name__ == "__main__":
    sys.exit(main())
