"""
Dünya Bankası Pink Sheet aylık verisini indirir, pauran_pipeline.py ile hesaplar
ve geçmiş ayların değişip değişmediğini kontrol eder.
.github/workflows/pinksheet.yml tarafından çalıştırılır; sonucu PR olarak açar, doğrudan yayınlamaz.

Dosya adresi her yayında değişen bir kod içerdiği için sabit link kullanılmaz;
commodity-markets sayfasındaki "CMO-Historical-Data-Monthly.xlsx" bağlantısı aranır.

Çıkış kodları: 0 = yeni ay eklendi, 2 = yeni ay yok, 1 = hata
GITHUB_OUTPUT'a yazılanlar: new_period, latest_value, revised (eski aylarda ±0.5'ten büyük değişen ay sayısı)
"""
import json, os, re, sys, tempfile, urllib.request

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, ROOT)
PAGE = "https://www.worldbank.org/en/research/commodity-markets"
REVISION_TOL = 0.5


def get(url):
    req = urllib.request.Request(url, headers={"User-Agent": "pauran-pinksheet/1.0"})
    with urllib.request.urlopen(req, timeout=60) as r:
        return r.read()


def find_xlsx(html):
    m = re.search(r'href="([^"]*CMO-Historical-Data-Monthly\.xlsx)"', html)
    if not m:
        raise SystemExit("Sayfada CMO-Historical-Data-Monthly.xlsx bağlantısı bulunamadı")
    url = m.group(1)
    if url.startswith("//"):
        url = "https:" + url
    if not url.startswith("https://thedocs.worldbank.org/"):
        raise SystemExit("Beklenmeyen indirme adresi: " + url)
    return url


def out(k, v):
    p = os.environ.get("GITHUB_OUTPUT")
    if p:
        with open(p, "a") as f:
            f.write(f"{k}={v}\n")
    print(f"{k}={v}")


COLS = ["Energy", "Food", "Metals", "Precious_Metals", "Pauran_raw", "Pauran"]


def write_outputs(old, df):
    """Mevcut dosya biçimini korur (JSON girinti 2, CSV CRLF ve tam float), değişmeyen satırlara dokunmaz.
    pp.export kullanılmıyor: CSV'yi %.6f ile yeniden yazıp 800 satırlık gereksiz fark üretiyordu."""
    from datetime import datetime, timezone
    old_rows = {r["Date"]: r for r in old["data"]}
    records = []
    for _, r in df.iterrows():
        d = r["Date"].strftime("%Y-%m")
        rec = {"Date": d}
        o = old_rows.get(d)
        for c in COLS:
            v = float(r[c])
            rec[c] = o[c] if (o is not None and abs(o[c] - v) < 1e-9) else v
        records.append(rec)
    payload = dict(old)
    payload.update({
        "generated_at": datetime.now(timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ"),
        "period_start": records[0]["Date"], "period_end": records[-1]["Date"],
        "total_months": len(records), "data": records,
    })
    with open(os.path.join(ROOT, "pauran_output.json"), "w", encoding="utf-8") as f:
        json.dump(payload, f, indent=2, ensure_ascii=False)
    lines = ["Date," + ",".join(COLS)] + [
        ",".join([rec["Date"]] + [repr(rec[c]) for c in COLS]) for rec in records]
    with open(os.path.join(ROOT, "pauran_output.csv"), "w", encoding="utf-8", newline="") as f:
        f.write("\r\n".join(lines) + "\r\n")


def main():
    import pauran_pipeline as pp
    old = json.load(open(os.path.join(ROOT, "pauran_output.json"), encoding="utf-8"))
    old_map = {r["Date"]: r["Pauran"] for r in old["data"]}

    xlsx_url = find_xlsx(get(PAGE).decode("utf-8", "replace"))
    print("İndiriliyor:", xlsx_url)
    tmp = tempfile.mkdtemp()
    xlsx = os.path.join(tmp, "pinksheet.xlsx")
    open(xlsx, "wb").write(get(xlsx_url))

    df = pp.calculate(pp.extract(pp.load(xlsx)))
    df = df[df["Pauran"].notna()]
    latest = df["Date"].iloc[-1].strftime("%Y-%m")
    if latest <= old["period_end"]:
        out("new_period", "")
        print(f"Yeni ay yok (son: {latest})")
        sys.exit(2)

    revised = []
    for _, r in df.iterrows():
        d = r["Date"].strftime("%Y-%m")
        if d in old_map and abs(r["Pauran"] - old_map[d]) > REVISION_TOL:
            revised.append(f"{d}: {old_map[d]:.2f} -> {r['Pauran']:.2f}")
    write_outputs(old, df)
    out("new_period", latest)
    out("latest_value", f"{df['Pauran'].iloc[-1]:.2f}")
    out("revised", str(len(revised)))
    if revised:
        print("Geçmişte ±%.1f'ten büyük değişen aylar:" % REVISION_TOL)
        print("\n".join(revised[:50]))


if __name__ == "__main__":
    main()
