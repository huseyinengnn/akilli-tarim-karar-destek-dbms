import os
import psycopg2
import requests

DB_CONFIG = {
    "dbname": os.getenv("PGDATABASE", "akilli_tarim"),
    "user": os.getenv("PGUSER", "postgres"),
    "password": os.getenv("PGPASSWORD", "KENDİ ŞİFRENİZİ GİRİN BURAYA POST SQL DE BELİRLEDİĞİNİZ"),
    "host": os.getenv("PGHOST", "localhost"),
    "port": os.getenv("PGPORT", "5432"),
}


def _su_anki_saat_indeksi(hourly_times: list[str], current_time: str | None) -> int:
    if not hourly_times:
        return 0
    if current_time:
        hedef_saat = current_time[:13]
        for idx, zaman in enumerate(hourly_times):
            if zaman.startswith(hedef_saat):
                return idx
    return min(24, len(hourly_times) - 1)


def hava_ve_zemin_cek(lat: float, lon: float) -> dict:
    url = (
        "https://api.open-meteo.com/v1/forecast"
        f"?latitude={lat}&longitude={lon}"
        "&current=temperature_2m,precipitation"
        "&hourly=precipitation_probability,precipitation,soil_moisture_0_to_1cm"
        "&past_days=1&forecast_days=2&timezone=auto"
    )
    resp = requests.get(url, timeout=10)
    resp.raise_for_status()
    data = resp.json()

    current = data.get("current", {})
    hourly = data.get("hourly", {})

    sicaklik = float(current.get("temperature_2m") or 0.0)
    zamanlar = hourly.get("time") or []
    yagis_listesi = [float(x) if x is not None else 0.0 for x in (hourly.get("precipitation") or [])]
    ihtimal_listesi = [int(x) if x is not None else 0 for x in (hourly.get("precipitation_probability") or [])]
    nem_listesi = [float(x) if x is not None else 0.0 for x in (hourly.get("soil_moisture_0_to_1cm") or [])]

    now_idx = _su_anki_saat_indeksi(zamanlar, current.get("time"))
    baslangic_24s = max(0, now_idx - 24)

    son_24s_dilim = yagis_listesi[baslangic_24s:now_idx]
    sonraki_6s_dilim = yagis_listesi[now_idx : now_idx + 6]
    sonraki_6s_ihtimal = ihtimal_listesi[now_idx : now_idx + 6]

    son_24s_yagis = sum(son_24s_dilim) if son_24s_dilim else float(current.get("precipitation") or 0.0)
    sonraki_6s_yagis = sum(sonraki_6s_dilim) if sonraki_6s_dilim else 0.0
    max_ihtimal = max(sonraki_6s_ihtimal) if sonraki_6s_ihtimal else (max(ihtimal_listesi) if ihtimal_listesi else 0)
    toprak_nemi = nem_listesi[now_idx] if now_idx < len(nem_listesi) else (nem_listesi[-1] if nem_listesi else 0.0)

    return {
        "sicaklik_c": round(sicaklik, 2),
        "son_24s_yagis_mm": round(son_24s_yagis, 2),
        "sonraki_6s_yagis_mm": round(sonraki_6s_yagis, 2),
        "max_yagis_ihtimali": int(max_ihtimal),
        "toprak_nemi": round(toprak_nemi, 4),
    }


def risk_formulu_hesapla(veri: dict, esik: float) -> tuple[float, str, str]:
    y_son = veri["son_24s_yagis_mm"]
    y_on = veri["sonraki_6s_yagis_mm"]
    p_max = veri["max_yagis_ihtimali"]
    n_toprak = veri["toprak_nemi"]

    ham_skor = (25.0 * y_son) + (20.0 * y_on) + (0.30 * p_max) + (60.0 * n_toprak)
    risk_skoru = round(min(100.0, max(0.0, ham_skor)), 2)

    if risk_skoru >= esik or y_son >= 8.0 or y_on >= 5.0:
        karar = "GIRME"
        gerekce = (
            f"Risk {risk_skoru}>={esik} veya yagis yuksek "
            f"(son 24s: {y_son}mm, sonraki 6s: {y_on}mm, ihtimal: %{p_max}). Traktor tarlaya girmesin."
        )
    elif risk_skoru >= (esik * 0.55):
        karar = "DIKKATLI"
        gerekce = (
            f"Orta risk ({risk_skoru}) ve zemin nemi ({n_toprak}). "
            f"Sonraki 6s yagis ihtimali %{p_max}; dikkatli/kontrollu giris."
        )
    else:
        karar = "UYGUN"
        gerekce = (
            f"Risk dusuk ({risk_skoru}), yagis az ({y_son}mm/{y_on}mm). Traktor girisi uygun."
        )

    return risk_skoru, karar, gerekce


def tarlalari_guncelle():
    conn = psycopg2.connect(**DB_CONFIG)
    try:
        with conn:
            with conn.cursor() as cur:
                cur.execute(
                    """
                    SELECT tarla_id, konum, enlem, boylam, risk_esigi
                    FROM tarlalar
                    WHERE enlem IS NOT NULL AND boylam IS NOT NULL
                    ORDER BY tarla_id;
                    """
                )
                tarlalar = cur.fetchall()

                for tarla_id, konum, enlem, boylam, risk_esigi in tarlalar:
                    try:
                        veri = hava_ve_zemin_cek(float(enlem), float(boylam))
                        skor, karar, gerekce = risk_formulu_hesapla(veri, float(risk_esigi))

                        cur.execute(
                            """
                            INSERT INTO hava_durumu_kayitlari (
                                tarla_id, sicaklik_c, son_24s_yagis_mm, sonraki_6s_yagis_mm,
                                max_yagis_ihtimali, toprak_nemi, risk_skoru, karar, gerekce
                            )
                            VALUES (%s, %s, %s, %s, %s, %s, %s, %s, %s);
                            """,
                            (
                                tarla_id,
                                veri["sicaklik_c"],
                                veri["son_24s_yagis_mm"],
                                veri["sonraki_6s_yagis_mm"],
                                veri["max_yagis_ihtimali"],
                                veri["toprak_nemi"],
                                skor,
                                karar,
                                gerekce,
                            ),
                        )

                        cur.execute(
                            """
                            UPDATE tarlalar
                            SET traktor_durumu = %s
                            WHERE tarla_id = %s;
                            """,
                            (karar, tarla_id),
                        )

                        print(f"[OK] Tarla {tarla_id} ({konum}) -> Skor: {skor} | Karar: {karar}")
                        print("     Gerekce:", gerekce)

                    except requests.RequestException as api_err:
                        cur.execute(
                            """
                            SELECT karar, risk_skoru
                            FROM hava_durumu_kayitlari
                            WHERE tarla_id = %s
                            ORDER BY kayit_zamani DESC
                            LIMIT 1;
                            """,
                            (tarla_id,),
                        )
                        son_kayit = cur.fetchone()
                        if son_kayit:
                            son_karar, son_skor = son_kayit
                            cur.execute(
                                "UPDATE tarlalar SET traktor_durumu = %s WHERE tarla_id = %s;",
                                (son_karar, tarla_id),
                            )
                            print(
                                f"[FALLBACK] Tarla {tarla_id} API hatasi ({api_err}). "
                                f"Son kayit kullanildi -> Skor: {son_skor} | Karar: {son_karar}"
                            )
                        else:
                            print(f"[HATA] Tarla {tarla_id} API hatasi ve onceki kayit yok: {api_err}")
    finally:
        conn.close()


if __name__ == "__main__":
    tarlalari_guncelle()
