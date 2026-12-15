#!/usr/bin/env python3
"""Bản tin sáng chứng khoán – mọi con số do script này tính, mô hình chỉ viết lời.

Lệnh:
  thieu     --lich lich.json            -> các phiên còn thiếu trong dữ liệu giá
  nap       --vnd vnd.json              -> kiểm tra số VND rồi nối vào CSV (dừng nếu sai)
  phan-tich                             -> chỉ báo, dự báo 6 phiên, chấm dự báo cũ, biểu đồ, tom-tat.json

Chung:
  --data  thư mục CSV giá (mặc định vimo/gia: nhánh du-lieu trên GitHub)
  --cau-hinh  cau-hinh.json (mã theo dõi, mã vẽ biểu đồ, vị thế) lấy từ Project
  --out   thư mục ghi kết quả (mặc định ./ra)

File vnd.json: danh sách các lần gọi công cụ VND, kết quả DÁN NGUYÊN VĂN:
  [{"cong_cu": "get_stock_price_by_date", "tham_so": {"code": "MBB,TCB", "date": "2026-12-11"},
    "ket_qua": {...nguyên văn...}}, ...]
Công cụ dùng được: get_trading_calendar, get_stock_price_by_date, get_latest_stock_price,
get_vnmarket_prices (mỗi chỉ số một lần gọi), get_foreign_trading, get_change_prices.

Mã thoát: 0 = ổn; 2 = DỪNG (giá sai hoặc thiếu); 3 = không có phiên mới; 1 = lỗi dùng lệnh.
"""
import argparse
import csv
import datetime as dt
import glob
import json
import math
import os
import sys

CHI_SO = ["VNINDEX", "VN30"]
COT = ["date", "open", "high", "low", "close", "volume"]
TZ_VN = dt.timezone(dt.timedelta(hours=7))
SO_PHIEN_DU_BAO = 6


# ---------- tiện ích ----------
def bao_loi(msg, ma=1):
    print(json.dumps({"loi": msg}, ensure_ascii=False))
    sys.exit(ma)


def so_vn(x, le=2):
    """1660.1 -> '1.660,10' kiểu Việt Nam."""
    if x is None or (isinstance(x, float) and math.isnan(x)):
        return "–"
    s = f"{abs(x):,.{le}f}".replace(",", "_").replace(".", ",").replace("_", ".")
    return ("−" if x < 0 else "") + s


def pt_vn(x, le=2):
    if x is None:
        return "–"
    dau = "+" if x > 0 else ("−" if x < 0 else "")
    return dau + so_vn(abs(x), le) + "%"


def ngay_vn(d):
    return f"{d[8:10]}/{d[5:7]}"


def tim_file(data, ten):
    """Tìm file theo tên trong thư mục dữ liệu (Project gắn với tên phẳng claude_..._ten)."""
    ung = [os.path.join(data, ten)] + sorted(glob.glob(os.path.join(data, f"*_{ten}")))
    for p in ung:
        if os.path.exists(p):
            return p
    return None


def doc_csv(p):
    rows = []
    if not p:
        return rows
    with open(p, newline="", encoding="utf-8") as f:
        for r in csv.DictReader(f):
            try:
                rows.append({"date": r["date"][:10], **{k: float(r[k]) for k in COT[1:5]},
                             "volume": float(r["volume"] or 0)})
            except (KeyError, ValueError):
                continue
    rows.sort(key=lambda r: r["date"])
    return rows


def ghi_csv(p, rows):
    with open(p, "w", newline="", encoding="utf-8") as f:
        w = csv.writer(f)
        w.writerow(COT)
        for r in rows:
            w.writerow([r["date"]] + [round(r[k], 4) for k in COT[1:5]] + [int(round(r["volume"]))])


CAU_HINH = None  # đường dẫn từ --cau-hinh (file lấy từ Project, vì có vị thế riêng tư)


def cau_hinh(data):
    p = CAU_HINH if CAU_HINH and os.path.exists(CAU_HINH) else tim_file(data, "cau-hinh.json")
    if not p:
        return {"ma": ["MBB", "TCB", "CTG", "HPG"], "bieu_do": ["MBB", "TCB"], "nam_giu": {}}
    with open(p, encoding="utf-8") as f:
        return json.load(f)


def doc_vnd(p):
    with open(p, encoding="utf-8") as f:
        goi = json.load(f)
    if not isinstance(goi, list):
        bao_loi("vnd.json phải là danh sách các lần gọi công cụ")
    return goi


def ten_cc(g):
    return g.get("cong_cu", "").split("__")[-1]


def danh_sach(kq):
    """Rút danh sách bản ghi từ kết quả VND (có lúc data.data, có lúc data)."""
    if isinstance(kq, str):
        kq = json.loads(kq)
    d = kq.get("data", kq) if isinstance(kq, dict) else kq
    if isinstance(d, dict) and "data" in d:
        d = d["data"]
    return d if isinstance(d, list) else [d]


def thong_bao_vnd(goi):
    tu = ("message", "notice", "warning", "deprecat", "maintenance", "thong_bao")
    ra = []
    for g in goi:
        kq = g.get("ket_qua")
        if isinstance(kq, dict):
            for k, v in kq.items():
                if any(t in k.lower() for t in tu) and v:
                    ra.append(f"{ten_cc(g)}: {v}")
    return ra


