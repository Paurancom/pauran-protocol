# Kayıt formu kurulumu

Form, kayıtları senin Google hesabındaki bir E-Tablo'ya yazar. Sunucu yok, bakım yok. Ayarlar boşken sitede form görünmez; aşağıdaki adımlar bitince görünür hâle gelir.

## A. E-Tablo ve Apps Script (yaklaşık 5 dakika)

1. https://sheets.new adresinde yeni bir E-Tablo aç, adını "Pauran kayıtlar" yap.
2. Menüden **Uzantılar → Apps Script**'i aç.
3. Açılan `Kod.gs` dosyasındaki her şeyi sil, bu klasördeki `Kod.gs`'nin tamamını yapıştır, **Kaydet**'e bas.
4. Üstteki fonksiyon listesinden **kurulum**'u seç, **Çalıştır**'a bas. Google izin isteyecek: hesabını seç; "Google bu uygulamayı doğrulamadı" uyarısında **Gelişmiş → Pauran kayıtlar (güvenli değil) sayfasına git → İzin ver**. (Uyarı, betiği kendin yazdığın için çıkar.) E-Tablo'da "Kayitlar" ve "Ozet" sayfaları oluşur.
5. **Dağıt → Yeni dağıtım**. Dişli simgesinden tür olarak **Web uygulaması**'nı seç.
   - Açıklama: `kayit v1`
   - Şu kullanıcı olarak yürüt: **Ben**
   - Erişimi olanlar: **Herkes** ("Google hesabı olan herkes" değil)
6. **Dağıt**'a bas, çıkan **Web uygulaması URL'sini** kopyala. `https://script.google.com/macros/s/…/exec` ile biter.
7. Bu adresi tarayıcıda aç: `{"ok":true,"servis":"pauran-kayit"}` görmelisin.

## B. GoatCounter (isteğe bağlı, 2 dakika)

1. https://www.goatcounter.com/signup adresinde hesap aç. "Code" alanına `pauran` yaz (alınmışsa başka bir kod).
2. Kodu bana ilet. Ziyaret, hesaplayıcı kullanımı ve kayıt sayıları oradan görünür.

## C. Siteye bağlama

`js/kayit.js` dosyasının en üstündeki iki satırı doldur:

```js
formUrl: 'https://script.google.com/macros/s/BURAYA_KENDI_ADRESIN/exec',
goatcounter: 'pauran',
```

Adresi bana iletirsen bu satırları ben PR'a eklerim; sonra birleştirirsin.

## Sonradan

- `Kod.gs`'yi değiştirirsen: **Dağıt → Dağıtımları yönet → kalem simgesi → Sürüm: Yeni sürüm → Dağıt**. Böyle yapınca adres aynı kalır. "Yeni dağıtım" yeni adres verir.
- Bir kişinin silinme isteği gelirse satırını E-Tablo'dan silmen yeterli.
- Formdaki soru: "Hayır, yalnızca hisse var" cevabı plandaki nitelikli kitle. "Ozet" sayfası toplamı, nitelikli oranı ve 90 günlük eşik durumunu gösterir.
