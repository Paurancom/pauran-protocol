/* Pauran kayıt formu + ölçüm.
 * Ayarlar boşken: form bölümü gizli kalır, sayaç yüklenmez. Böylece bu kod
 * Apps Script dağıtımından önce canlıya girse bile kırık bir form görünmez.
 */
const PAURAN_AYAR = {
  // Apps Script web uygulaması adresi (…/exec ile biter). Boşsa form gizli.
  formUrl: '',
  // GoatCounter kodu (ör. 'pauran' → https://pauran.goatcounter.com). Boşsa sayaç yok.
  goatcounter: '',
  // Aydınlatma metni sürümü. Metin değişince bunu da değiştir; Sheet'te hangi metne onay verildiği görünür.
  metinSurumu: 'taslak-2026-12-16'
};

(function () {
  'use strict';

  // ── Sayaç (GoatCounter, çerezsiz) ──
  function sayac(yol) {
    try {
      if (window.goatcounter && window.goatcounter.count) {
        window.goatcounter.count({ path: yol, title: yol, event: true });
      }
    } catch (e) { /* sayaç hatası siteyi etkilemesin */ }
  }

  if (/^[a-z0-9-]+$/.test(PAURAN_AYAR.goatcounter)) {
    const s = document.createElement('script');
    s.async = true;
    s.src = 'https://gc.zgo.at/count.js';
    s.setAttribute('data-goatcounter', 'https://' + PAURAN_AYAR.goatcounter + '.goatcounter.com/count');
    document.head.appendChild(s);

    // Hesaplayıcının ilk kullanımı (ziyaret başına bir kez): huninin "tıklama → hesap" adımı.
    const tool = document.getElementById('tool');
    if (tool) {
      const ilk = function () {
        sayac('hesaplayici-kullanildi');
        tool.removeEventListener('input', ilk, true);
        tool.removeEventListener('click', ilk, true);
      };
      tool.addEventListener('input', ilk, true);
      tool.addEventListener('click', ilk, true);
    }
  }

  // ── Kayıt formu ──
  const bolum = document.getElementById('kayit');
  const form = document.getElementById('kayit-form');
  if (!bolum || !form) return;
  const bagli = /^https:\/\/script\.google\.com\/macros\/s\/[\w-]+\/exec$/.test(PAURAN_AYAR.formUrl);
  // ?onizleme=1: form bağlanmadan önce görünüşüne bakmak için. Gönderim yapmaz.
  const onizleme = !bagli && new URLSearchParams(location.search).get('onizleme') === '1';
  if (!bagli && !onizleme) {
    bolum.hidden = true;
    const navLink = document.querySelector('a[href="#kayit"]');
    if (navLink) navLink.hidden = true;
    return;
  }

  const acilis = Date.now();
  const durum = document.getElementById('kayit-durum');
  const btn = document.getElementById('kayit-gonder');
  const EPOSTA = /^[^\s@]+@[^\s@]+\.[^\s@]{2,}$/;

  // UTM ve kaynak: hangi gönderinin kayıt getirdiğini ölçmek için.
  const q = new URLSearchParams(location.search);
  const parca = function (v) { return String(v || '').slice(0, 100); };
  let ref = '';
  try { ref = document.referrer ? new URL(document.referrer).hostname : ''; } catch (e) { ref = ''; }

  function goster(metin, tur) {
    durum.textContent = metin;
    durum.className = 'kayit-durum' + (tur ? ' ' + tur : '');
  }

  function hata(alan, varMi) {
    const el = form.querySelector('[data-alan="' + alan + '"]');
    if (el) el.classList.toggle('hatali', varMi);
  }

  form.addEventListener('submit', async function (ev) {
    ev.preventDefault();
    const email = form.elements.email.value.trim();
    const secili = form.querySelector('input[name="cevap"]:checked');
    const onay = form.elements.onay.checked;

    hata('email', !EPOSTA.test(email) || email.length > 254);
    hata('cevap', !secili);
    hata('onay', !onay);
    if (!EPOSTA.test(email) || email.length > 254) { goster('Geçerli bir e-posta adresi yaz.', 'kotu'); form.elements.email.focus(); return; }
    if (!secili) { goster('Sorudaki seçeneklerden birini işaretle.', 'kotu'); return; }
    if (!onay) { goster('Devam etmek için onay kutusunu işaretle.', 'kotu'); return; }

    const veri = {
      email: email,
      cevap: secili.value,
      onay: true,
      metin: PAURAN_AYAR.metinSurumu,
      website: form.elements.website.value,          // bal tuzağı: insanlar boş bırakır
      sure: Date.now() - acilis,            // çok hızlı gönderim = bot
      utm_source: parca(q.get('utm_source')),
      utm_campaign: parca(q.get('utm_campaign')),
      ref: parca(ref)
    };

    if (onizleme) { goster('Önizleme: form henüz bağlı değil, kayıt gönderilmedi.', 'kotu'); return; }

    btn.disabled = true;
    goster('Gönderiliyor…', '');
    try {
      // text/plain: tarayıcı ön kontrol (CORS preflight) istemez; Apps Script cevabı okunabilir döner.
      const res = await fetch(PAURAN_AYAR.formUrl, {
        method: 'POST',
        headers: { 'Content-Type': 'text/plain;charset=utf-8' },
        body: JSON.stringify(veri),
        redirect: 'follow'
      });
      const sonuc = await res.json();
      if (sonuc.ok) {
        form.reset();
        form.querySelectorAll('.hatali').forEach(function (el) { el.classList.remove('hatali'); });
        goster(sonuc.tekrar ? 'Bu adres zaten kayıtlı. Teşekkürler.' : 'Kaydın alındı. Teşekkürler.', 'iyi');
        sayac('kayit-tamam');
      } else {
        const msj = { email: 'E-posta adresi geçersiz görünüyor.', cevap: 'Sorudaki seçeneklerden birini işaretle.', onay: 'Onay kutusu gerekli.' };
        goster(msj[sonuc.error] || 'Kayıt şu an alınamadı. Biraz sonra tekrar dene.', 'kotu');
        btn.disabled = false;
      }
    } catch (e) {
      goster('Bağlantı kurulamadı. Biraz sonra tekrar dene.', 'kotu');
      btn.disabled = false;
    }
  });
})();
