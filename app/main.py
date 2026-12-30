"""FastAPI uygulaması: sayfayı sunar ve zinciri HTTP uçlarına bağlar."""

import io
import threading
import uuid
from collections import OrderedDict

from fastapi import FastAPI, File, HTTPException, UploadFile
from fastapi.responses import FileResponse, JSONResponse
from fastapi.staticfiles import StaticFiles
from pydantic import BaseModel, Field
from pypdf import PdfReader

from . import llm, zincir

app = FastAPI(title="Mülakat Aynası")
STATIK = llm.KOK / "app" / "static"

# Oturumlar yalnızca bellekte tutulur: CV diske yazılmaz, sunucu kapanınca silinir.
AZAMI_OTURUM = 200
AZAMI_PDF = 5 * 1024 * 1024
oturumlar = OrderedDict()


class Baslat(BaseModel):
    cv: str = Field(min_length=50, max_length=20000)
    ilan: str = Field(min_length=50, max_length=20000)
    soru_sayisi: int = Field(default=5, ge=2, le=8)


class Cevap(BaseModel):
    soru_no: int
    cevap: str = Field(min_length=1, max_length=6000)


@app.exception_handler(llm.LLMHatasi)
def llm_hatasi(_, hata):
    return JSONResponse({"detail": str(hata)}, status_code=hata.kod)


def oturum_al(oturum_id):
    if oturum_id not in oturumlar:
        raise HTTPException(404, "Oturum bulunamadı. Sunucu yeniden başlamış olabilir, baştan başlayın.")
    return oturumlar[oturum_id]


def acik_soru(soru):
    """Beklenen noktalar cevap verilmeden gösterilmez."""
    return {k: v for k, v in soru.items() if k != "beklenen_noktalar"}


@app.get("/api/durum")
def durum():
    return {"anahtar_var": llm.anahtar_var(), "model": llm.MODEL}


@app.post("/api/cv-oku")
def cv_oku(dosya: UploadFile = File(...)):
    veri = dosya.file.read(AZAMI_PDF + 1)
    if len(veri) > AZAMI_PDF:
        raise HTTPException(413, "PDF en fazla 5 MB olabilir.")
    try:
        metin = "\n".join(s.extract_text() or "" for s in PdfReader(io.BytesIO(veri)).pages).strip()
    except Exception as h:  # bozuk PDF'lerde pypdf çok farklı hatalar verebiliyor
        raise HTTPException(422, "PDF okunamadı. Metni kopyalayıp yapıştırın.") from h
    if len(metin) < 50:
        raise HTTPException(422, "PDF'te metin bulunamadı (taranmış olabilir). Metni yapıştırın.")
    return {"metin": metin[:20000]}


@app.post("/api/oturum")
def baslat(istek: Baslat):
    analiz, iz1 = zincir.analiz_et(istek.cv, istek.ilan)
    soru, iz2 = zincir.soru_uret(analiz, [])
    oturum_id = uuid.uuid4().hex
    oturumlar[oturum_id] = {
        "analiz": analiz, "soru": soru, "turlar": [], "adet": istek.soru_sayisi, "kilit": threading.Lock(),
    }
    while len(oturumlar) > AZAMI_OTURUM:
        oturumlar.popitem(last=False)
    return {
        "id": oturum_id, "analiz": analiz, "soru": acik_soru(soru),
        "soru_no": 1, "soru_sayisi": istek.soru_sayisi, "iz": [iz1, iz2],
    }


@app.post("/api/oturum/{oturum_id}/cevap")
def cevapla(oturum_id: str, istek: Cevap):
    o = oturum_al(oturum_id)
    with o["kilit"]:
        if o["soru"] is None or istek.soru_no != len(o["turlar"]) + 1:
            raise HTTPException(409, "Bu soru zaten cevaplandı.")
        soru = o["soru"]
        sonuc, iz = zincir.degerlendir(o["analiz"]["rol"], soru, istek.cevap)
        turlar = o["turlar"] + [{**soru, **sonuc, "cevap": istek.cevap}]
        izler, sonraki = [iz], None
        if len(turlar) < o["adet"]:
            sonraki, iz2 = zincir.soru_uret(o["analiz"], turlar)
            izler.append(iz2)
        # Durum ancak bütün model çağrıları başarılıysa değişir; hata olursa kullanıcı tekrar dener.
        o["turlar"], o["soru"] = turlar, sonraki
    return {
        "degerlendirme": {**sonuc, "beklenen_noktalar": soru["beklenen_noktalar"]},
        "soru": acik_soru(sonraki) if sonraki else None,
        "soru_no": len(turlar) + 1,
        "iz": izler,
    }


@app.post("/api/oturum/{oturum_id}/rapor")
def rapor(oturum_id: str):
    o = oturum_al(oturum_id)
    if not o["turlar"]:
        raise HTTPException(409, "Rapor için en az bir soru cevaplanmalı.")
    sonuc, iz = zincir.rapor_yaz(o["analiz"], o["turlar"])
    return {"rapor": sonuc, "iz": [iz]}


@app.get("/")
def sayfa():
    return FileResponse(STATIK / "index.html")


app.mount("/static", StaticFiles(directory=STATIK), name="static")
