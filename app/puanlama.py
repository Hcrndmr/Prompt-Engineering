"""Puan hesabı ve alıntı doğrulama. Burada yapay zekâ yoktur, yalnızca kod vardır."""

import re

# Ağırlıklar toplamı 1'dir.
AGIRLIKLAR = {"ilgililik": 0.25, "somutluk": 0.25, "derinlik": 0.35, "yapi": 0.15}
KANITSIZ_TAVAN = 2


def toplam_puan(puanlar):
    """1-5 arası kriter puanlarını 0-100 ölçeğine çevirir. Hepsi 3 ise sonuç 50'dir."""
    return round(sum(a * (puanlar[k] - 1) / 4 for k, a in AGIRLIKLAR.items()) * 100)


def kucult(metin):
    """Küçük harfe çevirir ve bütün i/ı harflerini 'i' yapar. Türkçe kural tek başına
    uygulanırsa EXPLAIN 'explaın', API 'apı' olur ve eşleşmeler kaçar."""
    return metin.replace("İ", "i").lower().replace("ı", "i")


def _sadelestir(metin):
    """Küçük harfe çevirir, noktalama yerine tek boşluk koyar.
    Her karakterin özgün metindeki yerini de döndürür."""
    harfler, yerler = [" "], [0]
    for i, h in enumerate(metin):
        h = kucult(h)[:1]
        if h.isalnum():
            harfler.append(h)
            yerler.append(i)
        elif harfler[-1] != " ":
            harfler.append(" ")
            yerler.append(i)
    if harfler[-1] != " ":
        harfler.append(" ")
        yerler.append(len(metin))
    return "".join(harfler), yerler


def alinti_bul(alinti, cevap):
    """Alıntı cevapta geçiyorsa [(başlangıç, bitiş), ...] döndürür, geçmiyorsa boş liste.
    'a ... b' biçimindeki alıntılarda her parça ayrı ayrı aranır."""
    sade_cevap, yerler = _sadelestir(cevap)
    araliklar = []
    for parca in re.split(r"\.\.\.|…", alinti):
        sade_parca, _ = _sadelestir(parca)
        if not sade_parca.strip():
            continue
        yer = sade_cevap.find(sade_parca)  # iki uçtaki boşluklar kelime sınırını korur
        if yer < 0:
            return []
        bas = yerler[yer + 1]
        son = yerler[yer + len(sade_parca) - 2] + 1
        araliklar.append((bas, son))
    return araliklar


def kanit_denetle(degerlendirme, cevap):
    """Model çıktısını (dict) denetler: kanıtı doğrulanamayan kriter en fazla 2 alabilir."""
    kriterler = {}
    for ad in AGIRLIKLAR:
        k = dict(degerlendirme[ad])
        k["model_puani"] = k["puan"]
        k["araliklar"] = alinti_bul(k["alinti"], cevap)
        k["kanitli"] = bool(k["araliklar"])
        if not k["kanitli"]:
            k["puan"] = min(k["puan"], KANITSIZ_TAVAN)
        kriterler[ad] = k
    return kriterler, toplam_puan({ad: k["puan"] for ad, k in kriterler.items()})
