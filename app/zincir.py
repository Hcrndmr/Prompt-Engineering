"""Prompt Chaining: her adımın çıktısı bir sonrakinin girdisidir.

analiz_et -> soru_uret -> degerlendir -> (soru_uret ...) -> rapor_yaz
"""

import json
import re

from . import llm, semalar
from .puanlama import AGIRLIKLAR, kanit_denetle, toplam_puan
from .rag import arama, baglam

TAKIP_ESIGI = 50  # bu puanın altında kalan cevaptan sonra aynı konuda takip sorusu gelir


def etiketle(**alanlar):
    """Kullanıcı verisini XML etiketleri içine koyar. Verideki '<' işareti değiştirilir,
    böylece aday etiketi kapatıp prompt'un dışına çıkamaz."""
    return "\n\n".join(f"<{ad}>\n{str(d).replace('<', '‹')}\n</{ad}>" for ad, d in alanlar.items())


def analiz_et(cv, ilan):
    sonuc, iz = llm.yapilandirilmis(
        "1. CV ve ilan analizi",
        ["Role Prompting", "Structured Output"],
        llm.prompt_oku("1_analiz"),
        etiketle(cv=cv, ilan=ilan),
        semalar.Analiz,
    )
    if not sonuc.yetkinlikler:
        raise llm.LLMHatasi("İlandan yetkinlik çıkarılamadı. Daha ayrıntılı bir ilan metni deneyin.", 422)
    return sonuc.model_dump(), iz


def sonraki_konu(analiz, turlar):
    """Sıradaki yetkinliği ve sorunun takip sorusu olup olmadığını kod belirler."""
    if turlar and turlar[-1]["toplam"] < TAKIP_ESIGI and not turlar[-1]["takip"]:
        return turlar[-1]["yetkinlik"], True
    islenen = sum(1 for t in turlar if not t["takip"])
    yetkinlikler = analiz["yetkinlikler"]
    return yetkinlikler[islenen % len(yetkinlikler)]["ad"], False


def soru_uret(analiz, turlar):
    yetkinlik, takip = sonraki_konu(analiz, turlar)
    kaynaklar = arama.ara(f"{yetkinlik} {analiz['rol']}")
    gecmis = [{"soru": t["soru"], "cevap": t["cevap"], "puan": t["toplam"]} for t in turlar]
    sonuc, iz = llm.yapilandirilmis(
        f"2. Soru üretimi ({len(turlar) + 1}. soru)",
        ["Role Prompting", "RAG", "Few-shot", "Structured Output"],
        llm.prompt_oku("2_soru"),
        etiketle(
            analiz=json.dumps(analiz, ensure_ascii=False),
            hedef_yetkinlik=yetkinlik,
            soru_bicimi="takip sorusu" if takip else "yeni soru",
            gecmis=json.dumps(gecmis, ensure_ascii=False),
            kaynaklar=baglam(kaynaklar),
        ),
        semalar.Soru,
        kaynaklar=[{"baslik": k["baslik"], "puan": k["puan"]} for k in kaynaklar],
    )
    return {**sonuc.model_dump(), "yetkinlik": yetkinlik, "takip": takip}, iz


def _degerlendirme_girdisi(rol, soru, cevap):
    return etiketle(
        rol=rol,
        soru=soru["soru"],
        beklenen_noktalar="\n".join(f"- {n}" for n in soru["beklenen_noktalar"]),
        aday_cevabi=cevap,
    )


def degerlendir(rol, soru, cevap):
    """Uygulamanın kullandığı sürüm (v3) ve ardından kodla kanıt denetimi."""
    sonuc, iz = llm.yapilandirilmis(
        "3. Cevap değerlendirme",
        ["Few-shot", "Role Prompting", "Structured Output"],
        llm.prompt_oku("3_degerlendirme_v3"),
        _degerlendirme_girdisi(rol, soru, cevap),
        semalar.Degerlendirme,
    )
    ham = sonuc.model_dump()
    kriterler, toplam = kanit_denetle(ham, cevap)
    ham.update(kriterler=kriterler, toplam=toplam)
    for ad in AGIRLIKLAR:
        del ham[ad]
    return ham, iz


