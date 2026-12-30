"""RAG arama testi. API anahtarı gerektirmez: python -m degerlendirme.rag_testi

Sorgular ilan diliyle yazılmıştır. Ölçüt: doğru parça ilk 1 / ilk 3 sonuç içinde mi?
"""

from app.llm import KOK
from app.rag import arama

SORGULAR = [
    ("PostgreSQL sorgu optimizasyonu Backend Geliştirici", "SQL ve veritabanı sorguları"),
    ("FastAPI ile servis geliştirme Backend Geliştirici", "REST API ve backend geliştirme"),
    ("React bileşenleri Frontend Geliştirici", "Frontend ve kullanıcı arayüzü geliştirme"),
    ("Kod inceleme ve sürüm kontrolü Yazılım Mühendisi", "Git ve ekip halinde yazılım geliştirme"),
    ("Konteyner ve CI/CD deneyimi DevOps Mühendisi", "Bulut, Docker ve dağıtım"),
    ("Power BI ile raporlama Veri Analisti", "Veri analizi ve raporlama"),
    ("Sınıflandırma modeli geliştirme Yapay Zeka Mühendisi", "Makine öğrenmesi ve model değerlendirme"),
    ("Şikayet yönetimi Çağrı Merkezi Temsilcisi", "Müşteri hizmetleri ve zor müşteri"),
    ("Kampanya performansı Sosyal Medya Uzmanı", "Dijital pazarlama ve sosyal medya"),
    ("Bilanço ve mutabakat Muhasebe Uzmanı", "Muhasebe ve finansal analiz"),
    ("Aday mülakat süreçleri İK Uzmanı", "İnsan kaynakları ve işe alım"),
    ("Müzakere becerisi Satış Temsilcisi", "Satış ve ikna"),
    ("Paydaş ve risk takibi Proje Yöneticisi", "Proje yönetimi"),
    ("Takım arkadaşlarıyla uyumlu çalışma", "Ekip çalışması ve iş birliği"),
    ("Baskı altında planlı çalışma", "Zaman yönetimi ve önceliklendirme"),
    ("Yeni teknolojileri hızlı öğrenme", "Öğrenme çevikliği ve bilmediğini kabul etme"),
    ("Sunum ve etkili anlatım", "Sözlü ve yazılı iletişim"),
    ("Sorumluluk alma ve girişimcilik", "Liderlik ve inisiyatif"),
    ("Web uygulama güvenliği", "Siber güvenlik temelleri"),
    ("Hataların kök nedenini bulma", "Problem çözme ve analitik düşünme"),
]


def olc():
    satirlar = []
    for sorgu, beklenen in SORGULAR:
        bulunan = [p["baslik"] for p in arama.ara(sorgu)]
        satirlar.append((sorgu, beklenen, bulunan))
    return satirlar


def main():
    satirlar = olc()
    ilk1 = sum(b[:1] == [d] for _, d, b in satirlar)
    ilk3 = sum(d in b for _, d, b in satirlar)
    n = len(satirlar)
    metin = [
        "# RAG arama testi",
        "",
        "Komut: `python -m degerlendirme.rag_testi` (API anahtarı gerekmez)",
        "",
        f"- Doğru parça ilk sırada: **{ilk1}/{n}**",
        f"- Doğru parça ilk 3 içinde: **{ilk3}/{n}**",
        "",
        "| Sorgu | Beklenen parça | Bulunan ilk parça | İlk 3'te mi? |",
        "|---|---|---|---|",
    ]
    for sorgu, beklenen, bulunan in satirlar:
        metin.append(
            f"| {sorgu} | {beklenen} | {bulunan[0] if bulunan else '-'} | {'evet' if beklenen in bulunan else 'HAYIR'} |"
        )
    hedef = KOK / "degerlendirme" / "sonuclar" / "RAG.md"
    hedef.parent.mkdir(exist_ok=True)
    hedef.write_text("\n".join(metin) + "\n", encoding="utf-8")
    print(f"İlk sırada {ilk1}/{n}, ilk 3'te {ilk3}/{n}. Ayrıntı: {hedef.relative_to(KOK)}")


if __name__ == "__main__":
    main()
