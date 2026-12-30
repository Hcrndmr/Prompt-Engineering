"""Gemini API ile konuşan tek dosya. Diğer modüller API ayrıntısını bilmez."""

import os
import re
import threading
import time
from collections import deque
from pathlib import Path

from dotenv import load_dotenv
from google import genai
from google.genai import errors, types
from pydantic import ValidationError

KOK = Path(__file__).resolve().parent.parent
load_dotenv(KOK / ".env")

MODEL = os.getenv("GEMINI_MODEL", "gemini-3.5-flash-lite")
DAKIKADA_ISTEK = int(os.getenv("DAKIKADA_ISTEK", "10"))  # ücretsiz kotayı aşmamak için
AZAMI_TOKEN = 8000  # modelin düşünme payı da bu sınıra dahildir
AZAMI_ARAC_TURU = 6
AZAMI_DENEME = 4

_istemci = None
_kilit = threading.Lock()
_son_istekler = deque()


class LLMHatasi(Exception):
    """Kullanıcıya gösterilebilecek, Türkçe hata.
    model_kaynakli: API çalıştı ama modelin cevabı kullanılamadı."""

    def __init__(self, mesaj, kod=502, model_kaynakli=False):
        super().__init__(mesaj)
        self.kod = kod
        self.model_kaynakli = model_kaynakli


def anahtar_var():
    return bool(os.getenv("GEMINI_API_KEY"))


def istemci():
    global _istemci
    if _istemci is None:
        if not anahtar_var():
            raise LLMHatasi("GEMINI_API_KEY tanımlı değil. README'deki kurulum adımına bakın.", 503)
        _istemci = genai.Client(
            api_key=os.environ["GEMINI_API_KEY"], http_options=types.HttpOptions(timeout=90_000)
        )
    return _istemci


def prompt_oku(ad):
    return (KOK / "promptlar" / f"{ad}.md").read_text(encoding="utf-8").strip()


def _sirani_bekle():
    """Son 60 saniyede DAKIKADA_ISTEK kadar istek atıldıysa yer açılana kadar bekler."""
    while True:
        with _kilit:
            simdi = time.monotonic()
            while _son_istekler and simdi - _son_istekler[0] >= 60:
                _son_istekler.popleft()
            if len(_son_istekler) < DAKIKADA_ISTEK:
                _son_istekler.append(simdi)
                return
            bekle = 60 - (simdi - _son_istekler[0])
        time.sleep(bekle)


def _hata_cevir(h):
    """API hatasını (tekrar denenebilir mi, kaç saniye sonra, LLMHatasi) üçlüsüne çevirir."""
    ayrinti = str(h.details)
    if h.code in (401, 403) or "API_KEY_INVALID" in ayrinti or "API key not valid" in ayrinti:
        return False, 0, LLMHatasi("API anahtarı geçersiz ya da bu modele izni yok.", 503)
    if h.code == 429:
        if "PerDay" in ayrinti:
            return False, 0, LLMHatasi("Günlük ücretsiz kota doldu.", 429)
        sure = re.search(r"retryDelay\W+(\d+)", ayrinti)
        return True, min(int(sure[1]) + 1 if sure else 20, 60), LLMHatasi(
            "API kullanım sınırına ulaşıldı. Bir dakika bekleyip tekrar deneyin.", 429)
    hata = LLMHatasi(f"Gemini API hatası ({h.code}): {h.message}")
    return h.code >= 500, 5, hata


def _cagir(icerik, sistem, **ayar):
    config = types.GenerateContentConfig(system_instruction=sistem, max_output_tokens=AZAMI_TOKEN, **ayar)
    baglanti = istemci()  # anahtar yoksa sıra beklemeden hata verir
    for deneme in range(1, AZAMI_DENEME + 1):
        _sirani_bekle()
        try:
            yanit = baglanti.models.generate_content(model=MODEL, contents=icerik, config=config)
            break
        except errors.APIError as h:
            tekrar, bekle, hata = _hata_cevir(h)
            if not tekrar or deneme == AZAMI_DENEME:
                raise hata from h
            time.sleep(bekle)
        except Exception as h:  # bağlantı kopması, zaman aşımı
            if deneme == AZAMI_DENEME:
                raise LLMHatasi("Gemini API'ye bağlanılamadı.") from h
            time.sleep(3)
    aday = yanit.candidates[0] if yanit.candidates else None
    neden = aday.finish_reason.name if aday and aday.finish_reason else "ENGELLENDI"
    if neden == "MAX_TOKENS":
        raise LLMHatasi("Model cevabı yarıda kesildi. Tekrar deneyin.", model_kaynakli=True)
    if neden != "STOP" or not aday.content or not aday.content.parts:
        raise LLMHatasi(f"Model bu içeriğe cevap vermedi ({neden}).", 422, model_kaynakli=True)
    return yanit


def _metin(yanit):
    parcalar = yanit.candidates[0].content.parts
    return "".join(p.text for p in parcalar if p.text and not p.thought)


