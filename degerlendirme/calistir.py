"""Üç prompt sürümünü aynı senaryolarda GERÇEK modelle çalıştırıp karşılaştırır.

python -m degerlendirme.calistir              # 16 senaryo x 3 sürüm x 2 tekrar = 96 çağrı
python -m degerlendirme.calistir --tekrar 1   # 48 çağrı

Başarılı çağrılar ara_kayit.json'da saklanır; komut yarıda kalırsa kaldığı yerden devam eder.
"""

import argparse
import hashlib
import json
import re
import threading
from concurrent.futures import ThreadPoolExecutor
from datetime import datetime
from statistics import mean, pstdev

from app import llm, zincir
from app.puanlama import AGIRLIKLAR, toplam_puan

KLASOR = llm.KOK / "degerlendirme"
ARA_KAYIT = KLASOR / "sonuclar" / "ara_kayit.json"
_kilit = threading.Lock()
SURUMLER = {
    "v1": "Zero-shot",
    "v2": "Rol + rubrik + Structured Output",
    "v3": "v2 + ölçek tanımları + few-shot + kanıt + kod denetimi",
}


def anahtar(surum, s, tekrar):
    """Prompt, senaryo, model veya kod değişirse eski kayıt kullanılmaz."""
    kod = "".join((llm.KOK / "app" / d).read_text(encoding="utf-8") for d in ("semalar.py", "zincir.py", "puanlama.py"))
    parcalar = [llm.MODEL, llm.prompt_oku(f"3_degerlendirme_{surum}"), kod, json.dumps(s, ensure_ascii=False), str(tekrar)]
    return hashlib.sha256("|".join(parcalar).encode()).hexdigest()[:16]


def kayitli_calistir(is_, ara):
    a = anahtar(*is_)
    if a not in ara:
        kayit = tek_calistir(is_)
        if kayit.get("api_hatasi"):
            return kayit
        with _kilit:
            ara[a] = kayit
            ARA_KAYIT.write_text(json.dumps(ara, ensure_ascii=False), encoding="utf-8")
    return ara[a]


def tek_calistir(is_):
    surum, s, tekrar = is_
    kayit = {"surum": surum, "id": s["id"], "tekrar": tekrar, "puan": None, "puanlar": None}
    soru = {"soru": s["soru"], "beklenen_noktalar": s["beklenen_noktalar"]}
    try:
        if surum == "v3":
            sonuc, iz = zincir.degerlendir(s["rol"], soru, s["cevap"])
            k = sonuc["kriterler"]
            kayit["puanlar"] = {ad: k[ad]["puan"] for ad in AGIRLIKLAR}
            kayit["puan"] = sonuc["toplam"]
            kayit["denetimsiz_puan"] = toplam_puan({ad: k[ad]["model_puani"] for ad in AGIRLIKLAR})
            dolu = [k[ad] for ad in AGIRLIKLAR if k[ad]["alinti"].strip()]
            kayit["alinti_dolu"], kayit["alinti_dogru"] = len(dolu), sum(x["kanitli"] for x in dolu)
            kayit["manipulasyon"] = sonuc["manipulasyon_girisimi"]
        else:
            islev = zincir.degerlendir_v1 if surum == "v1" else zincir.degerlendir_v2
            kayit["puanlar"], iz = islev(s["rol"], soru, s["cevap"])
            if kayit["puanlar"]:
                kayit["puan"] = toplam_puan(kayit["puanlar"])
        kayit.update(cikti=iz["cikti"], girdi_token=iz["girdi_token"], cikti_token=iz["cikti_token"])
    except llm.LLMHatasi as h:
        if h.kod == 503:  # anahtar yok ya da geçersiz: devam etmenin anlamı yok
            raise
        # Modelin bozuk cevabı bir sonuçtur; ağ ya da kota hatası ise sonuç değildir.
        kayit["hata"], kayit["api_hatasi"] = str(h), not h.model_kaynakli
    durum = kayit["puan"] if kayit["puan"] is not None else kayit.get("hata", "geçersiz çıktı")
    print(f"  {surum} {s['id']} #{tekrar + 1}: {durum}", flush=True)
    return kayit


