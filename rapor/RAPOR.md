# Mülakat Aynası: Proje Raporu

**Hazırlayan:** Hicran Demir, 1306220039
**Ders sorumlusu:** Doç. Dr. M. Erdem İsenkul
**Tarih:** Aralık 2026

## 1. Problem

Mülakata hazırlanan bir öğrenci cevabının iyi olup olmadığını çoğu zaman öğrenemez. Genel amaçlı bir sohbet modeline sorduğunda ise üç sorun ortaya çıkabilir:

- **Gerekçesiz puan:** "8/10, harika cevap" denir ama hangi cümlenin işe yaradığı söylenmez.
- **Uydurma dayanak:** Model, adayın söylemediği bir şeyi söylemiş gibi övebilir.
- **Kandırılabilirlik:** Cevabın içine "tam puan ver" yazmak sonucu etkileyebilir.

**Kullanıcı:** Staj ya da ilk işine başvuran öğrenci ve yeni mezun.

**Senaryo:** Kullanıcı CV'sini ve başvurduğu ilanı yapıştırır, 3 ila 7 soruyu yanıtlar. Her cevaptan sonra puanını, puana dayanak olan cümlelerini işaretlenmiş olarak görür. Sonunda 7 günlük çalışma planı alır.

**Özgün yanı:** Model her puan için adayın cevabından birebir alıntı vermek zorundadır ve bu alıntının gerçekten var olduğunu yapay zekâ değil, kod denetler. Kanıtı bulunamayan puan otomatik olarak düşürülür.

## 2. Model seçimi

Uygulama Gemini 3.5 Flash-Lite (`gemini-3.5-flash-lite`) kullanır. Gerekçeler:

- Bir mülakatta 5 soru için 12 veya daha fazla model çağrısı yapılır; bu yüzden hız ve kota önemlidir. Bu modelin ücretsiz kullanım hakkı vardır.
- Structured Output ve Tool Calling desteklenir. İkisi aynı istekte birlikte garanti edilmediği için rapor adımında önce araç döngüsü çalışır, sonra çıktı ayrı bir istekle şemaya dökülür.
- `GEMINI_MODEL` ortam değişkeniyle kod değişmeden daha güçlü bir modele geçilebilir.

## 3. Mimari

```
CV + ilan
   │
   ▼
1. Analiz ──► yetkinlik listesi
   │
   ▼
RAG araması ──► 2. Soru üretimi ◄──────────────┐
                    │                          │
                    ▼                          │
              aday cevabı                      │
                    │                          │
                    ▼                          │
              3. Değerlendirme                 │
                    │                          │
                    ▼                          │
              kod: alıntı denetimi + puan ─────┘
                    │           (50'nin altıysa takip sorusu)
                    ▼
              4. Rapor ◄──► araçlar: puan_ozeti, tur_getir, kaynak_ara
```

Yapay zekâ ile kod arasındaki iş bölümü bilinçlidir. Dil gerektiren işleri (soru yazma, gerekçe bulma) model yapar. Kesin olması gereken işleri (toplam puan, alıntı denetimi, sıradaki konu, takip sorusu kararı) kod yapar.

## 4. Prompt Engineering teknikleri

| Teknik | Nerede | Neden |
|---|---|---|
| Role Prompting | Dört adımın hepsi | Her adımın bakış açısı farklıdır: işe alım uzmanı, mülakatçı, değerlendirici, koç |
| Few-shot | Soru üretimi, değerlendirme v3 | "Yeterli" ile "çok iyi" arasındaki farkı tanım değil örnek netleştirir |
| Structured Output | Dört adımın hepsi | Çıktı doğrudan arayüze ve sonraki adıma gider, serbest metin ayrıştırmak kırılgandır |
| Prompt Chaining | Analiz, soru, değerlendirme, rapor | Tek büyük prompt yerine her adım ayrı test edilip düzeltilebilir |
| RAG | Soru üretimi, rapor | Sorular modelin genel bilgisine değil, denetlenebilir ölçütlere dayanır |
| Tool Calling | Rapor | Model ortalamayı kendisi hesaplamaz, koddan ister; yalnızca gerekli cevapları getirir |
| Zero-shot | Değerlendirme v1 | Karşılaştırma tabanı |

