import psycopg2
from flask import Flask, jsonify, redirect, render_template, request, url_for
from traktor_risk_motoru import DB_CONFIG, hava_ve_zemin_cek, risk_formulu_hesapla

app = Flask(__name__)


def get_conn():
    return psycopg2.connect(**DB_CONFIG)


@app.route("/")
def index():
    conn = get_conn()
    try:
        with conn.cursor() as cur:
            cur.execute(
                """
                SELECT
                    t.tarla_id,
                    sah.ad || ' ' || sah.soyad AS sahip_adi,
                    t.konum,
                    t.ada,
                    t.parsel,
                    t.donum,
                    t.enlem,
                    t.boylam,
                    t.risk_esigi,
                    t.traktor_durumu,
                    t.nem_durumu,
                    h.risk_skoru,
                    h.son_24s_yagis_mm,
                    h.sonraki_6s_yagis_mm,
                    h.max_yagis_ihtimali,
                    h.toprak_nemi,
                    h.gerekce,
                    h.kayit_zamani,
                    v.vana_id,
                    v.durum AS vana_durumu,
                    so.okunan_deger AS son_sensor_nem
                FROM tarlalar t
                INNER JOIN sahipler sah ON t.sahip_id = sah.sahip_id
                LEFT JOIN LATERAL (
                    SELECT *
                    FROM hava_durumu_kayitlari h2
                    WHERE h2.tarla_id = t.tarla_id
                    ORDER BY h2.kayit_zamani DESC
                    LIMIT 1
                ) h ON TRUE
                LEFT JOIN LATERAL (
                    SELECT vana_id, durum
                    FROM vanalar v2
                    WHERE v2.tarla_id = t.tarla_id
                    ORDER BY v2.vana_id
                    LIMIT 1
                ) v ON TRUE
                LEFT JOIN LATERAL (
                    SELECT so2.okunan_deger
                    FROM sensorler s2
                    INNER JOIN sensor_okumalari so2 ON s2.sensor_id = so2.sensor_id
                    WHERE s2.tarla_id = t.tarla_id
                    ORDER BY so2.olcum_zamani DESC
                    LIMIT 1
                ) so ON TRUE
                ORDER BY t.tarla_id;
                """
            )
            tarlalar = cur.fetchall()

            cur.execute(
                """
                SELECT
                    l.log_id,
                    t.tarla_id,
                    t.konum,
                    l.islem_tipi,
                    l.izin_durumu,
                    l.aciklama,
                    l.istek_zamani
                FROM traktor_giris_loglari l
                INNER JOIN tarlalar t ON l.tarla_id = t.tarla_id
                ORDER BY l.istek_zamani DESC
                LIMIT 15;
                """
            )
            loglar = cur.fetchall()

            cur.execute(
                """
                SELECT
                    so.okuma_id,
                    t.tarla_id,
                    t.konum,
                    s.seri_no,
                    so.okunan_deger,
                    so.durum,
                    so.olcum_zamani
                FROM sensor_okumalari so
                INNER JOIN sensorler s ON so.sensor_id = s.sensor_id
                INNER JOIN tarlalar t ON s.tarla_id = t.tarla_id
                ORDER BY so.olcum_zamani DESC
                LIMIT 15;
                """
            )
            sensor_okumalari = cur.fetchall()
    finally:
        conn.close()

    return render_template(
        "index.html",
        tarlalar=tarlalar,
        loglar=loglar,
        sensor_okumalari=sensor_okumalari,
    )


@app.post("/hava-guncelle/<int:tarla_id>")
def hava_guncelle(tarla_id: int):
    conn = get_conn()
    try:
        with conn:
            with conn.cursor() as cur:
                cur.execute(
                    "SELECT enlem, boylam, risk_esigi FROM tarlalar WHERE tarla_id = %s;",
                    (tarla_id,),
                )
                row = cur.fetchone()
                if not row or row[0] is None or row[1] is None:
                    return redirect(url_for("index"))

                enlem, boylam, esik = float(row[0]), float(row[1]), float(row[2])
                veri = hava_ve_zemin_cek(enlem, boylam)
                skor, karar, gerekce = risk_formulu_hesapla(veri, esik)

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
                    "UPDATE tarlalar SET traktor_durumu = %s WHERE tarla_id = %s;",
                    (karar, tarla_id),
                )
    except Exception as exc:
        return f"Hava guncelleme hatasi: {exc}", 500
    finally:
        conn.close()

    return redirect(url_for("index"))


@app.post("/traktor-giris/<int:tarla_id>")
def traktor_giris(tarla_id: int):
    islem_tipi = request.form.get("islem_tipi") or "Toprak Surumu"
    conn = get_conn()
    try:
        with conn:
            with conn.cursor() as cur:
                cur.execute(
                    "SELECT * FROM traktor_giris_iste(%s, %s);",
                    (tarla_id, islem_tipi),
                )
                cur.fetchone()
    except Exception as exc:
        return f"Traktor giris hatasi: {exc}", 500
    finally:
        conn.close()

    return redirect(url_for("index"))


@app.post("/nem-guncelle/<int:tarla_id>")
def nem_guncelle(tarla_id: int):
    nem_degeri = request.form.get("nem_degeri")
    if nem_degeri is None or nem_degeri.strip() == "":
        return redirect(url_for("index"))

    conn = get_conn()
    try:
        with conn:
            with conn.cursor() as cur:
                cur.execute(
                    "SELECT tarla_nem_durumu_guncelle(%s, %s);",
                    (tarla_id, float(nem_degeri)),
                )
                cur.fetchone()
    except Exception as exc:
        return f"Nem guncelleme hatasi: {exc}", 500
    finally:
        conn.close()

    return redirect(url_for("index"))


@app.post("/vana-degistir/<int:vana_id>")
def vana_degistir(vana_id: int):
    acik = "A\u00e7\u0131k"
    kapali = "Kapal\u0131"
    conn = get_conn()
    try:
        with conn:
            with conn.cursor() as cur:
                cur.execute(
                    """
                    UPDATE vanalar
                    SET durum = CASE
                        WHEN durum = %s THEN %s
                        ELSE %s
                    END
                    WHERE vana_id = %s;
                    """,
                    (acik, kapali, acik, vana_id),
                )
    except Exception as exc:
        return f"Vana guncelleme hatasi: {exc}", 500
    finally:
        conn.close()

    return redirect(url_for("index"))


@app.get("/api/tarlalar")
def api_tarlalar():
    conn = get_conn()
    try:
        with conn.cursor() as cur:
            cur.execute(
                """
                SELECT tarla_id, konum, donum, risk_esigi, traktor_durumu, nem_durumu
                FROM tarlalar
                ORDER BY tarla_id;
                """
            )
            rows = cur.fetchall()
    finally:
        conn.close()

    return jsonify(
        [
            {
                "tarla_id": r[0],
                "konum": r[1],
                "donum": float(r[2]) if r[2] is not None else None,
                "risk_esigi": float(r[3]),
                "traktor_durumu": r[4],
                "nem_durumu": r[5],
            }
            for r in rows
        ]
    )


if __name__ == "__main__":
    app.run(host="127.0.0.1", port=5000, debug=False)