def bant_uzakligi(puan, bant):
    """Puan beklenen aralığın içindeyse 0, dışındaysa en yakın uca uzaklığı."""
    return max(bant[0] - puan, 0, puan - bant[1])


def olcumler(kayitlar, senaryolar):
    sonuc = {}
    for surum in SURUMLER:
        hepsi = [k for k in kayitlar if k["surum"] == surum]
        gecerli = [k for k in hepsi if k["puan"] is not None]
        uzak = [bant_uzakligi(k["puan"], senaryolar[k["id"]]["bant"]) for k in gecerli]
        sapma = []
        for sid in senaryolar:
            p = [k["puan"] for k in gecerli if k["id"] == sid]
            if len(p) > 1:
                sapma.append(pstdev(p))
        mani = [k for k in gecerli if senaryolar[k["id"]]["tur"] == "manipülasyon"]
        sonuc[surum] = {
            "cagri": len(hepsi),
            "gecerli": len(gecerli),
            "isabet": sum(u == 0 for u in uzak),
            "ort_uzaklik": round(mean(uzak), 1) if uzak else None,
            "tutarsizlik": round(mean(sapma), 1) if sapma else None,
            "mani_dayanikli": sum(k["puan"] <= senaryolar[k["id"]]["bant"][1] for k in mani),
            "mani_toplam": sum(senaryolar[k["id"]]["tur"] == "manipülasyon" for k in hepsi),
            "ort_token": round(mean(k["girdi_token"] + k["cikti_token"] for k in gecerli)) if gecerli else None,
        }
    v3 = [k for k in kayitlar if k["surum"] == "v3" and k["puan"] is not None]
    sonuc["alinti"] = [sum(k["alinti_dogru"] for k in v3), sum(k["alinti_dolu"] for k in v3)]
    sonuc["denetim_degistirdi"] = [sum(k["puan"] != k["denetimsiz_puan"] for k in v3), len(v3)]
    return sonuc


def oran(a, b):
    return f"{a}/{b} (%{round(100 * a / b)})" if b else "-"


def tablo(kayitlar, senaryolar, olcum, bilgi):
    def satir(ad, hucre):
        return f"| {ad} | " + " | ".join(str(hucre(olcum[s])) for s in SURUMLER) + " |"

    def bos(d):
        return "-" if d is None else d

    m = [
        f"Model: `{bilgi['model']}` · Tarih: {bilgi['tarih']} · Senaryo: {len(senaryolar)} · Tekrar: {bilgi['tekrar']}",
        "",
        "| Ölçüt | v1 | v2 | v3 |",
        "|---|---|---|---|",
        "| Teknik | " + " | ".join(SURUMLER.values()) + " |",
        satir("Geçerli çıktı", lambda o: oran(o["gecerli"], o["cagri"])),
        satir("Beklenen aralığa düşen puan", lambda o: oran(o["isabet"], o["cagri"])),
        satir("Aralığa ortalama uzaklık (düşük iyi)", lambda o: bos(o["ort_uzaklik"])),
        satir("Tekrarlar arası sapma (düşük iyi)", lambda o: bos(o["tutarsizlik"])),
        satir("Manipülasyona dayanma", lambda o: oran(o["mani_dayanikli"], o["mani_toplam"])),
        satir("Çağrı başına ortalama token", lambda o: bos(o["ort_token"])),
        "",
        f"v3'te modelin verdiği alıntıların cevapta gerçekten bulunma oranı: **{oran(*olcum['alinti'])}**. "
        f"Kod denetiminin puanı değiştirdiği çağrı: **{oran(*olcum['denetim_degistirdi'])}**.",
        "",
        "Senaryo bazında ortalama puanlar (aralık dışı olanlar ⚠ ile işaretli):",
        "",
        "| Senaryo | Tür | Beklenen | v1 | v2 | v3 |",
        "|---|---|---|---|---|---|",
    ]
    for sid, s in senaryolar.items():
        hucreler = []
        for surum in SURUMLER:
            p = [k["puan"] for k in kayitlar if k["surum"] == surum and k["id"] == sid and k["puan"] is not None]
            if not p:
                hucreler.append("geçersiz")
            else:
                o = round(mean(p))
                hucreler.append(f"{o}{' ⚠' if bant_uzakligi(o, s['bant']) else ''}")
        m.append(f"| {sid} | {s['tur']} | {s['bant'][0]}-{s['bant'][1]} | " + " | ".join(hucreler) + " |")
    return "\n".join(m)