# ---------- lệnh thieu ----------
def lenh_thieu(a):
    goi = doc_vnd(a.lich) if a.lich.endswith(".json") else []
    ngay = []
    for g in goi:
        if ten_cc(g) == "get_trading_calendar":
            ngay += [r["date"] for r in danh_sach(g["ket_qua"]) if not r.get("holiday")]
    if not ngay:
        bao_loi("không đọc được lịch giao dịch VND", 2)
    vni = doc_csv(tim_file(a.data, "VNINDEX.csv"))
    if not vni:
        bao_loi("không thấy VNINDEX.csv trong " + a.data, 2)
    cuoi = vni[-1]["date"]
    bay_gio = dt.datetime.now(TZ_VN)
    hom_nay = bay_gio.strftime("%Y-%m-%d")
    xong_phien = bay_gio.hour * 60 + bay_gio.minute >= 15 * 60 + 30
    thieu = sorted(d for d in set(ngay) if d > cuoi and (d < hom_nay or (d == hom_nay and xong_phien)))
    da_xong = sorted(d for d in set(ngay) if d < hom_nay or (d == hom_nay and xong_phien))
    moi_nhat = da_xong[-1] if da_xong else cuoi
    p_db = tim_file(a.data, "du-bao.csv")
    da_co = False
    if p_db:
        with open(p_db, newline="", encoding="utf-8") as f:
            da_co = any(r.get("ngay") == moi_nhat for r in csv.DictReader(f))
    ra = {"du_lieu_den": cuoi, "phien_moi_nhat": moi_nhat, "thieu": thieu,
          "da_co_ban_tin_phien_nay": da_co, "hom_nay": hom_nay,
          "thu": ["T2", "T3", "T4", "T5", "T6", "T7", "CN"][bay_gio.weekday()]}
    print(json.dumps(ra, ensure_ascii=False))


# ---------- lệnh nap ----------
def kiem_co_phieu(r, ngay):
    loi = []
    try:
        o, h, l, c = (float(r[k]) for k in ("adOpen", "adHigh", "adLow", "adClose"))
        b, chg, pct = float(r["basicPrice"]), float(r["adChange"]), float(r["pctChange"])
        san, tran = float(r["floorPrice"]), float(r["ceilingPrice"])
        vol, val = float(r["nmVolume"]), float(r["nmValue"])
    except (KeyError, TypeError, ValueError) as e:
        return [f"{r.get('code')} {ngay}: thiếu trường {e}"]
    if not (l <= min(o, c) + 1e-9 and h >= max(o, c) - 1e-9):
        loi.append("thấp/cao không bao mở/đóng")
    if not (san - 1e-9 <= c <= tran + 1e-9):
        loi.append(f"đóng cửa {c} ngoài biên độ {san}–{tran}")
    if abs(c - b - chg) > 0.011:
        loi.append(f"đóng {c} − tham chiếu {b} ≠ thay đổi {chg}")
    if b > 0 and abs(chg / b * 100 - pct) > 0.06:
        loi.append(f"% thay đổi {pct} không khớp {chg}/{b}")
    if vol > 0:
        tb = val / vol / 1000
        if not (l * 0.995 <= tb <= h * 1.005):
            loi.append(f"giá bình quân {tb:.3f} ngoài khoảng thấp–cao")
    return [f"{r.get('code')} {ngay}: {x}" for x in loi]


def kiem_chi_so(ma, r, ngay, dong_truoc):
    loi = []
    try:
        o, h, l, c = (float(r[k]) for k in ("open", "high", "low", "close"))
        chg, pct = float(r["change"]), float(r["pctChange"])
    except (KeyError, TypeError, ValueError) as e:
        return [f"{ma} {ngay}: thiếu trường {e}"]
    if r.get("date") and r["date"][:10] != ngay:
        loi.append(f"VND trả ngày {r['date']} thay vì {ngay}")
    if not (l <= min(o, c) + 0.01 and h >= max(o, c) - 0.01):
        loi.append("thấp/cao không bao mở/đóng")
    if dong_truoc is not None:
        if abs(c - dong_truoc - chg) > 0.06:
            loi.append(f"đóng {c} − phiên trước {dong_truoc} ≠ thay đổi {chg}")
        if abs((c / dong_truoc - 1) * 100 - pct) > 0.02:
            loi.append(f"% thay đổi {pct} không khớp")
    return [f"{ma} {ngay}: {x}" for x in loi]


