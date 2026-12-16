/**
 * Pauran kayıt formu — Google Apps Script (Sheet'e bağlı).
 * Kurulum adımları: apps-script/KURULUM.md
 *
 * Kayitlar sayfası: her satır bir kayıt. Ozet sayfası: 90 günlük eşiği izler
 * (toplam kayıt, nitelikli kayıt = "hisse var, altın/döviz yok", oran).
 */
const KAYIT_SAYFASI = 'Kayitlar';
const OZET_SAYFASI = 'Ozet';
const BASLIK = ['Zaman', 'E-posta', 'Cevap kodu', 'Cevap', 'utm_source', 'utm_campaign', 'Geldiği site', 'Onay metni sürümü'];
const CEVAPLAR = {
  hayir: 'Hayır, yalnızca hisse var',
  evet: 'Evet, altın veya döviz de var',
  yok: 'Hisse yatırımım yok'
};
const EPOSTA = /^[^\s@]+@[^\s@]+\.[^\s@]{2,}$/;

function doPost(e) {
  let d;
  try {
    d = JSON.parse((e && e.postData && e.postData.contents) || '{}');
  } catch (err) {
    return cevap_({ ok: false, error: 'format' });
  }

  // Bal tuzağı dolu ya da form 3 saniyeden kısa sürede gönderildiyse: bot. Kaydetme, ama "tamam" de.
  if (d.website || Number(d.sure) < 3000) return cevap_({ ok: true });

  const email = String(d.email || '').trim().toLowerCase();
  if (email.length > 254 || !EPOSTA.test(email)) return cevap_({ ok: false, error: 'email' });
  if (!Object.prototype.hasOwnProperty.call(CEVAPLAR, d.cevap)) return cevap_({ ok: false, error: 'cevap' });
  if (d.onay !== true) return cevap_({ ok: false, error: 'onay' });

  const kilit = LockService.getScriptLock();
  try {
    kilit.waitLock(10000);
  } catch (err) {
    return cevap_({ ok: false, error: 'mesgul' });
  }
  try {
    const sh = kayitSayfasi_();
    const son = sh.getLastRow();
    if (son > 1) {
      const var_ = sh.getRange(2, 2, son - 1, 1).createTextFinder(guvenli_(email)).matchEntireCell(true).findNext();
      if (var_) return cevap_({ ok: true, tekrar: true });
    }
    sh.appendRow([
      new Date(),
      guvenli_(email),
      d.cevap,
      CEVAPLAR[d.cevap],
      guvenli_(d.utm_source),
      guvenli_(d.utm_campaign),
      guvenli_(d.ref),
      guvenli_(d.metin)
    ]);
    return cevap_({ ok: true });
  } catch (err) {
    console.error(err);
    return cevap_({ ok: false, error: 'sunucu' });
  } finally {
    kilit.releaseLock();
  }
}

// Tarayıcıda adresi açınca çalıştığını görmek için.
function doGet() {
  return cevap_({ ok: true, servis: 'pauran-kayit' });
}

// Kurulumda bir kez elle çalıştır: sayfaları ve özet formüllerini kurar, izinleri ister.
function kurulum() {
  kayitSayfasi_();
  ozetSayfasi_();
}

function kayitSayfasi_() {
  const ss = SpreadsheetApp.getActiveSpreadsheet();
  let sh = ss.getSheetByName(KAYIT_SAYFASI);
  if (!sh) sh = ss.insertSheet(KAYIT_SAYFASI);
  if (sh.getLastRow() === 0) {
    sh.appendRow(BASLIK);
    sh.setFrozenRows(1);
  }
  return sh;
}

function ozetSayfasi_() {
  const ss = SpreadsheetApp.getActiveSpreadsheet();
  let sh = ss.getSheetByName(OZET_SAYFASI);
  if (!sh) sh = ss.insertSheet(OZET_SAYFASI);
  const k = "'" + KAYIT_SAYFASI + "'!";
  // Apps Script formülleri her zaman İngilizce ve virgüllü yazılır; Sheet dili Türkçe olsa da doğru çalışır.
  sh.getRange('A1:B6').setValues([
    ['Toplam kayıt', '=COUNTA(' + k + 'B2:B)'],
    ['Nitelikli (hisse var, altın/döviz yok)', '=COUNTIF(' + k + 'C2:C,"hayir")'],
    ['Nitelikli oranı', '=IFERROR(B2/B1,0)'],
    ['Altın/döviz de var', '=COUNTIF(' + k + 'C2:C,"evet")'],
    ['Hisse yatırımı yok', '=COUNTIF(' + k + 'C2:C,"yok")'],
    ['90 gün eşiği', '=IF(AND(B1>=1000,B3>=0.3),"Geçti: PYŞ görüşmesi",IF(B1<300,"300 altı: rafa kaldırma bölgesi","Arada"))']
  ]);
  sh.getRange('B3').setNumberFormat('0.0%');
  return sh;
}

// Sheet'te "=", "+", "-", "@" ile başlayan metin formül olarak çalışmasın.
function guvenli_(v) {
  const s = String(v == null ? '' : v).slice(0, 254);
  return /^[=+\-@]/.test(s) ? "'" + s : s;
}

function cevap_(obj) {
  return ContentService.createTextOutput(JSON.stringify(obj)).setMimeType(ContentService.MimeType.JSON);
}