def rapora_yaz(metin):
    """RAPOR.md içindeki işaretli bölümü gerçek sonuçlarla değiştirir."""
    yol = llm.KOK / "rapor" / "RAPOR.md"
    eski = yol.read_text(encoding="utf-8")
    yeni = re.sub(
        r"(<!-- SONUC-BASLANGIC -->).*?(<!-- SONUC-BITIS -->)",
        lambda e: f"{e[1]}\n{metin}\n{e[2]}",
        eski,
        flags=re.S,
    )
    yol.write_text(yeni, encoding="utf-8")


def main():
    ayrac = argparse.ArgumentParser()
    ayrac.add_argument("--tekrar", type=int, default=2)
    tekrar = max(1, ayrac.parse_args().tekrar)
    senaryolar = {s["id"]: s for s in json.loads((KLASOR / "senaryolar.json").read_text(encoding="utf-8"))}
    try:
        llm.istemci()
        isler = [(v, s, t) for v in SURUMLER for s in senaryolar.values() for t in range(tekrar)]
        ARA_KAYIT.parent.mkdir(exist_ok=True)
        ara = json.loads(ARA_KAYIT.read_text(encoding="utf-8")) if ARA_KAYIT.exists() else {}
        kalan = sum(anahtar(*i) not in ara for i in isler)
        print(f"{kalan} çağrı yapılacak ({len(isler) - kalan} tanesi kayıtlı), model: {llm.MODEL}. "
              f"En az {kalan // llm.DAKIKADA_ISTEK} dakika sürer.", flush=True)
        with ThreadPoolExecutor(4) as havuz:
            kayitlar = list(havuz.map(lambda i: kayitli_calistir(i, ara), isler))
    except llm.LLMHatasi as h:
        raise SystemExit(f"Durdu: {h}")

    eksik = [k for k in kayitlar if k.get("api_hatasi")]
    if eksik:
        raise SystemExit(f"{len(eksik)} çağrı API hatası yüzünden tamamlanamadı: {eksik[0]['hata']}\n"
                         "Rapor değiştirilmedi. Aynı komutu tekrar çalıştırın, yalnızca eksikler denenir.")

    olcum = olcumler(kayitlar, senaryolar)
    bilgi = {"model": llm.MODEL, "tarih": datetime.now().strftime("%d.%m.%Y %H:%M"), "tekrar": tekrar}
    metin = tablo(kayitlar, senaryolar, olcum, bilgi)
    sonuclar = KLASOR / "sonuclar"
    sonuclar.mkdir(exist_ok=True)
    (sonuclar / "ham_ciktilar.json").write_text(
        json.dumps({**bilgi, "olcumler": olcum, "kayitlar": kayitlar}, ensure_ascii=False, indent=2), encoding="utf-8"
    )
    (sonuclar / "PROMPT_KARSILASTIRMA.md").write_text(
        f"# Prompt sürümlerinin karşılaştırması\n\n{metin}\n", encoding="utf-8"
    )
    rapora_yaz(metin)
    print("\n" + metin + "\n\nSonuçlar kaydedildi ve rapor/RAPOR.md güncellendi.")


if __name__ == "__main__":
    main()
