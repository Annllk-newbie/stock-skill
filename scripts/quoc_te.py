#!/usr/bin/env python3
"""ĐỌC SỐ QUỐC TẾ do GitHub Actions lấy sẵn (nhánh `du-lieu`, file quoc-te/quoc-te.csv – xem lay_quoc_te.py),
áp LỊCH CÔNG BỐ để biết số nào lẽ ra đã có lúc chạy, và chỉ ra mục nào agent thu thập còn phải tìm trên web.

Cách dùng (chay.py tự gọi; chạy riêng được):
    python quoc_te.py tai --skill research/skill --ra research/quoc-te
        → git fetch nhánh du-lieu, chép quoc-te.csv + moi-nhat.json vào --ra. In một dòng JSON.
    python quoc_te.py doc --file research/quoc-te/quoc-te.csv --phien-vn 2026-12-07 [--bay-gio "2026-12-08 05:30"]
                          [--von-ngoai research/du-an/data/von-ngoai.csv] --ra research
        → <ra>/quoc_te.md (bản chữ cho phụ lục "Thế giới đêm qua"), <ra>/quoc_te.json (từng mục: phiên cần lấy, số, nhãn;
          danh sách `con_tim_tren_web` cho agent thu thập), và (nếu có --von-ngoai) điền các ô TRỐNG của von-ngoai.csv.

Nhãn ngoài ✔ ◐ ✖ ⊘ (nguyen-tac.md): ⏳ = theo lịch công bố, số của phiên cần lấy CHƯA được công bố lúc chạy
(không phải lỗi, không tính là ⊘); khi đó dùng số của phiên gần nhất đã có và ghi rõ ngày.
"""
import argparse
import csv
import datetime as dt
import json
import os
import subprocess
import sys
from zoneinfo import ZoneInfo

VN = ZoneInfo("Asia/Ho_Chi_Minh")

# LỊCH CÔNG BỐ (một chỗ duy nhất cho các số lấy tự động; số tìm trên web: bảng ở thu-thap.md, mục "Lịch công bố").
# thi_truong: "my" = phiên Mỹ gần nhất đã đóng cửa; "a" = phiên châu Á cùng ngày phiên Việt Nam; "vn" = trong ngày ở Việt Nam.
# tre_ngay: số ngày làm việc sau phiên thì nguồn mới đăng (FRED đăng chuỗi của Fed sau ~1 ngày).
# Mỗi mục: (thi_truong, tre_ngay, cột von-ngoai.csv hoặc None, tên hiển thị)
LICH = {
    "sp500": ("my", 0, None, "S&P 500"),
    "nasdaq": ("my", 0, None, "Nasdaq"),
    "dow": ("my", 0, None, "Dow Jones"),
    "nikkei": ("a", 0, None, "Nikkei 225"),
    "hang_seng": ("a", 0, None, "Hang Seng"),
    "shanghai": ("a", 0, None, "Shanghai"),
    "kospi": ("a", 0, None, "Kospi"),
    "ust10y": ("my", 0, "ust10y", "Lợi suất Mỹ 10 năm"),
    "ust2y": ("my", 1, "ust2y", "Lợi suất Mỹ 2 năm"),
    "breakeven5y": ("my", 1, "lam_phat_ky_vong_5y", "Breakeven Mỹ 5 năm"),
    "dxy": ("my", 0, "dxy", "DXY"),
    "vix": ("my", 0, "vix", "VIX"),
    "vang": ("my", 0, None, "Vàng kỳ hạn"),
    "usd_vcb_ban": ("vn", 0, "usd_vnd_nh_ban", "Giá bán USD Vietcombank"),
}
# Brent: không đọc ở đây – nguồn chính là VND (phiên chính), số tự động chỉ lưu để đối chiếu về sau.
# Mục luôn để agent tìm trên web (không có nguồn tự động ổn định): tỷ giá trung tâm (công bố ~8 giờ sáng),
# giá USD tự do, xác suất Fed. Tự doanh, OMO, liên ngân hàng chỉ lấy ở phân tích sâu (theo tuần).
LUON_TIM_WEB = ["tỷ giá trung tâm (usd_vnd_trung_tam)", "giá bán USD tự do (usd_vnd_tu_do_ban)", "xác suất Fed tăng/giảm kỳ họp tới (fed_xs_tang)"]