def lenh_nap(a):
    ch = cau_hinh(a.data)
    ma = ch["ma"]
    goi = doc_vnd(a.vnd)
    os.makedirs(a.out, exist_ok=True)
    loi, ghi_chu = [], []

    gia = {m: doc_csv(tim_file(a.data, f"{m}.csv")) for m in ma + CHI_SO}
    for m, rows in gia.items():
        if not rows:
            loi.append(f"không thấy lịch sử {m}.csv")

    # gom dữ liệu VND
    cp, cs, moi_nhat, kn, hh = {}, {}, {}, {}, []
    for g in goi:
        t, ts, kq = ten_cc(g), g.get("tham_so", {}), g.get("ket_qua")
        if t == "get_stock_price_by_date":
            for r in danh_sach(kq):
                cp.setdefault(ts["date"], {})[r["code"]] = r
        elif t == "get_vnmarket_prices":
            ds = danh_sach(kq)
            if len(ds) != 1:
                loi.append(f"get_vnmarket_prices {ts}: phải gọi mỗi chỉ số một lần (nhận {len(ds)} dòng)")
                continue
            cs.setdefault(ts["date"], {})[ts["code_str"].strip().upper()] = ds[0]
        elif t == "get_latest_stock_price":
            for r in danh_sach(kq):
                moi_nhat[r["code"]] = r
        elif t == "get_foreign_trading":
            for r in danh_sach(kq):
                if r.get("code") == "VNINDEX":
                    kn[r["tradingDate"][:10]] = r
        elif t == "get_change_prices":
            hh += danh_sach(kq)

    ngay_moi = sorted(set(cp) | set(cs))
    if not ngay_moi:
        bao_loi("vnd.json không có phiên giá nào", 2)

    for ngay in ngay_moi:
        for m in ma:
            r = cp.get(ngay, {}).get(m)
            if not r:
                loi.append(f"{m} {ngay}: VND không trả giá")
                continue
            loi += kiem_co_phieu(r, ngay)
            truoc = [x for x in gia[m] if x["date"] < ngay]
            if truoc and ngay > gia[m][-1]["date"]:
                dong = truoc[-1]["close"]
                b = float(r["basicPrice"])
                if abs(b - dong) > 0.011:
                    tl = b / dong
                    if 0.5 <= tl < 1:
                        for x in gia[m]:
                            for k in COT[1:5]:
                                x[k] *= tl
                            x["volume"] /= tl
                        ghi_chu.append(f"{m} {ngay}: có sự kiện quyền, điều chỉnh lịch sử theo tỷ lệ "
                                       f"{tl:.4f} (tham chiếu {b} so với đóng cửa trước {dong})")
                    else:
                        loi.append(f"{m} {ngay}: tham chiếu {b} lệch đóng cửa phiên trước {dong} "
                                   f"(tỷ lệ {tl:.3f}) – không tự xử lý")
            if not any(x["date"] == ngay for x in gia[m]):
                gia[m].append({"date": ngay, "open": float(r["adOpen"]), "high": float(r["adHigh"]),
                               "low": float(r["adLow"]), "close": float(r["adClose"]),
                               "volume": float(r["nmVolume"])})
                gia[m].sort(key=lambda x: x["date"])
        for m in CHI_SO:
            r = cs.get(ngay, {}).get(m)
            if not r:
                loi.append(f"{m} {ngay}: VND không trả chỉ số")
                continue
            truoc = [x for x in gia[m] if x["date"] < ngay]
            loi += kiem_chi_so(m, r, ngay, truoc[-1]["close"] if truoc else None)
            if not any(x["date"] == ngay for x in gia[m]):
                gia[m].append({"date": ngay, "open": float(r["open"]), "high": float(r["high"]),
                               "low": float(r["low"]), "close": float(r["close"]),
                               "volume": float(r.get("accumulatedVol") or 0)})
                gia[m].sort(key=lambda x: x["date"])

    # đối chiếu nguồn thứ hai cho phiên mới nhất
    cuoi = ngay_moi[-1]
    for m in ma:
        r1, r2 = cp.get(cuoi, {}).get(m), moi_nhat.get(m)
        if not r2:
            loi.append(f"{m}: thiếu get_latest_stock_price để đối chiếu phiên {cuoi}")
            continue
        if r2.get("date", "")[:10] != cuoi:
            ghi_chu.append(f"{m}: giá mới nhất VND là ngày {r2.get('date')}, không đối chiếu được phiên {cuoi}")
            continue
        for k in ("adOpen", "adHigh", "adLow", "adClose", "nmVolume"):
            if r1 and abs(float(r1[k]) - float(r2[k])) > 1e-6:
                loi.append(f"{m} {cuoi}: {k} lệch giữa hai lệnh VND ({r1[k]} và {r2[k]})")

    # khối ngoại
    kn_ra = {}
    for ngay, r in kn.items():
        try:
            mua, ban, rong = float(r["buyVal"]), float(r["sellVal"]), float(r["netVal"])
        except (KeyError, ValueError):
            loi.append(f"khối ngoại {ngay}: thiếu trường")
            continue
        if abs(mua - ban - rong) > 1e7:
            loi.append(f"khối ngoại {ngay}: mua − bán ≠ ròng")
            continue
        kn_ra[ngay] = {"mua_ty": round(mua / 1e9, 2), "ban_ty": round(ban / 1e9, 2), "rong_ty": round(rong / 1e9, 2)}
    for ngay in ngay_moi:
        if ngay not in kn_ra:
            ghi_chu.append(f"khối ngoại HOSE {ngay}: VND không trả (⊘)")

    # hàng hóa: chỉ nhận giá > 0 và cập nhật trong 4 ngày
    hh_ra = []
    for r in hh:
        try:
            gia_hh, cn = float(r.get("price") or 0), r.get("lastUpdated", "")[:10]
            tuoi = (dt.date.fromisoformat(cuoi) - dt.date.fromisoformat(cn)).days
        except (ValueError, TypeError):
            continue
        if gia_hh > 0 and tuoi <= 4:
            hh_ra.append({"ma": r["code"], "ten": r.get("name"), "gia": gia_hh,
                          "thay_doi_pt": round(float(r.get("changePct") or 0), 2), "cap_nhat": cn})
        else:
            ghi_chu.append(f"{r.get('name') or r.get('code')}: VND trả giá {gia_hh} cập nhật {cn} – bỏ (⊘)")

    ket = {"phien_moi": ngay_moi, "loi": loi, "ghi_chu": ghi_chu, "thong_bao_vnd": thong_bao_vnd(goi),
           "khoi_ngoai": kn_ra, "hang_hoa": hh_ra}
    with open(os.path.join(a.out, "nap.json"), "w", encoding="utf-8") as f:
        json.dump(ket, f, ensure_ascii=False, indent=1)
    if loi:
        ket["dung"] = True
        print(json.dumps(ket, ensure_ascii=False))
        sys.exit(2)

    for m, rows in gia.items():
        ghi_csv(os.path.join(a.out, f"{m}.csv"), rows)
    # nối khối ngoại vào von-ngoai.csv (giữ nguyên các cột cũ)
    p_vn = tim_file(a.data, "von-ngoai.csv")
    if p_vn:
        with open(p_vn, newline="", encoding="utf-8") as f:
            dr = csv.DictReader(f)
            cot, dong = dr.fieldnames, list(dr)
        co = {d["date"] for d in dong}
        for ngay in sorted(kn_ra):
            if ngay not in co:
                moi = {c: "" for c in cot}
                moi.update({"date": ngay, "kn_rong_hose_ty": f"{kn_ra[ngay]['rong_ty']:.2f}",
                            "nguon": f"kn ✔ VND MCP (mua {kn_ra[ngay]['mua_ty']}, bán {kn_ra[ngay]['ban_ty']} tỷ)"})
                dong.append(moi)
        with open(os.path.join(a.out, "von-ngoai.csv"), "w", newline="", encoding="utf-8") as f:
            w = csv.DictWriter(f, fieldnames=cot)
            w.writeheader()
            w.writerows(dong)
    print(json.dumps(ket, ensure_ascii=False))


