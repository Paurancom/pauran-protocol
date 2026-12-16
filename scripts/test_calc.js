// Hesaplayıcı matematiği testi: node scripts/test_calc.js
// index.html içindeki BACKTEST ve CALC bölgelerini alır, DOM olmadan çalıştırır.
const fs=require('fs'), path=require('path'), assert=require('assert');
const html=fs.readFileSync(path.join(__dirname,'..','index.html'),'utf8');
const grab=(a,b)=>{const i=html.indexOf(a), j=html.indexOf(b); if(i<0||j<0) throw new Error('işaret yok: '+a); return html.slice(i,j+b.length);};
const code=grab('/* BACKTEST:BEGIN','/* BACKTEST:END */')+'\nconst MAX_SHARE=0.60, PRICE_MAX_AGE_H=24;\n'+grab('/* CALC:BEGIN','/* CALC:END */')
  +'\nmodule.exports={CRISES,BT,solveShare,combinedPct,verifyNumbers,priceState,crisisPct};';
const m={exports:{}}; new Function('module',code)(m);
const {CRISES,BT,solveShare,verifyNumbers,priceState}=m.exports;
let n=0; const ok=(c,msg)=>{assert.ok(c,msg); n++;};

ok(CRISES.length===BT.nCrises && CRISES.length>=4,'kriz sayısı');
ok(!CRISES.some(c=>c.label==='2021'),'2021 kriz yılı değil (BIST nominal +%26)');
const labels=new Set(CRISES.map(c=>c.label)); ok(labels.size===CRISES.length,'tekrarlanan kriz satırı yok');

const TARGETS=[-5,-10,-15,-20,-30];
const portfolios={
  'sadece BIST':[200000,0,0,0,0,0],
  'BIST+kripto':[150000,50000,0,0,0,0],
  'karışık':[100000,20000,30000,30000,20000,0],
  'altın ağırlıklı':[20000,0,150000,20000,0,10000],
  'sadece mevduat':[0,0,0,0,100000,0],
};
for(const [name,arr] of Object.entries(portfolios)){
  const total=arr.reduce((a,b)=>a+b,0);
  for(const t of TARGETS){
    const s=solveShare(arr,t,CRISES);
    ok(s.p>=0 && s.p<=0.60+1e-12,`${name} ${t}: pay sınır içinde`);
    for(const r of s.rows){
      const v=verifyNumbers(total,s.p,r.R,r.Q);
      // Doğrulama ekranı ile öneri aynı modeli kullanıyor mu?
      ok(Math.abs(v.combPct-r.combined)<1e-9,`${name} ${t} ${r.label}: tek model`);
      ok(Math.abs(v.combGain-(v.keptGain+v.pauranGain))<1e-6,'TL toplamı tutarlı');
      // Karşılanmadığı söylenmeyen her krizde hedef tutuyor mu?
      if(!s.unmet.includes(r.label)) ok(r.combined>=t-1e-9,`${name} ${t} ${r.label}: hedef tutuyor (${r.combined.toFixed(2)})`);
    }
  }
}
// Eski hatanın regresyonu: sadece BIST, −%5 seçilince 2008 doğrulaması −%5'i tutmalı ya da uyarı vermeli
{
  const s=solveShare([200000,0,0,0,0,0],-5,CRISES);
  const r08=s.rows.find(r=>r.label==='2008');
  ok(r08.combined>=-5-1e-9 || s.unmet.includes('2008'),'2008 −%5 ya tutuyor ya uyarı var');
  console.log(`Sadece BIST, −%5: önerilen %${Math.round(s.p*100)}, gereken %${(s.needed*100).toFixed(1)}, karşılanmayan: ${s.unmet.join(',')||'yok'}`);
  s.rows.forEach(r=>console.log(`  ${r.label}: portföy ${r.R.toFixed(1)}  Pauran ${r.Q}  birleşik ${r.combined.toFixed(1)}`));
}
{
  const s=solveShare([200000,0,0,0,0,0],-20,CRISES);
  console.log(`Sadece BIST, −%20: önerilen %${Math.round(s.p*100)}, karşılanmayan: ${s.unmet.join(',')||'yok'}`);
}
// Fiyat tazeliği
const now=Date.parse('2026-12-15T20:00:00Z');
const mk=(h,status='live')=>{const t=new Date(now-h*3600000).toISOString();return{status,usd_try:{value:51.2,fetched_at:t},gold_try_gram:{value:6040,fetched_at:t},silver_try_gram:{value:75,fetched_at:t}};};
ok(priceState(mk(1),now).ok,'1 saatlik canlı fiyat geçerli');
ok(!priceState(mk(30),now).ok,'30 saatlik fiyat geçersiz');
ok(!priceState(mk(1,'seed'),now).ok,'tohum değer geçersiz');
const bad=mk(1); bad.silver_try_gram.value=2500; ok(!priceState(bad,now).ok,'aralık dışı gümüş reddedilir');
ok(!priceState(null,now).ok,'veri yoksa geçersiz');
console.log(`\n${n} kontrol geçti.`);