def degerlendir_v1(rol, soru, cevap):
    """Karşılaştırma için: zero-shot, şemasız. Puan sözlüğü döndürür, okunamazsa None."""
    metin, iz = llm.serbest(
        "v1", ["Zero-shot"], llm.prompt_oku("3_degerlendirme_v1"), _degerlendirme_girdisi(rol, soru, cevap)
    )
    try:
        veri = json.loads(re.search(r"\{.*\}", metin, re.S).group())
        puanlar = {ad: veri[ad] for ad in AGIRLIKLAR}
    except (AttributeError, ValueError, KeyError, TypeError):
        return None, iz
    return (puanlar if all(type(p) is int and 1 <= p <= 5 for p in puanlar.values()) else None), iz


def degerlendir_v2(rol, soru, cevap):
    """Karşılaştırma için: rol + rubrik + şema, örnek ve kanıt şartı yok."""
    sonuc, iz = llm.yapilandirilmis(
        "v2",
        ["Role Prompting", "Structured Output"],
        llm.prompt_oku("3_degerlendirme_v2"),
        _degerlendirme_girdisi(rol, soru, cevap),
        semalar.DegerlendirmeV2,
    )
    return {ad: getattr(sonuc, ad).puan for ad in AGIRLIKLAR}, iz


# --- Adım 4: Tool Calling ---
ARACLAR = [
    {
        "name": "puan_ozeti",
        "description": "Mülakatın genel ortalamasını ve kriter ortalamalarını hesaplar. "
        "Sayısal bir şey söylemeden önce bunu çağır; ortalamayı kendin hesaplama.",
        "parameters_json_schema": {"type": "object", "properties": {}, "additionalProperties": False},
    },
    {
        "name": "tur_getir",
        "description": "Bir sorunun tam metnini, adayın cevabını ve değerlendirmesini getirir.",
        "parameters_json_schema": {
            "type": "object",
            "properties": {"soru_no": {"type": "integer", "description": "1'den başlayan soru numarası"}},
            "required": ["soru_no"],
            "additionalProperties": False,
        },
    },
    {
        "name": "kaynak_ara",
        "description": "Mülakat bilgi tabanında arama yapar. Çalışma planını buradaki bilgilere dayandır.",
        "parameters_json_schema": {
            "type": "object",
            "properties": {"sorgu": {"type": "string", "description": "Kısa Türkçe arama ifadesi"}},
            "required": ["sorgu"],
            "additionalProperties": False,
        },
    },
]


def puan_ozeti(turlar):
    kriterler = {
        ad: round(sum(t["kriterler"][ad]["puan"] for t in turlar) / len(turlar), 1) for ad in AGIRLIKLAR
    }
    return {
        "genel": round(sum(t["toplam"] for t in turlar) / len(turlar)),
        "soru_puanlari": [t["toplam"] for t in turlar],
        "kriter_ortalamalari": kriterler,
    }


def arac_calistirici(turlar):
    def calistir(ad, girdi):
        if ad == "puan_ozeti":
            olcek = "genel ve soru_puanlari 100 üzerinden, kriter_ortalamalari 5 üzerindendir"
            return json.dumps({"olcek": olcek, **puan_ozeti(turlar)}, ensure_ascii=False)
        if ad == "tur_getir":
            no = int(girdi["soru_no"])
            if not 1 <= no <= len(turlar):
                raise ValueError(f"soru_no 1 ile {len(turlar)} arasında olmalı")
            t = turlar[no - 1]
            return json.dumps(
                {k: t[k] for k in ("soru", "yetkinlik", "cevap", "toplam", "guclu_yon", "gelistirme")},
                ensure_ascii=False,
            )
        if ad == "kaynak_ara":
            return baglam(arama.ara(str(girdi["sorgu"]), adet=2))
        raise ValueError(f"bilinmeyen araç: {ad}")

    return calistir


def rapor_yaz(analiz, turlar):
    liste = "\n".join(f"{i}. {t['yetkinlik']}: {t['soru']}" for i, t in enumerate(turlar, 1))
    sonuc, iz = llm.aracli(
        "4. Kapanış raporu",
        ["Tool Calling", "RAG", "Role Prompting", "Structured Output"],
        llm.prompt_oku("4_rapor"),
        etiketle(rol=analiz["rol"], uyum_ozeti=analiz["ozet"], soru_listesi=liste),
        semalar.Rapor,
        ARACLAR,
        arac_calistirici(turlar),
    )
    # Ekranda görünen sayılar modelden değil, doğrudan koddan gelir.
    return {**sonuc.model_dump(), "puanlar": puan_ozeti(turlar)}, iz


__all__ = [
    "analiz_et", "soru_uret", "degerlendir", "degerlendir_v1", "degerlendir_v2", "rapor_yaz", "toplam_puan",
]
