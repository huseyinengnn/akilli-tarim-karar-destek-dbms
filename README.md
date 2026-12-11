# akilli-tarim-karar-destek-dbms
Bu projemde VTYS ile ilgili tarlaların sulamaya uygun olup olmaması , traktörün girip giremeyeceği ya da vanaların açılıp açılamaması gibi durumları yönetebildiğimiz anlık veriler çekebildiğimiz bir proje yaptım.


# Akıllı Tarım Karar Destek ve İzleme Sistemi

PostgreSQL, Flask ve Open-Meteo API kullanarak tarla nem/sulama durumunu ve traktör giriş riskini izleyen karar destek uygulaması.

## Özellikler
- **İlişkisel Veritabanı (`akilli_tarim`):** `sahipler`, `tarlalar`, `sensorler`, `sensor_okumalari`, `vanalar`, `hava_durumu_kayitlari` ve `traktor_giris_loglari` tabloları.
- **PL/pgSQL İş Mantığı:** `tarla_nem_durumu_guncelle` ve `traktor_giris_iste` fonksiyonları ile otomatik durum analizi ve giriş loglama.
- **Canlı Meteoroloji Entegrasyonu:** Open-Meteo API üzerinden çekilen yağış ve zemin nemi verileriyle risk skoru hesaplama.
- **Flask Kontrol Paneli:** Tarla kartları, manuel nem girişi, vana kontrolü, sensör okumaları ve traktör log tabloları.
## Görseller
<img width="1845" height="970" alt="image" src="https://github.com/user-attachments/assets/31862e5b-4350-40df-8b45-15137714b2f9" />
<img width="1845" height="972" alt="image" src="https://github.com/user-attachments/assets/2655e40f-0879-4c1a-b9ce-bd155cdc80ad" />
<img width="1845" height="967" alt="image" src="https://github.com/user-attachments/assets/b5fb14a7-11e9-4d1a-8b0a-d41d12feb73f" />




## Çalıştırma
1. PostgreSQL'de `akilli_tarim` veritabanını oluşturun ve tablo/fonksiyon SQL betiklerini çalıştırın.
2. Bağımlılıkları kurun:
   ```bash
   pip install flask psycopg2-binary requests