def ngay_lv_truoc(d, n=1):
    while n > 0:
        d -= dt.timedelta(days=1)
        if d.weekday() < 5:
            n -= 1
    return d


def phien_my_can_lay(bay_gio_vn):
    """Phiên Mỹ gần nhất đã đóng cửa (16:00 New York + 15 phút) trước giờ chạy; bỏ thứ 7, CN (ngày lễ: xem số liệu)."""
    ny = bay_gio_vn.astimezone(ZoneInfo("America/New_York"))
    d = ny.date()
    if d.weekday() < 5 and ny.time() < dt.time(16, 15):
        d = ngay_lv_truoc(d)
    while d.weekday() >= 5:
        d -= dt.timedelta(days=1)
    return d


def dong_cua_utc(d, tt):
    """Giờ đóng cửa (UTC) của phiên ngày d: Mỹ 16:15 New York; châu Á coi như 16:30 Hồng Kông."""
    tz, h, m = ("America/New_York", 16, 15) if tt == "my" else ("Asia/Hong_Kong", 16, 30)
    return dt.datetime(d.year, d.month, d.day, h, m, tzinfo=ZoneInfo(tz)).astimezone(dt.timezone.utc)


def tai(a):
    ra = a.ra
    os.makedirs(ra, exist_ok=True)
    kq = {"ok": False}
    p = subprocess.run(["git", "-C", a.skill, "fetch", "-q", "--depth", "1", "origin", "du-lieu"], capture_output=True, text=True)
    if p.returncode != 0:
        kq["loi"] = (p.stderr.strip().splitlines() or ["git fetch lỗi"])[-1]
        print(json.dumps(kq, ensure_ascii=False))
        return 1
    for ten in ("quoc-te.csv", "moi-nhat.json"):
        q = subprocess.run(["git", "-C", a.skill, "show", f"FETCH_HEAD:quoc-te/{ten}"], capture_output=True)
        if q.returncode == 0:
            with open(os.path.join(ra, ten), "wb") as f:
                f.write(q.stdout)
    mn = os.path.join(ra, "moi-nhat.json")
    if os.path.isfile(os.path.join(ra, "quoc-te.csv")):
        kq["ok"] = True
        try:
            with open(mn, encoding="utf-8") as f:
                j = json.load(f)
            kq["lay_luc_utc"] = j.get("lay_luc_utc")
            kq["nguon_loi"] = [k for k, v in (j.get("nguon") or {}).items() if str(v).startswith("LỖI")]
        except (OSError, ValueError):
            pass
    else:
        kq["loi"] = "nhánh du-lieu chưa có quoc-te/quoc-te.csv"
    print(json.dumps(kq, ensure_ascii=False))
    return 0 if kq["ok"] else 1


def doc_rows(path):
    try:
        with open(path, newline="", encoding="utf-8") as f:
            return list(csv.DictReader(f))
    except OSError:
        return []


def fmt(v, nd=2):
    try:
        x = float(v)
    except (TypeError, ValueError):
        return str(v)
    s = f"{x:,.{nd}f}"
    return s.replace(",", "§").replace(".", ",").replace("§", ".")


