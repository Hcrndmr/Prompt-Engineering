"use strict";

const $ = (id) => document.getElementById(id);
const KRITERLER = { ilgililik: "İlgililik", somutluk: "Somutluk", derinlik: "Derinlik", yapi: "Yapı" };
const DURUMLAR = { guclu: "güçlü", kismi: "kısmi", eksik: "CV'de yok" };
let oturum = null;
let soruNo = 1;
let soru = null;

// Metinler her zaman textContent ile yazılır; model çıktısı asla HTML olarak yorumlanmaz.
function ekle(ebeveyn, etiket, metin, sinif) {
  const e = document.createElement(etiket);
  if (metin !== undefined) e.textContent = metin;
  if (sinif) e.className = sinif;
  ebeveyn.append(e);
  return e;
}

async function istek(yol, govde) {
  const form = govde instanceof FormData;
  const y = await fetch(yol, {
    method: "POST",
    headers: form ? {} : { "Content-Type": "application/json" },
    body: form ? govde : JSON.stringify(govde || {}),
  });
  const veri = await y.json().catch(() => ({}));
  if (!y.ok) {
    throw new Error(typeof veri.detail === "string" ? veri.detail : "Girdiğin bilgileri kontrol edip tekrar dene.");
  }
  return veri;
}

// Düğmeleri kilitler, bekleme yazısını gösterir, hatayı ekrana yazar.
async function calistir(bekleme, is) {
  const dugmeler = document.querySelectorAll("main button");
  dugmeler.forEach((d) => (d.disabled = true));
  $("uyari").hidden = true;
  $("bekle").textContent = bekleme;
  $("bekle").hidden = false;
  try {
    await is();
  } catch (h) {
    $("uyari").textContent = h instanceof TypeError ? "Sunucuya ulaşılamadı. Uygulama çalışıyor mu?" : h.message;
    $("uyari").hidden = false;
    $("uyari").scrollIntoView({ block: "center" });
  } finally {
    dugmeler.forEach((d) => (d.disabled = false));
    $("bekle").hidden = true;
  }
}

function analizGoster(a) {
  $("analiz").querySelector("summary").textContent = `${a.rol}: ${a.ozet}`;
  const liste = $("analiz").querySelector("ul");
  liste.replaceChildren();
  for (const y of a.yetkinlikler) {
    const li = ekle(liste, "li");
    ekle(li, "strong", y.ad);
    li.append(` (${DURUMLAR[y.durum]})${y.cv_kaniti ? `: “${y.cv_kaniti}”` : ""}`);
  }
}

function soruGoster(s, no) {
  soru = s;
  soruNo = no;
  $("cevap-form").hidden = !s;
  $("bitti").hidden = !!s;
  if (!s) return;
  $("soru-ust").textContent = `Soru ${no} / ${oturum.adet}, ${s.yetkinlik}${s.takip ? " (takip sorusu)" : ""}`;
  $("soru").textContent = s.soru;
  $("neden").textContent = s.neden;
  $("cevap").value = "";
}

// Doğrulanmış alıntıları cevabın içinde işaretler. Çakışan alıntılar parçalara bölünür.
function isaretliCevap(kutu, cevap, kriterler) {
  const harfler = Array.from(cevap); // Python ile aynı sayım için (emoji = 1 karakter)
  const sahipler = harfler.map(() => []);
  for (const [ad, k] of Object.entries(kriterler)) {
    for (const [bas, son] of k.araliklar) for (let i = bas; i < son; i++) sahipler[i].push(ad);
  }
  for (let i = 0; i < harfler.length; ) {
    const anahtar = sahipler[i].join(" ");
    let j = i;
    while (j < harfler.length && sahipler[j].join(" ") === anahtar) j++;
    const metin = harfler.slice(i, j).join("");
    if (anahtar) {
      const m = ekle(kutu, "mark", metin);
      m.dataset.kriter = anahtar;
      m.title = sahipler[i].map((a) => KRITERLER[a]).join(", ");
    } else {
      kutu.append(metin);
    }
    i = j;
  }
}

