# Mülakat Aynası

CV'ye ve iş ilanına göre Türkçe mülakat yapan, her puanı adayın kendi cümlesinden bir kanıta dayandıran web uygulaması.

**Hazırlayan:** [Hicran Demir], [1306220039]
**Ders sorumlusu:** Doç. Dr. M. Erdem İsenkul

## Ne yapar?

1. CV ile ilanı karşılaştırır, mülakatın odaklanacağı yetkinlikleri çıkarır.
2. Bilgi tabanından ilgili ölçütleri bulup kişiye özel soru sorar. Zayıf cevaptan sonra takip sorusu gelir.
3. Cevabı dört kriterde puanlar. Model her puan için cevaptan alıntı yapmak zorundadır; **alıntının cevapta gerçekten geçtiğini kod kontrol eder**. Doğrulanamayan kriter 5 üzerinden en fazla 2 alır.
4. Araç çağırarak kapanış raporu ve 7 günlük çalışma planı hazırlar.

Sağ üstteki **Kaputun altı** düğmesi her model çağrısının prompt'unu, tekniğini, bulunan kaynakları ve token sayısını gösterir.

## Kullanılan Prompt Engineering teknikleri

| Teknik | Nerede |
|---|---|
| Zero-shot | `promptlar/3_degerlendirme_v1.md` (karşılaştırma tabanı) |
| Role Prompting | Bütün uygulama prompt'ları |
| Few-shot | `promptlar/2_soru.md`, `promptlar/3_degerlendirme_v3.md` |
| Structured Output | `app/semalar.py` |
| Prompt Chaining | `app/zincir.py` |
| RAG | `app/rag.py`, `bilgi_tabani/` |
| Tool Calling | `app/zincir.py` içindeki `ARACLAR`, `app/llm.py` içindeki `aracli` |

## Kurulum

Ücretsiz bir Gemini API anahtarı gerekir: <https://aistudio.google.com/apikey>. Güncel kotanız: <https://aistudio.google.com/rate-limit>.

### Seçenek A: GitHub Codespaces (bilgisayara kurulum gerekmez)

1. Depo sayfasında **Code > Codespaces > Create codespace** seçin ve kurulumun bitmesini bekleyin.
2. `.env.example` dosyasını `.env` adıyla kopyalayıp anahtarınızı yazın.
3. Terminalde çalıştırın:

```bash
uvicorn app.main:app --port 8000
```

4. Sağ altta çıkan **Open in Browser** düğmesine basın.

### Seçenek B: Kendi bilgisayarınız (Python 3.11 veya üstü)

```bash
python -m venv .venv
source .venv/bin/activate        # Windows: .venv\Scripts\activate
pip install -r requirements.txt
cp .env.example .env             # Windows: copy .env.example .env
uvicorn app.main:app --port 8000
```

Tarayıcıda <http://localhost:8000> adresini açın.

> `.env` dosyası `.gitignore` içindedir. API anahtarını asla depoya yüklemeyin.

## Testler

| Komut | Ne ölçer? | API anahtarı |
|---|---|---|
| `python -m pytest` | Kodun doğruluğu (model sahte cevap verir) | gerekmez |
| `python -m degerlendirme.rag_testi` | Aramanın doğru kaynağı bulması | gerekmez |
| `python -m degerlendirme.calistir` | v1, v2 ve v3 prompt'larının gerçek modelle karşılaştırması | gerekir |

Son komut 96 gerçek çağrı yapar ve dakikada 10 istek sınırı nedeniyle en az 10 dakika sürer. Yarıda kalırsa aynı komut kaldığı yerden devam eder. Bitince sonuçları `degerlendirme/sonuclar/` klasörüne kaydeder ve `rapor/RAPOR.md` içindeki tabloyu günceller.

## Klasörler

```
app/             FastAPI uygulaması, prompt zinciri, RAG, puanlama, arayüz
promptlar/       Bütün sistem prompt'ları
bilgi_tabani/    RAG kaynakları
degerlendirme/   Test senaryoları, ölçüm kodu, sonuçlar
testler/         Kod testleri
rapor/           Proje raporu
```

## Sınırlar

- Puanlar işe alım kararı için değil, prova içindir.
- CV ve cevaplar işlenmek üzere Gemini API'ye gönderilir. Ücretsiz sürümde Google bu verileri ürünlerini geliştirmek için kullanabilir; gerçek kişisel bilgi girmeyin. Uygulama bunları diske yazmaz; oturum yalnızca bellekte durur ve sunucu kapanınca silinir.
- Uygulamada kullanıcı girişi yoktur. Herkese açık yayınlanırsa ziyaretçiler API kotanızı harcar.