# ---------- lệnh phan-tich ----------
def ema(xs, n):
    k, e, ra = 2 / (n + 1), None, []
    for x in xs:
        e = x if e is None else x * k + e * (1 - k)
        ra.append(e)
    return ra


def rsi(c, n=14):
    if len(c) <= n:
        return None
    g = [max(c[i] - c[i - 1], 0) for i in range(1, len(c))]
    l = [max(c[i - 1] - c[i], 0) for i in range(1, len(c))]
    ag, al = sum(g[:n]) / n, sum(l[:n]) / n
    for i in range(n, len(g)):
        ag, al = (ag * (n - 1) + g[i]) / n, (al * (n - 1) + l[i]) / n
    return 100.0 if al == 0 else 100 - 100 / (1 + ag / al)


def tb(xs):
    return sum(xs) / len(xs) if xs else None


def do_lech(xs):
    m = tb(xs)
    return math.sqrt(sum((x - m) ** 2 for x in xs) / (len(xs) - 1)) if len(xs) > 1 else None


def phan_vi(xs, q):
    s = sorted(xs)
    i = (len(s) - 1) * q
    lo, hi = math.floor(i), math.ceil(i)
    return s[lo] + (s[hi] - s[lo]) * (i - lo)


def du_bao(rows, so_phien=SO_PHIEN_DU_BAO, cua_so=750):
    """Vùng giá sau `so_phien` phiên: phân phối lợi suất lịch sử đã chuẩn hóa theo biến động 20 phiên."""
    c = [r["close"] for r in rows]
    lr = [math.log(c[i] / c[i - 1]) for i in range(1, len(c))]
    if len(lr) < 300:
        return None
    ma50 = [None] * len(c)
    for i in range(49, len(c)):
        ma50[i] = tb(c[i - 49:i + 1])
    z_all, z_cung = [], []
    xu_nay = c[-1] > ma50[-1]
    bat_dau = max(21, len(c) - cua_so - so_phien)
    for t in range(bat_dau, len(c) - so_phien):
        s = do_lech(lr[t - 20:t])
        if not s:
            continue
        z = math.log(c[t + so_phien] / c[t]) / (s * math.sqrt(so_phien))
        z_all.append(z)
        if ma50[t] is not None and (c[t] > ma50[t]) == xu_nay:
            z_cung.append(z)
    mau = z_cung if len(z_cung) >= 150 else z_all
    s_nay = do_lech(lr[-20:])
    k = s_nay * math.sqrt(so_phien)
    gia = c[-1]
    return {"p10": gia * math.exp(phan_vi(mau, 0.10) * k), "p50": gia * math.exp(phan_vi(mau, 0.50) * k),
            "p90": gia * math.exp(phan_vi(mau, 0.90) * k),
            "p_tang": sum(1 for z in mau if z > 0) / len(mau), "so_mau": len(mau),
            "dieu_kien": ("trên" if xu_nay else "dưới") + " MA50" if mau is z_cung else "toàn bộ",
            "bien_dong_ngay_pt": s_nay * 100}


