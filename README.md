# Gaze Mouse

**Sadece sıradan bir web kamerasıyla göz hareketleriyle bilgisayar kontrolü.**
Felç, ALS, omurilik yaralanması gibi nedenlerle ellerini kullanamayan kişiler için
ücretsiz ve açık kaynak bir erişilebilirlik aracı.

> Durum: 🧪 Erken prototip, yapılabilirlik testleri aşamasında.

## Neden?
Göz takibiyle bilgisayar kullanmayı sağlayan hazır cihazlar pahalı ve her yerde bulunmuyor.
Bu proje, neredeyse her dizüstü bilgisayarda bulunan web kamerasıyla aynı ihtiyaca
**ek donanım ve ücret olmadan** cevap vermeyi hedefliyor.

## İlk sonuçlar

Sıradan bir dizüstü web kamerasıyla (720p, 30 FPS), 15,6" ekranda, modelin **eğitimde hiç görmediği**
12 rastgele test noktasında:

| Ölçüm | Sonuç |
|---|---|
| Medyan bakış hatası | **1,47 cm** (ekran genişliğinin ~%4'ü) |
| Hataların %90'ı | 2,09 cm'nin altında |
| Yatay / dikey medyan hata | 0,83 cm / 1,09 cm |
| Çift kırpma algılama | 3/3 yakalandı, 0 yanlış alarm |
| Yüz takibi | 2887 karenin hepsinde, 30 FPS |

![Test noktalarında tahminler](docs/exp03_test_predictions.png)

*Yeşil: bakılan hedef, mavi: modelin tahminleri (son 10 karenin ortalaması).*

Karşılaştırılan modeller (medyan hata, cm):

| Eğitim verisi | Doğrusal Ridge | Polinom Ridge (2. derece) | Kernel Ridge (RBF) |
|---|---|---|---|
| Sadece 20 noktalı ızgara | 1,89 | 4,23 | 4,14 |
| Izgara + hareketli nokta takibi | **1,47** | 1,96 | 1,50 |

**Çıkarımlar:** Hareketli noktayı takip ettirerek toplanan veri, her modeli iyileştiriyor.
Az veriyle karmaşık modeller ezberliyor (aşırı öğrenme); basit doğrusal model en sağlamı.

**Sınırlar (dürüst not):** Bu sonuçlar tek kişi ve tek oturumdan. Kalibrasyondan sonra baş pozisyonu
değiştiğinde veya zaman geçtikçe doğruluğun ne kadar düştüğü henüz ölçülmedi. Sıradaki deneyler bunun için.

## Nasıl çalışır?
1. **MediaPipe Face Mesh** her karede yüzde 478 nokta bulur (göz bebekleri dahil).
2. [`gaze_mouse/features.py`](gaze_mouse/features.py) bu noktalardan 16 özellik çıkarır:
   göz bebeğinin göz köşelerine ve kapaklarına göre konumu, göz açıklığı, başın konumu ve dönüş açıları.
3. Kullanıcı ekranda noktalara bakarak ~1,5 dakikalık bir **kalibrasyon** yapar.
4. Bu veriyle kişiye özel bir **regresyon modeli** (scikit-learn) eğitilir: özellikler → ekran koordinatı.
5. Göz açıklığı (EAR) eşiklerle izlenerek kırpma ve **çift kırpma** algılanır.

## Yol haritası
- [x] Yüz ve göz bebeği takibi (MediaPipe Face Mesh, iris noktaları)
- [x] Ekranda noktalara bakarak **kişiye özel kalibrasyon**
- [x] Bakış tahmin modeli ve **cm cinsinden ölçülmüş doğruluk**
- [x] Çift kırpma algılama (ilk değerlendirme)
- [ ] Canlı imleç kontrolü + çift kırpma ile tıklama
- [ ] Baş hareketine ve zamana karşı dayanıklılık testi
- [ ] Yakınlaştırarak hassas tıklama (kalan ~1,5 cm hatayı telafi eder)
- [ ] Büyük ekran araç çubuğu: sol/sağ tık, kaydırma, klavye

## Kurulum
```bash
pip install -r requirements.txt
```

## Deneyleri çalıştırma
```bash
python experiments/01_face_iris_test.py        # yüz/göz bebeği yapılabilirlik testi
python experiments/02_collect_calibration.py   # ~1,5 dk kalibrasyon verisi toplama
python experiments/03_train_evaluate.py        # modelleri eğit, hatayı cm olarak ölç
```

## Yapı
```
gaze_mouse/    Paket: özellik çıkarma, ekran bilgisi
experiments/   Numaralı deneyler (her biri tek başına çalışır)
docs/          Sonuç görselleri
data/          Toplanan kalibrasyon verileri ve modeller (git'e eklenmez)
```

## Gizlilik
Program kamera görüntülerini **kaydetmez**. Sadece yüz üzerindeki nokta koordinatlarını
(sayıları) yerel diske yazar. Hiçbir veri internete gönderilmez.

## Uyarı
Bu bir araştırma prototipidir, tıbbi bir cihaz değildir.