function turGoster(s, cevap, d) {
  const kart = ekle($("tutanak"), "article", undefined, "tur");
  const ust = ekle(kart, "div", undefined, "tur-ust");
  ekle(ust, "h2", s.soru);
  const p = ekle(ust, "div", d.toplam, "puan");
  ekle(p, "small", " / 100");
  const metin = ekle(kart, "div", undefined, "cevap-metni");
  isaretliCevap(metin, cevap, d.kriterler);
  if (d.manipulasyon_girisimi) {
    ekle(kart, "p", "Bu cevap değerlendirmeyi yönlendirmeye çalışan ifadeler içeriyor. Onlar dikkate alınmadı.", "kanitsiz");
  }
  for (const [ad, k] of Object.entries(d.kriterler)) {
    const satir = ekle(kart, "div", undefined, "kriter");
    ekle(satir, "strong", KRITERLER[ad]);
    const kutular = ekle(satir, "span", undefined, "kutular");
    kutular.setAttribute("role", "img");
    kutular.setAttribute("aria-label", `5 üzerinden ${k.puan}`);
    for (let i = 1; i <= 5; i++) ekle(kutular, "i", undefined, i <= k.puan ? "dolu" : "");
    const g = ekle(satir, "p", k.gerekce);
    if (k.puan < k.model_puani) {
      ekle(g, "span", ` Cevabında kanıt doğrulanamadığı için ${k.model_puani} yerine ${k.puan} verildi.`, "kanitsiz");
    }
    const sec = (acik) =>
      metin.querySelectorAll("mark").forEach((m) =>
        m.classList.toggle("secili", acik && m.dataset.kriter.split(" ").includes(ad)));
    satir.addEventListener("mouseenter", () => sec(true));
    satir.addEventListener("mouseleave", () => sec(false));
  }
  ekle(kart, "h3", "İyi yaptığın");
  ekle(kart, "p", d.guclu_yon);
  ekle(kart, "h3", "Bir sonrakinde değiştir");
  ekle(kart, "p", d.gelistirme);
  const ayrinti = ekle(kart, "details");
  ekle(ayrinti, "summary", "Daha iyi cevap iskeleti ve aranan noktalar");
  ekle(ayrinti, "p", d.iskelet);
  const ul = ekle(ayrinti, "ul");
  d.beklenen_noktalar.forEach((n) => ekle(ul, "li", n));
  return kart;
}

function raporGoster(r) {
  const k = $("rapor");
  k.replaceChildren();
  ekle(k, "h1", "Kapanış raporu").tabIndex = -1;
  const p = ekle(k, "p", r.puanlar.genel, "puan");
  ekle(p, "small", " / 100 genel ortalama");
  ekle(k, "p", r.genel_degerlendirme);
  for (const [ad, o] of Object.entries(r.puanlar.kriter_ortalamalari)) {
    const s = ekle(k, "div", undefined, "kriter");
    ekle(s, "strong", KRITERLER[ad]);
    ekle(s, "span", `${o.toLocaleString("tr-TR")} / 5`);
  }
  for (const [baslik, liste] of [["Güçlü yönlerin", r.guclu_yonler], ["Öncelikli gelişim", r.oncelikli_gelisim]]) {
    ekle(k, "h3", baslik);
    const ul = ekle(k, "ul");
    liste.forEach((m) => ekle(ul, "li", m));
  }
  ekle(k, "h3", "7 günlük çalışma planı");
  for (const g of r.calisma_plani) {
    const satir = ekle(k, "p");
    ekle(satir, "strong", `${g.gun}: `);
    satir.append(g.gorev);
  }
  const e = ekle(k, "div", undefined, "eylem");
  ekle(e, "button", "Yazdır veya PDF kaydet", "sade").onclick = () => window.print();
  ekle(e, "button", "Yeni mülakat", "ana").onclick = () => location.reload();
  k.hidden = false;
  k.querySelector("h1").focus();
}