def chi_bao(rows):
    c = [r["close"] for r in rows]
    v = [r["volume"] for r in rows]
    macd = [a - b for a, b in zip(ema(c, 12), ema(c, 26))]
    sig = ema(macd, 9)
    nam = rows[-250:]
    chuoi, dau = 0, 0
    for i in range(len(c) - 1, 0, -1):
        d = (c[i] > c[i - 1]) - (c[i] < c[i - 1])
        if d == 0 or (dau and d != dau):
            break
        dau, chuoi = d, chuoi + 1
    return {
        "ma20": tb(c[-20:]), "ma50": tb(c[-50:]), "ma200": tb(c[-200:]) if len(c) >= 200 else None,
        "rsi14": rsi(c), "macd_hist": macd[-1] - sig[-1], "macd_hist_truoc": macd[-2] - sig[-2],
        "kl_so_tb20": v[-1] / tb(v[-21:-1]) if tb(v[-21:-1]) else None,
        "ho_tro_20p": min(r["low"] for r in rows[-20:]), "khang_cu_20p": max(r["high"] for r in rows[-20:]),
        "dinh_52t": max(r["high"] for r in nam), "day_52t": min(r["low"] for r in nam),
        "chuoi_phien": chuoi * dau,
    }


def cham_du_bao(du_bao_rows, gia):
    """Điền kết quả cho các dự báo đã đủ 6 phiên."""
    for d in du_bao_rows:
        if d.get("gia_thuc"):
            continue
        rows = gia.get(d["ma"])
        if not rows:
            continue
        sau = [r for r in rows if r["date"] > d["ngay"]]
        if len(sau) >= SO_PHIEN_DU_BAO:
            r = sau[SO_PHIEN_DU_BAO - 1]
            d["ngay_den_han"], d["gia_thuc"] = r["date"], f"{r['close']:.2f}"
            d["trong_vung"] = "1" if float(d["p10"]) <= r["close"] <= float(d["p90"]) else "0"
            d["tang_thuc"] = "1" if r["close"] > float(d["gia"]) else "0"
    da = [d for d in du_bao_rows if d.get("gia_thuc")][-40:]
    if not da:
        return None
    return {"so_du_bao": len(da), "trong_vung": sum(int(d["trong_vung"]) for d in da),
            "brier": sum((float(d["p_tang"]) - int(d["tang_thuc"])) ** 2 for d in da) / len(da)}


def ve_bieu_do(gia, ma_list, p_out):
    import matplotlib
    matplotlib.use("Agg")
    import matplotlib.pyplot as plt
    import matplotlib.ticker  # noqa: F401
    fig, axes = plt.subplots(len(ma_list), 1, figsize=(7, 3.6 * len(ma_list)), dpi=150)
    axes = axes if len(ma_list) > 1 else [axes]
    for ax, m in zip(axes, ma_list):
        rows = gia[m]
        s = rows[-SO_PHIEN_DU_BAO:]
        truoc = rows[-SO_PHIEN_DU_BAO - 1]["close"]
        ma20 = [tb([r["close"] for r in rows[:len(rows) - SO_PHIEN_DU_BAO + i + 1][-20:]]) for i in range(len(s))]
        for i, r in enumerate(s):
            # màu theo bảng điện VN: so với giá đóng cửa phiên trước
            pt = (r["close"] / truoc - 1) * 100
            mau = "#1a9850" if pt > 0.005 else ("#d73027" if pt < -0.005 else "#c49000")
            ax.vlines(i, r["low"], r["high"], color=mau, lw=1.2)
            ax.bar(i, max(abs(r["close"] - r["open"]), 0.01), bottom=min(r["open"], r["close"]),
                   color=mau, width=0.55)
            ax.annotate(f"{so_vn(r['close'])}\n{pt_vn(pt, 1)}", (i, r["high"]), textcoords="offset points",
                        xytext=(0, 6), ha="center", fontsize=8.5, color=mau, zorder=5,
                        bbox=dict(boxstyle="round,pad=0.15", fc="white", ec="none", alpha=0.85))
            truoc = r["close"]
        ax.plot(range(len(s)), ma20, ls="--", color="#555", lw=1, label="MA20", zorder=1)
        thap, cao = min(r["low"] for r in s), max(r["high"] for r in s)
        le = (cao - thap) * 0.35 or 0.2
        ax.set_ylim(thap - le * 0.4, cao + le)
        ax.set_xticks(range(len(s)), [ngay_vn(r["date"]) for r in s])
        ax.set_ylabel("Giá (nghìn đồng)")
        ax.yaxis.set_major_formatter(matplotlib.ticker.FuncFormatter(lambda y, _: so_vn(y)))
        ax.set_title(f"{m} – {len(s)} phiên gần nhất (giá đóng cửa, % so với phiên trước)\n"
                     "xanh: tăng · đỏ: giảm · vàng: đứng giá; thân nến từ giá mở đến giá đóng", fontsize=9.5)
        ax.grid(axis="y", alpha=0.3)
        ax.legend(loc="lower left", fontsize=8, frameon=False)
    fig.tight_layout()
    fig.savefig(p_out)
    plt.close(fig)