def _iz(adim, teknikler, sistem, kullanici, cikti, yanitlar, baslangic, **ek):
    """Arayüzdeki 'Kaputun altı' panelinde gösterilen kayıt."""
    kullanim = [y.usage_metadata for y in yanitlar if y.usage_metadata]
    return {
        "adim": adim,
        "teknikler": teknikler,
        "model": MODEL,
        "sistem": sistem,
        "kullanici": kullanici,
        "cikti": cikti,
        "girdi_token": sum(k.prompt_token_count or 0 for k in kullanim),
        "cikti_token": sum((k.candidates_token_count or 0) + (k.thoughts_token_count or 0) for k in kullanim),
        "sure_ms": int((time.time() - baslangic) * 1000),
        **ek,
    }


def _duz_sema(sema):
    """Pydantic şemasındaki $ref bağlantılarını açar; Gemini belgesi $ref'i desteklenenler arasında saymıyor."""
    tam = sema.model_json_schema()
    tanimlar = tam.pop("$defs", {})

    def ac(dugum):
        if isinstance(dugum, list):
            return [ac(d) for d in dugum]
        if not isinstance(dugum, dict):
            return dugum
        if "$ref" in dugum:
            return ac(tanimlar[dugum["$ref"].split("/")[-1]])
        return {k: ac(v) for k, v in dugum.items()}

    return ac(tam)


def _semali_cagir(icerik, sistem, sema):
    yanit = _cagir(
        icerik, sistem, response_mime_type="application/json", response_json_schema=_duz_sema(sema)
    )
    try:
        return sema.model_validate_json(_metin(yanit)), yanit
    except ValidationError as h:
        raise LLMHatasi("Model beklenen biçimde cevap vermedi. Tekrar deneyin.", model_kaynakli=True) from h


def _kullanici_mesaji(metin):
    return types.Content(role="user", parts=[types.Part(text=metin)])


def serbest(adim, teknikler, sistem, kullanici):
    """Şema zorlamadan düz metin cevap alır (yalnızca v1 karşılaştırması için)."""
    t = time.time()
    yanit = _cagir([_kullanici_mesaji(kullanici)], sistem)
    metin = _metin(yanit)
    return metin, _iz(adim, teknikler, sistem, kullanici, metin, [yanit], t)


def yapilandirilmis(adim, teknikler, sistem, kullanici, sema, **ek):
    """Structured Output: cevap, verilen Pydantic şemasına uymak zorundadır."""
    t = time.time()
    sonuc, yanit = _semali_cagir([_kullanici_mesaji(kullanici)], sistem, sema)
    return sonuc, _iz(adim, teknikler, sistem, kullanici, sonuc.model_dump(), [yanit], t, **ek)


def aracli(adim, teknikler, sistem, kullanici, sema, araclar, calistir):
    """Tool Calling döngüsü. Model araç istedikçe kod çalıştırır ve sonucu geri verir.
    Kullandığımız modelde araç ile şema aynı istekte birlikte garanti edilmediği için
    son metin ayrı bir istekle şemaya dökülür."""
    t = time.time()
    gecmis = [_kullanici_mesaji(kullanici)]
    yanitlar, arac_kaydi = [], []
    for _ in range(AZAMI_ARAC_TURU):
        yanit = _cagir(
            gecmis,
            sistem,
            tools=[types.Tool(function_declarations=araclar)],
            automatic_function_calling=types.AutomaticFunctionCallingConfig(disable=True),
        )
        yanitlar.append(yanit)
        icerik = yanit.candidates[0].content
        gecmis.append(icerik)  # aynen eklenir: içinde modelin düşünme imzası olabilir
        istekler = [p.function_call for p in icerik.parts if p.function_call]
        if not istekler:
            break
        sonuclar = []
        for istek in istekler:
            girdi = dict(istek.args or {})
            try:
                cikti = calistir(istek.name, girdi)
                cevap = {"result": cikti}
            except (KeyError, ValueError, TypeError) as h:
                cikti = f"Araç hatası: {h}"
                cevap = {"error": cikti}
            arac_kaydi.append({"ad": istek.name, "girdi": girdi, "cikti": cikti})
            sonuclar.append(types.Part(
                function_response=types.FunctionResponse(id=istek.id, name=istek.name, response=cevap)))
        gecmis.append(types.Content(role="user", parts=sonuclar))
    else:
        raise LLMHatasi("Model araç çağrılarını sonlandırmadı. Tekrar deneyin.", model_kaynakli=True)
    gecmis.append(_kullanici_mesaji("Bu bilgilerle kapanış raporunu istenen JSON şemasına göre yaz."))
    sonuc, yanit = _semali_cagir(gecmis, sistem, sema)
    yanitlar.append(yanit)
    return sonuc, _iz(
        adim, teknikler, sistem, kullanici, sonuc.model_dump(), yanitlar, t, araclar=arac_kaydi)