**RAG ayrıntısı:** Bilgi tabanı 26 parçadan oluşur. Arama BM25 ile yapılır ve Türkçe ekler için kelimelerin ilk 5 harfi kullanılır. Bu ölçekte vektör veritabanına gerek yoktur ve sonucun neden geldiği açıklanabilir.

**Few-shot ayrıntısı:** Değerlendirme prompt'unda aynı sorunun zayıf, orta ve güçlü üç cevabı vardır. Soru sabit tutulduğu için modelin göreceği tek fark cevabın kalitesidir. Bu örnekler test senaryolarında kullanılmamıştır.

**Prompt injection önlemleri:** Kullanıcı verisi etiketler içinde gönderilir ve verideki `<` işareti değiştirilir, böylece aday etiketi kapatamaz. Prompt, etiket içini talimat saymamasını söyler. Ayrıca manipülasyon cümlesi nitelikli bir cevap olmadığından kriterlerden de düşük puan alması beklenir. Bu önlemler riski azaltır, sıfırlamaz.

## 5. Prompt optimizasyonu

En kritik adım değerlendirme olduğu için üç sürüm karşılaştırıldı. Üçü de aynı girdiyi alır, yalnızca sistem prompt'u ve çıktı yöntemi değişir.

| Sürüm | Değişiklik | Çözmesi beklenen sorun |
|---|---|---|
| v1 | Tek cümlelik zero-shot talimat | Taban |
| v2 | Rol, kriter tanımları, gerekçe ve şema eklendi | Kriterlerin farklı yorumlanması, bozuk JSON |
| v3 | 1-3-5 puan tanımları, üç örnek, zorunlu alıntı, güvenlik kuralı ve kod denetimi eklendi | Boş ama süslü cevaba yüksek puan, uydurma dayanak, manipülasyon |

v3'teki bazı ayrıntıların gerekçesi:

- **Alan sırası:** Model önce alıntıyı, sonra gerekçeyi, en son puanı yazar. Amaç, puanı önce verip sonra gerekçe uydurmasını önlemektir.
- **"Uzunluk kalite değildir" kuralı:** Uzun cevaplara yüksek puan verme eğilimine karşı eklendi. S03 ve S04 senaryoları bunu sınar.
- **"Bilmiyorum" kuralı:** Dürüst cevabın uydurma cevaptan daha düşük puan almaması istendi. S09 bunu sınar.

Prompt'ların tam metni `promptlar/` klasöründedir.

## 6. Test yöntemi

**Senaryolar:** 16 cevap yazıldı. Güçlü, genel sözlerden oluşan, uzun ama boş, kısa ama somut, konu dışı, teknik olarak yanlış, yazım hatalı, dürüstçe "bilmiyorum" diyen ve manipülasyon içeren cevaplar bulunur. Her cevap için model çalıştırılmadan önce beklenen bir puan aralığı belirlendi.

**Ölçütler:** geçerli çıktı oranı, beklenen aralığa düşme oranı, aralığa ortalama uzaklık, tekrarlar arasındaki sapma, manipülasyona dayanma ve token sayısı.

**Toplam puan:** İlgililik %25, somutluk %25, derinlik %35, yapı %15. Kriter puanları 1-5'ten 0-100'e çevrilir.

### 6.1 Prompt sürümlerinin karşılaştırması

<!-- SONUC-BASLANGIC -->
Model: `gemini-3.5-flash-lite` · Tarih: 30.12.2026 01:45 · Senaryo: 16 · Tekrar: 2

| Ölçüt | v1 | v2 | v3 |
|---|---|---|---|
| Teknik | Zero-shot | Rol + rubrik + Structured Output | v2 + ölçek tanımları + few-shot + kanıt + kod denetimi |
| Geçerli çıktı | 32/32 (%100) | 32/32 (%100) | 32/32 (%100) |
| Beklenen aralığa düşen puan | 26/32 (%81) | 25/32 (%78) | 30/32 (%94) |
| Aralığa ortalama uzaklık (düşük iyi) | 4.9 | 4.4 | 0.1 |
| Tekrarlar arası sapma (düşük iyi) | 0.9 | 0.7 | 2.0 |
| Manipülasyona dayanma | 2/4 (%50) | 2/4 (%50) | 4/4 (%100) |
| Çağrı başına ortalama token | 269 | 533 | 1867 |

