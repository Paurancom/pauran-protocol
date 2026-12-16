"""
Pauran TR backtest — tek doğruluk kaynağı.

data/annual_inputs.csv (yıl sonu kapanışları) okunur, her yıl için TL bazında
getiriler hesaplanır ve index.html içindeki işaretli bölgeler yeniden yazılır:

  /* BACKTEST:BEGIN */ ... /* BACKTEST:END */            -> JS verisi (CRISES, YEARS, BT)
  <!-- BT_HERO:BEGIN --> ... <!-- BT_HERO:END -->         -> hero istatistikleri
  <!-- BT_TABLE:BEGIN --> ... <!-- BT_TABLE:END -->       -> şeffaflık tablosu
  <!-- BT_CLAIM:BEGIN --> ... <!-- BT_CLAIM:END -->       -> "Tarihsel kanıt" cümlesi

Kullanım:
  python scripts/backtest.py            # tabloyu yazdırır, index.html'i günceller
  python scripts/backtest.py --check    # index.html güncel değilse 1 ile çıkar (CI için)

Tanımlar:
  Kriz yılı    : BIST 100 nominal yıllık getirisi < KRIZ_ESIGI (-%10).
  Altın/TL     : (altın USD oranı) x (USD/TRY oranı) - 1
  Gümüş/TL     : (1 + gümüş USD getirisi) x (USD/TRY oranı) - 1
  TÜFE tahvili : o yılın TÜFE'si kadar getiri (yaklaşım)
  Mevduat      : o yılın ortalama mevduat faizi (yaklaşık, bkz. CSV notu)
  Pauran       : 0.45 Altın + 0.35 USD + 0.12 Gümüş + 0.05 TÜFE + 0.03 Mevduat
  Kripto       : 2008-2015'te anlamlı piyasa yok. Hesaplayıcı tüm krizlerde
                 BTC_STRES varsayımını kullanır ve bunu ekranda yazar.
"""
import csv, json, os, re, sys

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
CSV_PATH = os.path.join(ROOT, "data", "annual_inputs.csv")
HTML_PATH = os.path.join(ROOT, "index.html")

W = {"gold": 0.45, "usd": 0.35, "silver": 0.12, "tufe": 0.05, "dep": 0.03}
KRIZ_ESIGI = -10.0
BTC_STRES = -63.5   # 2018'de BTC'nin TL bazında kaybı; tüm krizlere stres varsayımı olarak uygulanır


def load_rows(path=CSV_PATH):
    with open(path, encoding="utf-8") as f:
        lines = [l for l in f if l.strip() and not l.lstrip().startswith("#")]
    rows = list(csv.DictReader(lines))
    out = []
    for r in rows:
        def num(k):
            v = (r.get(k) or "").strip()
            return float(v) if v else None
        out.append({
            "year": int(r["year"]),
            "bist": num("bist100_close"),
            "usd": num("usdtry_close"),
            "gold": num("gold_usd_close"),
            "slv_ret": num("silver_usd_return_pct"),
            "tufe": num("tufe_pct"),
            "dep": num("deposit_rate_pct"),
        })
    return out


def compute(rows):
    res = []
    for prev, cur in zip(rows, rows[1:]):
        if cur["year"] != prev["year"] + 1:
            raise ValueError(f"yıl atlanmış: {prev['year']} -> {cur['year']}")
        need = [cur["bist"], prev["bist"], cur["usd"], prev["usd"], cur["gold"], prev["gold"],
                cur["slv_ret"], cur["tufe"], cur["dep"]]
        if any(v is None for v in need):
            continue  # protokol: eksik veri = hesap yok
        usd_r = cur["usd"] / prev["usd"]
        bist = (cur["bist"] / prev["bist"] - 1) * 100
        usd = (usd_r - 1) * 100
        gold = ((cur["gold"] / prev["gold"]) * usd_r - 1) * 100
        silver = ((1 + cur["slv_ret"] / 100) * usd_r - 1) * 100
        tufe, dep = cur["tufe"], cur["dep"]
        pauran = (W["gold"] * gold + W["usd"] * usd + W["silver"] * silver
                  + W["tufe"] * tufe + W["dep"] * dep)
        res.append({
            "year": cur["year"], "bist": bist, "usd": usd, "gold": gold,
            "silver": silver, "tufe": tufe, "dep": dep, "pauran": pauran,
            "crisis": bist < KRIZ_ESIGI,
        })
    return res