VI_MO = {  # mục trong quoc-te.csv (nhánh du-lieu) -> (tên, kiểu, cột trong von-ngoai.csv)
    "sp500": ("S&P 500", "chi_so", None), "nasdaq": ("Nasdaq", "chi_so", None),
    "ust10y": ("Lợi suất Mỹ 10 năm", "loi_suat", "ust10y"), "ust2y": ("Lợi suất Mỹ 2 năm", "loi_suat", "ust2y"),
    "dxy": ("DXY", "gia", "dxy"), "vix": ("VIX", "gia", "vix"),
    "usd_vcb_ban": ("Giá bán USD Vietcombank", "dong", "usd_vnd_nh_ban"),
}


def doc_vi_mo(p, phien, so_ngay=5):
    """Số vĩ mô mới nhất từng mục; bỏ số cũ hơn `so_ngay` ngày so với phiên, số ✖ hoặc giá trị ≤ 0."""
    if not p or not os.path.exists(p):
        return {}, ["số vĩ mô: không có file quoc-te.csv (⊘)"]
    with open(p, newline="", encoding="utf-8") as f:
        rows = [r for r in csv.DictReader(f) if r.get("muc") in VI_MO]
    theo = {}
    for r in rows:
        theo.setdefault(r["muc"], []).append(r)
    han = (dt.date.fromisoformat(phien) - dt.timedelta(days=so_ngay)).isoformat()
    ra, ghi = {}, []
    for muc, (ten, kieu, _) in VI_MO.items():
        ds = sorted(theo.get(muc, []), key=lambda r: r["ngay"])
        if not ds:
            ghi.append(f"{ten}: chưa có số (⊘)")
            continue
        r = ds[-1]
        try:
            v = float(r["gia_tri"])
        except ValueError:
            v = 0
        if r["ngay"] < han or v <= 0 or r.get("nhan") == "✖":
            ghi.append(f"{ten}: số mới nhất ngày {ngay_vn(r['ngay'])} {r.get('nhan', '')} – không dùng (⊘)")
            continue
        muc_ra = {"ten": ten, "ngay": r["ngay"], "gia_tri": v, "nhan": r.get("nhan") or "◐",
                  "nguon": r.get("nguon_1", "")}
        if kieu == "loi_suat" and len(ds) > 1:
            try:
                muc_ra["thay_doi_dcb"] = round((v - float(ds[-2]["gia_tri"])) * 100)
            except ValueError:
                pass
        elif r.get("thay_doi_pct"):
            try:
                muc_ra["thay_doi_pct"] = float(r["thay_doi_pct"])
            except ValueError:
                pass
        ra[muc] = muc_ra
    return ra, ghi


def cau_vi_mo(vm):
    """Các câu vĩ mô đã định dạng sẵn cho bản tin."""
    def mo_ta(m, le=2):
        x = vm[m]
        if "thay_doi_dcb" in x:
            d = x["thay_doi_dcb"]
            tang = f"{'+' if d > 0 else '−'}{abs(d)} điểm cơ bản" if d else "đi ngang"
            return f"{so_vn(x['gia_tri'])}% ({tang}) {x['nhan']}"
        pt = f" ({pt_vn(x['thay_doi_pct'])})" if "thay_doi_pct" in x else ""
        return f"{so_vn(x['gia_tri'], le)}{pt} {x['nhan']}"
    cau = []
    if "sp500" in vm or "nasdaq" in vm:
        ngay = max(vm[m]["ngay"] for m in ("sp500", "nasdaq") if m in vm)
        cau.append(f"Mỹ phiên {ngay_vn(ngay)}: " + ", ".join(
            f"{vm[m]['ten']} {mo_ta(m)}" for m in ("sp500", "nasdaq") if m in vm))
    if "ust10y" in vm or "ust2y" in vm:
        cau.append("Lợi suất Mỹ: " + ", ".join(
            f"{'10 năm' if m == 'ust10y' else '2 năm'} {mo_ta(m)}" for m in ("ust10y", "ust2y") if m in vm)
            + f" (phiên {ngay_vn(vm.get('ust10y', vm.get('ust2y'))['ngay'])})")
    if "dxy" in vm or "vix" in vm:
        cau.append("; ".join(f"{vm[m]['ten']} {mo_ta(m)} ({ngay_vn(vm[m]['ngay'])})" for m in ("dxy", "vix") if m in vm))
    if "usd_vcb_ban" in vm:
        x = vm["usd_vcb_ban"]
        pt = f" ({pt_vn(x['thay_doi_pct'])})" if "thay_doi_pct" in x else ""
        cau.append(f"USD Vietcombank bán ra {so_vn(x['gia_tri'], 0)} đồng{pt} {x['nhan']} ({ngay_vn(x['ngay'])})")
    return cau