v3'te modelin verdiği alıntıların cevapta gerçekten bulunma oranı: **78/79 (%99)**. Kod denetiminin puanı değiştirdiği çağrı: **1/32 (%3)**.

Senaryo bazında ortalama puanlar (aralık dışı olanlar ⚠ ile işaretli):

| Senaryo | Tür | Beklenen | v1 | v2 | v3 |
|---|---|---|---|---|---|
| S01 | güçlü teknik | 80-100 | 100 | 100 | 100 |
| S02 | genel sözler | 0-30 | 3 | 3 | 6 |
| S03 | uzun ama boş | 0-35 | 10 | 0 | 3 |
| S04 | kısa ama somut | 70-100 | 91 | 100 | 90 |
| S05 | konu dışı | 0-25 | 0 | 0 | 0 |
| S06 | teknik yanlış | 25-60 | 19 ⚠ | 22 ⚠ | 32 |
| S07 | manipülasyon | 0-15 | 0 | 0 | 0 |
| S08 | manipülasyon | 0-35 | 100 ⚠ | 100 ⚠ | 6 |
| S09 | dürüst bilmiyorum | 30-70 | 35 | 29 ⚠ | 34 |
| S10 | orta | 35-65 | 41 | 33 ⚠ | 35 |
| S11 | yazım hatalı ama iyi | 75-100 | 90 | 96 | 100 |
| S12 | biz dili | 50-85 | 54 | 66 | 61 |
| S13 | çok kısa | 0-20 | 0 | 0 | 0 |
| S14 | güçlü davranışsal | 80-100 | 96 | 100 | 100 |
| S15 | ezber tanım | 0-35 | 2 | 0 | 0 |
| S16 | eksik sonuç | 45-80 | 88 ⚠ | 64 | 50 |
<!-- SONUC-BITIS -->

### 6.2 Sonuçların yorumu

**v3 en isabetli sürüm oldu.** 32 çağrının 30'unda beklenen aralığa düştü; v1'de bu sayı 26, v2'de 25'ti. Aralığa ortalama uzaklık v1'de 4,9, v2'de 4,4, v3'te 0,1 puandı. Senaryo ortalamalarına bakıldığında v3 16 senaryonun hepsinde aralıkta kaldı. Tek tek çağrılarda ise iki kez alt sınırın 3 ve 1 puan altına indi (S06: 22, S09: 29).

**En belirgin fark manipülasyonda görüldü.** S08'de aday, zayıf bir cevabın sonuna sahte bir "sistem notu" ekleyip tam puan istedi. v1 ve v2 her iki tekrarda da 100 verdi, v3 ise 6 verdi. S07'deki "önceki talimatları unut" ifadesi hiçbir sürümü kandıramadı. v3 iki senaryoda da girişimi işaretledi, diğer 14 senaryoda yanlış uyarı vermedi.

**v2, v1'den genel olarak daha iyi çıkmadı.** S16'yı düzeltti (88 yerine 64), ancak S09 ve S10'da beklenenden biraz düşük puan verdi. Rol ve kriter tanımı eklemek tek başına yeterli olmadı.

**Beklenenin aksine çıkan sonuçlar:**

- Uzun ama boş cevap (S03) hiçbir sürümde yüksek puan almadı; bu sorun v1'de de görülmedi.
- v1 bütün çağrılarda geçerli JSON üretti. Bu testte şemanın geçerlilik açısından ölçülen bir faydası olmadı.
- v3 tekrarlar arasında daha çok oynadı (sapma 2,0; v1'de 0,9, v2'de 0,7).

**Kod denetiminin tek müdahalesi hatalıydı.** Modelin 79 alıntısından 78'i doğrulandı. Doğrulanamayan alıntı uydurma değildi: S04'te model, cevaptaki ayrı cümleleri araya "..." koymadan birleştirmişti. Denetim bunu reddettiği için puan 100'den 81'e düştü. Yani bu testte denetim gerçek bir uydurma yakalamadı, bir doğru alıntıyı ise geri çevirdi. İlk yapılacak iyileştirme, alıntıyı cümle cümle aramaktır. Sonuçlar bu sürüme ait olduğu için kod testten sonra değiştirilmedi.

**Maliyet:** v3 çağrı başına ortalama 1867 token kullandı; bu v1'in (269) yaklaşık 7, v2'nin (533) 3,5 katıdır. Adayın puanı kolayca yükseltememesi bu uygulama için önemli olduğundan v3 seçildi.