def doc(a):
    bay_gio = (dt.datetime.strptime(a.bay_gio, "%Y-%m-%d %H:%M").replace(tzinfo=VN) if a.bay_gio else dt.datetime.now(VN))
    phien_vn = dt.date.fromisoformat(a.phien_vn)
    my = phien_my_can_lay(bay_gio)
    rows = doc_rows(a.file)
    theo_muc = {}
    for r in rows:
        theo_muc.setdefault(r["muc"], {})[r["ngay"]] = r
    lay_luc = None
    try:
        with open(os.path.join(os.path.dirname(a.file), "moi-nhat.json"), encoding="utf-8") as f:
            lay_luc = json.load(f).get("lay_luc_utc")
    except (OSError, ValueError):
        pass
    cu_qua, lay = False, None
    if lay_luc:
        lay = dt.datetime.strptime(lay_luc, "%Y-%m-%d %H:%M").replace(tzinfo=dt.timezone.utc)
        cu_qua = (bay_gio - lay) > dt.timedelta(hours=30)

    ket, con_tim, dong = {}, list(LUON_TIM_WEB), []
    for muc, (tt, tre, cot, ten) in LICH.items():
        can = {"my": my, "a": phien_vn, "vn": bay_gio.date()}[tt]
        co_le = ngay_lv_truoc(can, tre) if tre else can   # phiên muộn nhất mà nguồn lẽ ra đã đăng
        ds = theo_muc.get(muc, {})
        r = ds.get(can.isoformat())
        if tt == "vn" and not r:  # giá ngân hàng: lấy số mới nhất trong 1 ngày qua
            gan = [k for k in ds if k <= can.isoformat()]
            r = ds[max(gan)] if gan and max(gan) >= ngay_lv_truoc(can).isoformat() else None
        if r:
            nhan, so = r["nhan"], r
            ly_do = r.get("ghi_chu", "")
        else:
            gan = sorted(k for k in ds if k <= can.isoformat())
            so = ds[gan[-1]] if gan else None
            if tre and so and so["ngay"] >= co_le.isoformat():
                nhan, ly_do = "⏳", f"nguồn đăng sau ~{tre} ngày làm việc: phiên {can:%d/%m} chưa công bố lúc chạy"
            elif not rows or cu_qua:
                nhan, ly_do = "⊘", "file số quốc tế chưa cập nhật (GitHub Actions không chạy?)"
            elif lay and tt != "vn" and lay < dong_cua_utc(can, tt):
                nhan, ly_do = "⊘", f"lần lấy tự động gần nhất ({lay_luc} UTC) trước giờ đóng cửa phiên {can:%d/%m}"
            else:
                nhan, ly_do = "⊘", f"nguồn tự động không có phiên {can:%d/%m} (nghỉ lễ hoặc nguồn lỗi)"
        k = {"ten": ten, "phien_can_lay": can.isoformat(), "nhan": nhan, "ly_do": ly_do,
             "ngay_so": so["ngay"] if so else None, "gia_tri": so["gia_tri"] if so else None,
             "thay_doi_pct": so.get("thay_doi_pct") if so else None,
             "nguon": " · ".join(x for x in ((so or {}).get("nguon_1"), (so or {}).get("nguon_2")) if x), "cot_von_ngoai": cot}
        if so and nhan != "⏳" and so["ngay"] != can.isoformat():
            k["ghi_chu"] = f"số gần nhất là phiên {so['ngay']}"
        ket[muc] = k
        if nhan in ("⊘", "✖"):
            con_tim.append(f"{ten} phiên {can:%d/%m/%Y} ({'mâu thuẫn: ' + ly_do if nhan == '✖' else 'không có số tự động'})")
        pc = "" if not so or so.get("thay_doi_pct") in (None, "") else f" ({float(so['thay_doi_pct']):+.2f}%)".replace(".", ",")
        dv = "%" if muc in ("ust10y", "ust2y", "breakeven5y") else ""
        gia = f"{fmt(so['gia_tri'])}{dv}{pc}, phiên {dt.date.fromisoformat(so['ngay']):%d/%m}" if so else "—"
        bp = (so or {}).get("ghi_chu", "") if muc in ("ust10y", "ust2y", "breakeven5y") else ""
        bp = bp.split(";")[0] if "điểm cơ bản" in bp else ""
        dong.append(f"- {ten}: {gia}{' (' + bp + ')' if bp else ''} · {nhan}" + (f" · {ly_do}" if nhan not in ("✔",) and ly_do else "")
                    + (f" · nguồn: {k['nguon']}" if k["nguon"] else ""))

    dau = (f"Số tự động (GitHub Actions, lấy lúc {lay_luc} UTC){' – CŨ HƠN 30 GIỜ' if cu_qua else ''} · "
           f"phiên Mỹ cần lấy {my:%d/%m/%Y} (ET) · châu Á {phien_vn:%d/%m/%Y}")
    md = "### Số quốc tế tự động\n" + dau + "\n" + "\n".join(dong) + "\n"
    with open(os.path.join(a.ra, "quoc_te.md"), "w", encoding="utf-8") as f:
        f.write(md)
    out = {"lay_luc_utc": lay_luc, "cu_qua": cu_qua, "phien_my_can_lay": my.isoformat(), "phien_a_can_lay": phien_vn.isoformat(),
           "muc": ket, "con_tim_tren_web": con_tim}
    with open(os.path.join(a.ra, "quoc_te.json"), "w", encoding="utf-8") as f:
        json.dump(out, f, ensure_ascii=False, indent=1)

    dien = dien_von_ngoai(a.von_ngoai, theo_muc) if a.von_ngoai else 0
    dem = {}
    for k in ket.values():
        dem[k["nhan"]] = dem.get(k["nhan"], 0) + 1
    print(json.dumps({"phien_my": my.isoformat(), "nhan": dem, "cu_qua": cu_qua, "dien_von_ngoai": dien,
                      "con_tim_tren_web": con_tim}, ensure_ascii=False))
    return 0


