# Mülakat Aynası: Proje Raporu

**Hazırlayan:** [AD SOYAD], [ÖĞRENCİ NO]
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

[SONUÇLARDAN SONRA YAZILACAK: Hangi sürüm hangi ölçütte öndeydi? v3'ün aralık dışında kaldığı senaryolar hangileri, neden? Artan token maliyetine değdi mi?]

### 6.3 RAG araması

İlan diliyle yazılmış 20 sorguda doğru parça 20 kez ilk sırada geldi (`degerlendirme/sonuclar/RAG.md`). Sorgular da bilgi tabanı da proje kapsamında hazırlandığı için bu sonuç gerçek ilanlarda beklenecek başarının üst sınırı gibi okunmalıdır.

### 6.4 Kod testleri

`python -m pytest` komutundaki 22 test alıntı denetimini, puan hesabını, takip sorusu kararını, araç çağrısı döngüsünü, kota yönetimini ve hata durumlarını kontrol eder. Bu testlerde model sahte cevap verir, yani model kalitesini ölçmezler.

Testler geliştirme sırasında gerçek bir hata yakaladı: Türkçe küçük harf kuralı `EXPLAIN` kelimesini `explaın`, `API` kelimesini `apı` yapıyor, doğru alıntılar reddediliyordu. Karşılaştırmada `ı` ve `i` aynı harf sayılarak düzeltildi.

## 7. Sınırlar

- Beklenen puan aralıkları bağımsız uzmanlarca değil, proje kapsamında belirlendi. 16 senaryo genelleme için azdır.
- Alıntı denetimi cümlenin cevapta geçtiğini kanıtlar, puanın doğru olduğunu kanıtlamaz.
- Uygulama adayın söylediğinin gerçek olup olmadığını bilemez.
- Oturumlar bellekte tutulur, sunucu yeniden başlarsa kaybolur.
- Ücretsiz API sürümünde gönderilen veriler sağlayıcı tarafından ürün geliştirmede kullanılabilir. Bu yüzden testlerde yalnızca kurgusal CV ve cevaplar kullanıldı.

## 8. Yapay zekâ araçlarının kullanımı

Kod, prompt taslakları, test senaryoları ve bu raporun taslağı Claude ile birlikte hazırlandı. [KENDİ KATKINI YAZ: hangi kararları verdin, neyi değiştirdin, neyi test ettin?]