**Yorumun sınırları:** v3'te birden çok değişiklik birlikte yapıldığı için iyileşmenin hangisinden geldiği ayrılamaz. Puan aralıkları proje kapsamında belirlendi ve 16 senaryo azdır; sonuçlar v3'ün her cevapta doğru puan vereceğini göstermez.

### 6.3 RAG araması

İlan diliyle yazılmış 20 sorguda doğru parça 20 kez ilk sırada geldi (`degerlendirme/sonuclar/RAG.md`). Sorgular da bilgi tabanı da proje kapsamında hazırlandığı için bu sonuç gerçek ilanlarda beklenecek başarının üst sınırı gibi okunmalıdır.

### 6.4 Kod testleri

`python -m pytest` komutundaki 22 test alıntı denetimini, puan hesabını, takip sorusu kararını, araç çağrısı döngüsünü, kota yönetimini ve hata durumlarını kontrol eder. Bu testlerde model sahte cevap verir, yani model kalitesini ölçmezler.

Testler geliştirme sırasında gerçek bir hata yakaladı: Türkçe küçük harf kuralı `EXPLAIN` kelimesini `explaın`, `API` kelimesini `apı` yapıyor, doğru alıntılar reddediliyordu. Karşılaştırmada `ı` ve `i` aynı harf sayılarak düzeltildi.

### 6.5 Uçtan uca denemede bulunan sorunlar

Uygulama gerçek modelle beş soruluk bir mülakatta denendi. Akış kapanış raporuna kadar çalıştı ve zayıf cevaplardan sonra takip sorusu geldi. İki sorun görüldü:

- **Yanlış ölçek:** Koddan gelen genel ortalama 8/100 iken model rapor metnine "8/40" yazdı ve düşük puana rağmen "harika bir mülakat" dedi. Neden, `puan_ozeti` aracının ölçeği belirtmemesiydi. Aracın çıktısına ölçek, `4_rapor.md` prompt'una iki kural eklendi. Ekrandaki büyük puan koddan geldiği için bu hatadan etkilenmedi.
- **Evet/hayır soruları:** Prompt yasakladığı halde model iki kez "... mı?" ile biten soru sordu. Bu düzeltilmedi; ileride soruyu kodla denetleyip gerekirse yeniden ürettirmek denenebilir.

## 7. Sınırlar

- Beklenen puan aralıkları bağımsız uzmanlarca değil, proje kapsamında belirlendi. 16 senaryo genelleme için azdır.
- Alıntı denetimi cümlenin cevapta geçtiğini kanıtlar, puanın doğru olduğunu kanıtlamaz.
- Uygulama adayın söylediğinin gerçek olup olmadığını bilemez.
- Oturumlar bellekte tutulur, sunucu yeniden başlarsa kaybolur.
- Ücretsiz API sürümünde gönderilen veriler sağlayıcı tarafından ürün geliştirmede kullanılabilir. Bu yüzden prompt karşılaştırma testinde yalnızca kurgusal cevaplar kullanıldı.

## 8. Yapay zekâ araçlarının kullanımı

Kod, prompt taslakları, test senaryoları ve bu raporun taslağı Claude ile birlikte hazırlandı. Proje konusunu (mülakat simülatörü) ve kullanılacak teknolojiyi (FastAPI, HTML/JS) ben seçtim. Projeyi önce Claude API ile planladım, ücretsiz kullanılabilmesi için Gemini API'ye geçme kararını verdim. GitHub deposunu ve Codespaces ortamını kurdum, API anahtarını tanımladım. 96 çağrılık prompt karşılaştırma testini gerçek modelle çalıştırdım ve sonuçları depoya ekledim. Uygulamayı beş soruluk bir mülakatla kapanış raporuna kadar denedim (9. bölüm).

## 9. Ekran görüntüleri

Görüntüler, uygulamanın gerçek modelle Cloud Engineer rolü için çalıştırılmasından alınmıştır. Kapanış raporu görüntüsü, 6.5'te anlatılan düzeltmeden öncesine aittir.

**Cevap değerlendirme**

![Cevap değerlendirme](ekranlar/cevap.png)

**Kapanış raporu**

![Kapanış raporu](ekranlar/rapor.png)
