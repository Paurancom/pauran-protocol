"""
Canlı fiyatları sunucu tarafında çeker ve prices.json yazar.
GitHub Actions (.github/workflows/prices.yml) tarafından 2 saatte bir çalıştırılır.
Tarayıcı artık üçüncü taraf API'ye gitmez; site aynı alan adındaki prices.json'u okur.

Kaynak sırası (ilk sağlıklı olan kullanılır):
  USD/TRY : open.er-api.com  ->  TCMB today.xml (döviz satış)
  Altın   : genelpara (GA)   ->  gold-api.com XAU (USD/ons) x USD/TRY / 31.1035
  Gümüş   : genelpara (GAG)  ->  gold-api.com XAG (USD/ons) x USD/TRY / 31.1035
Her değer aralık kontrolünden geçer; altın ve gümüş için ikinci kaynak varsa
iki kaynak arasındaki fark %8'i aşarsa değer reddedilir.
Hiçbir kaynak sağlıklı değilse o kalem için eski değer ve eski tarih korunur;
site 24 saatten eski fiyatla miktar göstermez.

Kullanım:
  python scripts/fetch_prices.py                 # prices.json'u günceller
  python scripts/fetch_prices.py --fixture DIR   # ağ yerine DIR içindeki örnek yanıtları kullanır (test)
"""
import json, os, sys, re, datetime, urllib.request

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
OUT = os.path.join(ROOT, "prices.json")
TROY = 31.1035
RANGES = {"usd_try": (10, 500), "gold_try_gram": (500, 100000), "silver_try_gram": (5, 2000)}
MAX_SPREAD = 0.08

URLS = {
    "erapi": "https://open.er-api.com/v6/latest/USD",
    "tcmb": "https://www.tcmb.gov.tr/kurlar/today.xml",
    "genelpara": "https://api.genelpara.com/json/?list=altin&sembol=all",
    "xau": "https://api.gold-api.com/price/XAU",
    "xag": "https://api.gold-api.com/price/XAG",
}


def make_getter(fixture_dir=None):
    def get(name):
        if fixture_dir:
            p = os.path.join(fixture_dir, name)
            if not os.path.exists(p):
                raise IOError("fixture yok: " + name)
            return open(p, encoding="utf-8").read()
        req = urllib.request.Request(URLS[name], headers={"User-Agent": "pauran-prices/1.0"})
        with urllib.request.urlopen(req, timeout=20) as r:
            return r.read().decode("utf-8", "replace")
    return get


def _num(s):
    if isinstance(s, (int, float)):
        return float(s)
    s = str(s).strip()
    if "," in s and "." in s:          # 6.038,25 -> 6038.25
        s = s.replace(".", "").replace(",", ".")
    elif "," in s:
        s = s.replace(",", ".")
    return float(s)


def in_range(key, v):
    lo, hi = RANGES[key]
    return v is not None and lo <= v <= hi


def try_(fn, log, label):
    try:
        v = fn()
        log.append(f"{label}: {v}")
        return v
    except Exception as e:  # kaynak düştüyse diğerine geç
        log.append(f"{label}: HATA {type(e).__name__}: {e}")
        return None


def fetch_all(get, log):
    usd = try_(lambda: _num(json.loads(get("erapi"))["rates"]["TRY"]), log, "erapi USD")
    usd_src = "open.er-api.com"
    if not in_range("usd_try", usd):
        def tcmb():
            x = get("tcmb")
            m = re.search(r'<Currency[^>]*CurrencyCode="USD".*?<ForexSelling>([\d.,]+)</ForexSelling>', x, re.S)
            return _num(m.group(1))
        usd, usd_src = try_(tcmb, log, "tcmb USD"), "TCMB"
    if not in_range("usd_try", usd):
        usd = None

    gp = try_(lambda: json.loads(get("genelpara"))["data"], log, "genelpara")
    gp_gold = try_(lambda: _num(gp["GA"]["alis"]), log, "genelpara GA") if gp else None
    gp_slv = try_(lambda: _num(gp["GAG"]["alis"]), log, "genelpara GAG") if gp else None
    spot_gold = spot_slv = None
    if usd:
        spot_gold = try_(lambda: _num(json.loads(get("xau"))["price"]) * usd / TROY, log, "gold-api XAU->TL/g")
        spot_slv = try_(lambda: _num(json.loads(get("xag"))["price"]) * usd / TROY, log, "gold-api XAG->TL/g")

    def pick(key, primary, primary_src, backup, backup_src):
        a = primary if in_range(key, primary) else None
        b = backup if in_range(key, backup) else None
        if a and b and abs(a / b - 1) > MAX_SPREAD:
            log.append(f"{key}: kaynaklar %{abs(a/b-1)*100:.1f} ayrışıyor, reddedildi")
            return None, None
        if a:
            return a, primary_src
        if b:
            return b, backup_src
        return None, None

    gold, gold_src = pick("gold_try_gram", gp_gold, "genelpara", spot_gold, "gold-api.com x USD/TRY")
    slv, slv_src = pick("silver_try_gram", gp_slv, "genelpara", spot_slv, "gold-api.com x USD/TRY")
    return {"usd_try": (usd, usd_src), "gold_try_gram": (gold, gold_src), "silver_try_gram": (slv, slv_src)}


def merge(old, fresh, now_iso):
    out = {"status": "live", "updated_at": now_iso}
    for key, (val, src) in fresh.items():
        if val is not None:
            out[key] = {"value": round(val, 4 if key == "usd_try" else 2), "source": src, "fetched_at": now_iso}
        elif old and key in old:
            out[key] = old[key]          # eski değer, eski tarihiyle: site bunu "güncel değil" gösterir
        else:
            out["status"] = "partial"
    if old and old.get("status") == "seed" and any(v is None for v, _ in fresh.values()):
        out["status"] = "seed"
    return out


def main():
    fixture = sys.argv[sys.argv.index("--fixture") + 1] if "--fixture" in sys.argv else None
    out_path = sys.argv[sys.argv.index("--out") + 1] if "--out" in sys.argv else OUT
    old = None
    if os.path.exists(out_path):
        try:
            old = json.load(open(out_path, encoding="utf-8"))
        except Exception:
            old = None
    log = []
    fresh = fetch_all(make_getter(fixture), log)
    now_iso = datetime.datetime.now(datetime.timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ")
    new = merge(old, fresh, now_iso)
    print("\n".join(log))
    with open(out_path, "w", encoding="utf-8") as f:
        json.dump(new, f, ensure_ascii=False, indent=2)
        f.write("\n")
    print(json.dumps(new, ensure_ascii=False))
    # Hiçbir kalem güncellenemediyse iş akışı kırmızı görünsün
    if all(v is None for v, _ in fresh.values()):
        sys.exit(1)


if __name__ == "__main__":
    main()