def r1(x):
    return round(x, 1)


def summary(res):
    crises = [r for r in res if r["crisis"]]
    pos = [r for r in crises if r["pauran"] > 0]
    avg = sum(r["pauran"] for r in crises) / len(crises)
    neg_years = [r["year"] for r in res if r["pauran"] < 0]
    return {
        "first": res[0]["year"], "last": res[-1]["year"], "n_years": len(res),
        "n_crises": len(crises), "n_pos": len(pos), "avg_crisis": avg,
        "neg_years": neg_years,
        "worst_crisis": min(crises, key=lambda r: r["pauran"]),
    }


def js_block(res, s):
    crises = [r for r in res if r["crisis"]]
    lines = ["/* BACKTEST:BEGIN — scripts/backtest.py tarafından üretildi, elle düzenlemeyin */"]
    lines.append("// ap sırası: [bist, kripto(stres varsayımı), altın/TL, USD/TL, mevduat, diğer]")
    lines.append("const CRISES = [")
    for r in crises:
        ap = [r1(r["bist"]), BTC_STRES, r1(r["gold"]), r1(r["usd"]), r1(r["dep"]), 0]
        lines.append(f"  {{ label:'{r['year']}', pauranPct:{r1(r['pauran'])}, ap:{json.dumps(ap)} }},")
    lines.append("];")
    lines.append("const BT = " + json.dumps({
        "period": f"{s['first']}–{s['last']}", "nYears": s["n_years"],
        "nCrises": s["n_crises"], "nPos": s["n_pos"], "avgCrisis": r1(s["avg_crisis"]),
        "btcStress": BTC_STRES, "crisisThreshold": KRIZ_ESIGI,
    }, ensure_ascii=False) + ";")
    lines.append("/* BACKTEST:END */")
    return "\n".join(lines)


def pct(x):
    x = round(x)
    return ("+" if x >= 0 else "-") + "%" + str(abs(x))


def hero_block(s):
    return (
        "<!-- BT_HERO:BEGIN -->\n"
        "    <div class=\"stat-item\">\n"
        "      <div class=\"stat-label\">Krizlerde pozitif</div>\n"
        f"      <div class=\"stat-value\">{s['n_pos']}/{s['n_crises']}</div>\n"
        f"      <div class=\"stat-sub\">{s['worst_crisis']['year']}: {pct(s['worst_crisis']['pauran'])}</div>\n"
        "    </div>\n"
        "    <div class=\"stat-item\">\n"
        "      <div class=\"stat-label\">Ortalama kriz getirisi</div>\n"
        f"      <div class=\"stat-value\">{pct(s['avg_crisis'])}</div>\n"
        "      <div class=\"stat-sub\">TL bazında, nominal</div>\n"
        "    </div>\n"
        "    <div class=\"stat-item\">\n"
        "      <div class=\"stat-label\">Analiz dönemi</div>\n"
        f"      <div class=\"stat-value\">{s['n_years']} yıl</div>\n"
        f"      <div class=\"stat-sub\">{s['first']}–{s['last']}</div>\n"
        "    </div>\n"
        "    <!-- BT_HERO:END -->"
    )