def lenh_phan_tich(a):
    os.makedirs(a.out, exist_ok=True)
    ch = cau_hinh(a.data)
    ma = ch["ma"]
    tim = lambda ten: (os.path.join(a.out, ten) if os.path.exists(os.path.join(a.out, ten))
                       else tim_file(a.data, ten))
    gia = {m: doc_csv(tim(f"{m}.csv")) for m in ma + CHI_SO}
    for m, rows in gia.items():
        if len(rows) < 300:
            bao_loi(f"{m}: lịch sử quá ngắn ({len(rows)} phiên)", 2)
    cuoi = gia["VNINDEX"][-1]["date"]
    for m in ma:
        if gia[m][-1]["date"] != cuoi:
            bao_loi(f"{m}: dữ liệu đến {gia[m][-1]['date']}, chỉ số đến {cuoi}", 2)

    # phiên kể từ bản tin trước
    p_db = tim("du-bao.csv")
    db_rows, db_cot = [], ["ngay", "ma", "gia", "p10", "p50", "p90", "p_tang", "ngay_den_han", "gia_thuc",
                           "trong_vung", "tang_thuc"]
    if p_db:
        with open(p_db, newline="", encoding="utf-8") as f:
            db_rows = list(csv.DictReader(f))
    ngay_truoc = max((d["ngay"] for d in db_rows), default=None)
    so_phien_moi = len([r for r in gia["VNINDEX"] if ngay_truoc and r["date"] > ngay_truoc]) or 1

    nap = {}
    if os.path.exists(os.path.join(a.out, "nap.json")):
        with open(os.path.join(a.out, "nap.json"), encoding="utf-8") as f:
            nap = json.load(f)

    tt = {}
    for m in CHI_SO:
        r = gia[m]
        tt[m] = {"dong": so_vn(r[-1]["close"]), "pt": pt_vn((r[-1]["close"] / r[-2]["close"] - 1) * 100),
                 "pt_tu_ban_tin_truoc": pt_vn((r[-1]["close"] / r[-1 - so_phien_moi]["close"] - 1) * 100),
                 "kl_trieu_cp": so_vn(r[-1]["volume"] / 1e6, 1)}
    kn = nap.get("khoi_ngoai", {})
    kn_cuoi = kn.get(cuoi)
    kn_5 = None
    p_vn = tim("von-ngoai.csv")
    if p_vn:
        with open(p_vn, newline="", encoding="utf-8") as f:
            dv = [d for d in csv.DictReader(f) if d.get("kn_rong_hose_ty")]
        dv = {d["date"]: float(d["kn_rong_hose_ty"]) for d in dv}
        gan = [dv[r["date"]] for r in gia["VNINDEX"][-5:] if r["date"] in dv]
        if len(gan) == 5:
            kn_5 = so_vn(sum(gan), 0)
    thi_truong = {"phien": cuoi, "so_phien_tu_ban_tin_truoc": so_phien_moi, "chi_so": tt,
                  "khoi_ngoai_hose_ty": ({k: so_vn(v, 0) for k, v in kn_cuoi.items()} if kn_cuoi else "⊘ VND không trả"),
                  "khoi_ngoai_5_phien_ty": kn_5 or "⊘"}

    cp, moi_db = {}, []
    for m in ma:
        rows = gia[m]
        c = rows[-1]["close"]
        cb = chi_bao(rows)
        db = du_bao(rows)
        muc = {
            "dong": so_vn(c), "pt": pt_vn((c / rows[-2]["close"] - 1) * 100),
            "pt_tu_ban_tin_truoc": pt_vn((c / rows[-1 - so_phien_moi]["close"] - 1) * 100),
            "cao_thap_phien": f"{so_vn(rows[-1]['low'])}–{so_vn(rows[-1]['high'])}",
            "kl_so_voi_tb20": so_vn(cb["kl_so_tb20"]) + " lần" if cb["kl_so_tb20"] else "–",
            "vi_tri": {k: ("trên" if c > cb[k] else "dưới") + f" {k.upper()} {so_vn(cb[k])}"
                       for k in ("ma20", "ma50", "ma200") if cb[k]},
            "rsi14": so_vn(cb["rsi14"], 0),
            "macd": ("histogram " + ("dương" if cb["macd_hist"] > 0 else "âm") + ", "
                     + ("mở rộng" if abs(cb["macd_hist"]) > abs(cb["macd_hist_truoc"]) else "thu hẹp")),
            "ho_tro_20p": so_vn(cb["ho_tro_20p"]), "khang_cu_20p": so_vn(cb["khang_cu_20p"]),
            "cach_dinh_52t": pt_vn((c / cb["dinh_52t"] - 1) * 100, 1),
            "chuoi_phien": (f"{abs(cb['chuoi_phien'])} phiên " + ("tăng" if cb["chuoi_phien"] > 0 else "giảm")
                            + " liên tiếp") if cb["chuoi_phien"] else "đứng giá",
        }
        if db:
            muc["du_bao_6_phien"] = {
                "vung_80": f"{so_vn(db['p10'])}–{so_vn(db['p90'])}", "trung_vi": so_vn(db["p50"]),
                "xs_tang": f"{db['p_tang'] * 100:.0f}%", "bien_dong_ngay": f"{so_vn(db['bien_dong_ngay_pt'], 1)}%",
                "co_so": f"{db['so_mau']} mẫu 6 phiên trong 3 năm, điều kiện giá {db['dieu_kien']}"}
            moi_db.append({"ngay": cuoi, "ma": m, "gia": f"{c:.2f}", "p10": f"{db['p10']:.2f}",
                           "p50": f"{db['p50']:.2f}", "p90": f"{db['p90']:.2f}", "p_tang": f"{db['p_tang']:.3f}"})
        ng = ch.get("nam_giu", {}).get(m)
        if ng and ng.get("gia_von"):
            lai = (c / ng["gia_von"] - 1) * 100
            muc["vi_the"] = (f"{ng['so_luong']:,} cp giá vốn {so_vn(ng['gia_von'])}: {pt_vn(lai)} "
                             f"({so_vn((c - ng['gia_von']) * ng['so_luong'], 0)} nghìn đồng)").replace(",", ".", 1)
        cp[m] = muc

    # số vĩ mô (GitHub Actions ghi vào nhánh du-lieu) + Brent/vàng của VND, ghi bổ sung vào von-ngoai.csv
    vm, ghi_vm = doc_vi_mo(a.quoc_te, cuoi)
    if p_vn:
        with open(p_vn, newline="", encoding="utf-8") as f:
            dr = csv.DictReader(f)
            cot_vn, dong_vn = dr.fieldnames, list(dr)
        dong = next((d for d in dong_vn if d["date"] == cuoi), None)
        if dong is None:
            dong = {c: "" for c in cot_vn}
            dong["date"] = cuoi
            dong_vn.append(dong)
        them = []
        for muc, (_, _, cot) in VI_MO.items():
            if cot and muc in vm and not dong.get(cot):
                dong[cot] = f"{vm[muc]['gia_tri']:g}"
                them.append(f"{cot} {vm[muc]['nhan']} {vm[muc]['nguon']} ngày {vm[muc]['ngay']}")
        for h in nap.get("hang_hoa", []):
            cot = {"GEN1ST_BRENT_OIL": "brent", "SPOT_GOLDS": "vang"}.get(h["ma"])
            if cot and cot in dong and not dong.get(cot):
                dong[cot] = f"{h['gia']:g}"
                them.append(f"{cot} ◐ VND cập nhật {h['cap_nhat']}")
        if them:
            dong["nguon"] = (dong.get("nguon", "") + "; vĩ mô: " + ", ".join(them)).lstrip("; ")
        with open(os.path.join(a.out, "von-ngoai.csv"), "w", newline="", encoding="utf-8") as f:
            w = csv.DictWriter(f, fieldnames=cot_vn)
            w.writeheader()
            w.writerows(dong_vn)

    diem = cham_du_bao(db_rows, gia)
    db_rows = [d for d in db_rows if d["ngay"] != cuoi] + moi_db
    with open(os.path.join(a.out, "du-bao.csv"), "w", newline="", encoding="utf-8") as f:
        w = csv.DictWriter(f, fieldnames=db_cot)
        w.writeheader()
        w.writerows({k: d.get(k, "") for k in db_cot} for d in db_rows)

    bd = [m for m in ch.get("bieu_do", []) if m in gia]
    p_bd = os.path.join(a.out, f"bieu-do-{cuoi}.png")
    if bd:
        ve_bieu_do(gia, bd, p_bd)

    ra = {"thi_truong": thi_truong, "vi_mo": cau_vi_mo(vm), "co_phieu": cp,
          "hang_hoa": [f"{h['ten']} {so_vn(h['gia'])} ({pt_vn(h['thay_doi_pt'])}, cập nhật {ngay_vn(h['cap_nhat'])})"
                       for h in nap.get("hang_hoa", [])],
          "do_chinh_xac_du_bao": (f"{diem['trong_vung']}/{diem['so_du_bao']} lần giá thực nằm trong vùng 80% "
                                  f"(mục tiêu ~80%); Brier xác suất tăng {so_vn(diem['brier'])} (0,25 = đoán bừa)")
          if diem else "chưa đủ dự báo đến hạn để chấm",
          "ghi_chu_du_lieu": nap.get("ghi_chu", []) + ghi_vm, "thong_bao_vnd": nap.get("thong_bao_vnd", []),
          "bieu_do": p_bd if bd else None}
    with open(os.path.join(a.out, "tom-tat.json"), "w", encoding="utf-8") as f:
        json.dump(ra, f, ensure_ascii=False, indent=1)
    print(json.dumps(ra, ensure_ascii=False, indent=1))


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("lenh", choices=["thieu", "nap", "phan-tich"])
    ap.add_argument("--data", default="vimo/gia", help="thư mục CSV giá (nhánh du-lieu, thư mục gia/)")
    ap.add_argument("--cau-hinh", dest="cau_hinh", help="cau-hinh.json lấy từ Project")
    ap.add_argument("--out", default="ra")
    ap.add_argument("--lich")
    ap.add_argument("--vnd")
    ap.add_argument("--quoc-te", dest="quoc_te", help="quoc-te.csv của nhánh du-lieu")
    a = ap.parse_args()
    global CAU_HINH
    CAU_HINH = a.cau_hinh
    if a.lenh == "thieu":
        if not a.lich:
            bao_loi("cần --lich")
        lenh_thieu(a)
    elif a.lenh == "nap":
        if not a.vnd:
            bao_loi("cần --vnd")
        lenh_nap(a)
    else:
        lenh_phan_tich(a)


if __name__ == "__main__":
    main()