function izEkle(izler) {
  const kutu = $("izler");
  if (!kutu.querySelector(".iz")) kutu.replaceChildren();
  for (const iz of izler) {
    const d = ekle(kutu, "div", undefined, "iz");
    ekle(d, "strong", iz.adim);
    ekle(d, "p", iz.teknikler.join(" + "));
    ekle(d, "p", `${iz.model}, ${iz.girdi_token} girdi ve ${iz.cikti_token} çıktı token, ${(iz.sure_ms / 1000).toLocaleString("tr-TR", { maximumFractionDigits: 1 })} sn`, "not");
    if (iz.kaynaklar) ekle(d, "p", `RAG ile bulunan: ${iz.kaynaklar.map((k) => `${k.baslik} (${k.puan})`).join(", ") || "yok"}`);
    if (iz.araclar) ekle(d, "p", `Çağrılan araçlar: ${iz.araclar.map((a) => a.ad).join(", ") || "yok"}`);
    const bolumler = [["Sistem prompt'u", iz.sistem], ["Kullanıcı mesajı", iz.kullanici]];
    if (iz.araclar) bolumler.push(["Araç çağrıları", JSON.stringify(iz.araclar, null, 2)]);
    bolumler.push(["Ham çıktı", JSON.stringify(iz.cikti, null, 2)]);
    for (const [ad, icerik] of bolumler) {
      const ac = ekle(d, "details");
      ekle(ac, "summary", ad);
      ekle(ac, "pre", icerik);
    }
  }
}

$("giris-form").addEventListener("submit", (o) => {
  o.preventDefault();
  calistir("CV ve ilan karşılaştırılıyor, ilk soru hazırlanıyor", async () => {
    const adet = Number($("adet").value);
    const y = await istek("/api/oturum", { cv: $("cv").value, ilan: $("ilan").value, soru_sayisi: adet });
    oturum = { id: y.id, adet };
    izEkle(y.iz);
    analizGoster(y.analiz);
    $("giris").hidden = true;
    $("mulakat").hidden = false;
    soruGoster(y.soru, y.soru_no);
    $("soru").focus();
  });
});

$("cevap-form").addEventListener("submit", (o) => {
  o.preventDefault();
  const cevap = $("cevap").value.trim();
  if (!cevap) return;
  calistir("Cevabın değerlendiriliyor", async () => {
    const y = await istek(`/api/oturum/${oturum.id}/cevap`, { soru_no: soruNo, cevap });
    izEkle(y.iz);
    const kart = turGoster(soru, cevap, y.degerlendirme);
    soruGoster(y.soru, y.soru_no);
    kart.scrollIntoView({ block: "start" });
  });
});

$("rapor-dugme").addEventListener("click", () =>
  calistir("Rapor hazırlanıyor", async () => {
    const y = await istek(`/api/oturum/${oturum.id}/rapor`);
    izEkle(y.iz);
    $("bitti").hidden = true;
    raporGoster(y.rapor);
  }));

$("cv-dosya").addEventListener("change", (o) => {
  const dosya = o.target.files[0];
  if (!dosya) return;
  calistir("PDF okunuyor", async () => {
    const form = new FormData();
    form.append("dosya", dosya);
    $("cv").value = (await istek("/api/cv-oku", form)).metin;
  });
  o.target.value = "";
});

$("kaput-dugme").addEventListener("click", () => {
  const acik = $("kaput").hidden;
  $("kaput").hidden = !acik;
  $("kaput-dugme").setAttribute("aria-expanded", acik);
});

$("ornek").addEventListener("click", () => {
  $("cv").value = `Deniz Örnek (kurgusal aday)
Bilgisayar Mühendisliği, 4. sınıf

Deneyim
- Yazılım stajı, 40 iş günü: Python ve FastAPI ile sipariş raporlama servisi geliştirdim. PostgreSQL üzerinde rapor sorguları yazdım.
- Bitirme projesi, 3 kişilik ekip: Kampüs etkinlik uygulaması. Backend kısmını ben yaptım, Git ile çalıştık.

Beceriler: Python, FastAPI, PostgreSQL, Git, temel HTML ve CSS
Kulüp: Bilişim kulübünde etkinlik sorumlusu`;
  $("ilan").value = `Junior Backend Geliştirici

Aradığımız özellikler:
- Python ile REST API geliştirme (tercihen FastAPI)
- SQL bilgisi, sorgu performansını inceleyebilme
- Git ile ekip halinde çalışma ve kod inceleme
- Docker hakkında temel bilgi
- Problemi sorgulayan, bilmediğini açıkça söyleyen ve hızlı öğrenen`;
});

fetch("/api/durum").then((y) => y.json()).then((d) => {
  if (!d.anahtar_var) {
    $("uyari").textContent = "GEMINI_API_KEY tanımlı değil. Mülakat başlatmak için README'deki kurulum adımını tamamla.";
    $("uyari").hidden = false;
  }
}).catch(() => {});