def dien_von_ngoai(path, theo_muc):
    """Điền các ô TRỐNG của von-ngoai.csv theo ngày của chính số đó (không ghi đè, không chép số sang ngày khác).
    Chỉ số ✔ và ◐ (◐ ghi kèm nhãn trong cột nguon, theo phien-chinh.md)."""
    if not path or not os.path.isfile(path):
        return 0
    with open(path, newline="", encoding="utf-8-sig") as f:
        rd = csv.DictReader(f)
        cot = list(rd.fieldnames or [])
        rows = list(rd)
    n = 0
    for r in rows:
        ngay = (r.get("date") or "").strip()
        ghi = []
        for muc, (_, _, c, _) in LICH.items():
            if not c or c not in cot or (r.get(c) or "").strip():
                continue
            x = theo_muc.get(muc, {}).get(ngay)
            if x and x["nhan"] in ("✔", "◐"):
                r[c] = x["gia_tri"]
                n += 1
                ghi.append(c + ("◐" if x["nhan"] == "◐" else ""))
        if ghi and "nguon" in cot:
            r["nguon"] = ((r.get("nguon") or "").strip() + f"; QT tự động: {','.join(ghi)}").strip("; ")
    if n:
        with open(path, "w", newline="", encoding="utf-8") as f:
            w = csv.DictWriter(f, fieldnames=cot, extrasaction="ignore")
            w.writeheader()
            w.writerows(rows)
    return n


def main():
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    sp = ap.add_subparsers(dest="lenh", required=True)
    t = sp.add_parser("tai")
    t.add_argument("--skill", required=True)
    t.add_argument("--ra", required=True)
    d = sp.add_parser("doc")
    d.add_argument("--file", required=True)
    d.add_argument("--phien-vn", required=True)
    d.add_argument("--bay-gio")
    d.add_argument("--von-ngoai")
    d.add_argument("--ra", required=True)
    a = ap.parse_args()
    return tai(a) if a.lenh == "tai" else doc(a)


if __name__ == "__main__":
    sys.exit(main())
