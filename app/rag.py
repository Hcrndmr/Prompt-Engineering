"""RAG'in arama (retrieval) kısmı: bilgi_tabani/*.md üzerinde BM25 araması.

Neden vektör veritabanı değil? Bilgi tabanı onlarca parçadan oluşuyor. BM25 bu ölçekte
ek servis istemez ve bir parçanın neden seçildiği kelime kelime açıklanabilir.
"""

import math
import re
from collections import Counter

from .llm import KOK
from .puanlama import kucult

K1, B = 1.5, 0.75
DURAK = set(
    "ve veya ile bir bu şu için gibi daha çok en de da ki mi ne nasıl olan olarak "
    "iyi cevapta zayıf sinyal örnek soru sorular anahtar".split()
)


def kelimeler(metin):
    """Türkçe ekleri kabaca atmak için her kelimenin ilk 5 harfi alınır (sorguları -> sorgu)."""
    return [k[:5] for k in re.findall(r"[^\W_]+", kucult(metin)) if len(k) > 1 and k not in DURAK]


def parcalari_oku():
    """Her '## Başlık' bölümü bir parçadır."""
    parcalar = []
    for dosya in sorted((KOK / "bilgi_tabani").glob("*.md")):
        for bolum in re.split(r"^## ", dosya.read_text(encoding="utf-8"), flags=re.M)[1:]:
            baslik, _, govde = bolum.partition("\n")
            parcalar.append({"baslik": baslik.strip(), "metin": govde.strip(), "dosya": dosya.name})
    return parcalar


class Arama:
    def __init__(self, parcalar):
        self.parcalar = parcalar
        # Başlık iki kez sayılır, böylece konu başlığı eşleşmeleri öne geçer.
        self.torbalar = [Counter(kelimeler(f"{p['baslik']} {p['baslik']} {p['metin']}")) for p in parcalar]
        self.boylar = [sum(t.values()) for t in self.torbalar]
        self.ortalama = sum(self.boylar) / len(self.boylar)
        self.gecis = Counter(k for t in self.torbalar for k in t)

    def ara(self, sorgu, adet=3):
        n = len(self.parcalar)
        sonuc = []
        for parca, torba, boy in zip(self.parcalar, self.torbalar, self.boylar):
            puan = 0.0
            for k in set(kelimeler(sorgu)):
                f = torba[k]
                if f:
                    idf = math.log(1 + (n - self.gecis[k] + 0.5) / (self.gecis[k] + 0.5))
                    puan += idf * f * (K1 + 1) / (f + K1 * (1 - B + B * boy / self.ortalama))
            if puan > 0:
                sonuc.append({**parca, "puan": round(puan, 2)})
        return sorted(sonuc, key=lambda p: -p["puan"])[:adet]


arama = Arama(parcalari_oku())


def baglam(parcalar):
    """Bulunan parçaları prompt'a eklenecek metne çevirir."""
    if not parcalar:
        return "(İlgili kaynak bulunamadı.)"
    return "\n\n".join(f"[{p['baslik']}]\n{p['metin']}" for p in parcalar)