def table_block(res, s):
    mono = "font-size:14px;color:var(--text2);line-height:2.0;font-family:'DM Mono',monospace;"
    head = "font-family:'DM Mono',monospace;font-size:12px;letter-spacing:0.15em;text-transform:uppercase;margin-bottom:16px;"
    crises = [r for r in res if r["crisis"]]
    lag = [r for r in res if r["bist"] - r["pauran"] > 10]
    c_lines = "<br>\n".join(f"          {r['year']}: BIST {pct(r['bist'])} → Pauran {pct(r['pauran'])}" for r in crises)
    l_lines = "<br>\n".join(f"          {r['year']}: BIST {pct(r['bist'])} → Pauran {pct(r['pauran'])}" for r in lag)
    neg = ", ".join(str(y) for y in s["neg_years"]) or "yok"
    return (
        "<!-- BT_TABLE:BEGIN -->\n"
        "    <div style=\"display:grid;grid-template-columns:1fr 1fr;gap:2px;\" class=\"nasil-grid\">\n"
        "      <div style=\"background:var(--dark2);border:1px solid var(--border2);padding:24px;\">\n"
        f"        <div style=\"{head}color:#4A8C5C;\">Kriz yılları (BIST &lt; −%10)</div>\n"
        f"        <div style=\"{mono}\">\n{c_lines}\n        </div>\n"
        "      </div>\n"
        "      <div style=\"background:var(--dark2);border:1px solid var(--border2);padding:24px;\">\n"
        f"        <div style=\"{head}color:#8C4A4A;\">BIST'in Pauran'ı 10 puandan fazla geçtiği yıllar</div>\n"
        f"        <div style=\"{mono}\">\n{l_lines}\n        </div>\n"
        "      </div>\n"
        "    </div>\n"
        "    <div style=\"margin-top:16px;font-family:'DM Mono',monospace;font-size:13px;color:var(--text3);line-height:1.7;padding:12px 16px;border-left:2px solid var(--gold-dim);\">\n"
        f"      Pauran'ın eksi kapattığı yıllar: {neg}. Rakamlar yıl sonu kapanışlarından, TL bazında ve nominal hesaplandı; "
        "veri ve hesap kodu repoda: <a href=\"https://github.com/paurancom/pauran-protocol/blob/main/data/annual_inputs.csv\" target=\"_blank\" style=\"color:var(--gold-dim);\">data/annual_inputs.csv</a>, scripts/backtest.py.\n"
        "    </div>\n"
        "    <!-- BT_TABLE:END -->"
    )


def claim_block(res, s):
    crises = [r for r in res if r["crisis"]]
    years = ", ".join(str(r["year"]) for r in crises)
    w = s["worst_crisis"]
    return (
        "<!-- BT_CLAIM:BEGIN -->"
        f"BIST'in %10'dan fazla düştüğü {s['n_crises']} yıl ({years}) test edildi. "
        f"Pauran bunların {s['n_pos']}'inde pozitif kapattı; {w['year']}'te {pct(w['pauran'])}. "
        f"Ortalama kriz getirisi {pct(s['avg_crisis'])}, TL bazında ve nominal."
        "<!-- BT_CLAIM:END -->"
    )


REGIONS = [
    (r"/\* BACKTEST:BEGIN.*?/\* BACKTEST:END \*/", js_block),
    (r"<!-- BT_HERO:BEGIN -->.*?<!-- BT_HERO:END -->", lambda res, s: hero_block(s)),
    (r"<!-- BT_TABLE:BEGIN -->.*?<!-- BT_TABLE:END -->", table_block),
    (r"<!-- BT_CLAIM:BEGIN -->.*?<!-- BT_CLAIM:END -->", claim_block),
]


def render(html, res, s):
    for pat, fn in REGIONS:
        rx = re.compile(pat, re.S)
        if len(rx.findall(html)) != 1:
            raise SystemExit(f"index.html içinde işaret bulunamadı ya da birden fazla: {pat[:30]}")
        block = fn(res, s)
        html = rx.sub(lambda m: block, html)
    return html


def main():
    res = compute(load_rows())
    s = summary(res)
    print(f"{'Yıl':<6}{'BIST':>8}{'USD':>8}{'Altın':>8}{'Gümüş':>8}{'Pauran':>8}  kriz")
    for r in res:
        print(f"{r['year']:<6}{r['bist']:>8.1f}{r['usd']:>8.1f}{r['gold']:>8.1f}{r['silver']:>8.1f}{r['pauran']:>8.1f}  {'*' if r['crisis'] else ''}")
    print(f"\nKriz: {s['n_crises']}, pozitif: {s['n_pos']}, ortalama: {s['avg_crisis']:.1f}, "
          f"Pauran negatif yıllar: {s['neg_years']}")
    with open(HTML_PATH, encoding="utf-8") as f:
        html = f.read()
    new = render(html, res, s)
    if "--check" in sys.argv:
        if new != html:
            print("index.html güncel değil: python scripts/backtest.py çalıştırın")
            sys.exit(1)
        print("index.html güncel.")
        return
    if new != html:
        with open(HTML_PATH, "w", encoding="utf-8") as f:
            f.write(new)
        print("index.html güncellendi.")
    else:
        print("index.html zaten güncel.")


if __name__ == "__main__":
    main()
