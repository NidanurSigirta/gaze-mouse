# Gaze Mouse

**Sadece sıradan bir web kamerasıyla göz hareketleriyle bilgisayar kontrolü.**
Felç, ALS, omurilik yaralanması gibi nedenlerle ellerini kullanamayan kişiler için
ücretsiz ve açık kaynak bir erişilebilirlik aracı.

> Durum: 🧪 Çalışan prototip. Canlı testte **YouTube'u açmak, video aramak (gözle yazarak) ve oynatmak
> sadece gözle** yapıldı. Tek kullanıcıyla test edildi.

## Ne yapabiliyor?
- **İmleç** bakılan yere gelir (sakinleştirilmiş, okurken titremez).
- Gözü **~0,6 sn kapalı tutmak** bir **blok menüsü** açar: ekranın kendisi gösterilir, tıklanabilir her şey
  ayrı bir çerçeve (blok) olur. İstenen bloğa **bakıp beklemek** (2 sn, dolan halka) onu seçer: göz kırpmak gerekmez.
- **Büyük hedefler** (video kartları) normal boyutta, **küçük hedefler** (düğmeler, yorumlar, oynatıcı ayarları,
  Google önerileri) bakılan bölge 1,6 kat **büyütülerek** gösterilir.
- Sağda hep aynı yerde 4 büyük düğme: **Yukarı / Aşağı** kaydır, **Geri**, **Kapat**.
- **Görev çubuğuna** bakınca uygulama düğmeleri (Chrome, YouTube…) gelir; sistem tepsisi (ağ, ses) asla gelmez.
- Bir **arama kutusu** seçilince **göz klavyesi** açılır: büyük tuşlu Türkçe Q düzeni, tuşa 1,3 sn bakınca harf yazılır.
- **Kendini düzelten kalibrasyon:** her seçimde bakış ile seçilen düğme arasındaki sistematik kayma biraz düzeltilir.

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

## Canlı testlerden çıkanlar
Her canlı test oturumu (sadece sayılar: bakış koordinatları ve menü olayları) kaydedildi ve
kullanıcı geri bildirimiyle birlikte bir sonraki tasarımı belirledi. Kod yorumlarında her kararın
hangi testten çıktığı yazılıdır.

| Sorun (kullanıcının sözleriyle) | Çözüm |
|---|---|
| "Sürekli göz kırpmak aşırı yoruyor" | Seçim için kırpma yerine **bakıp bekleme** |
| "Okuyamadan seçiliyor, mouse çok hızlı kıpırdıyor" | 2 sn bekleme + 1,5 sn okuma payı, sakinleştirilmiş imleç |
| "Benden bağımsız açılmasın" | Kaydırma tek seferlik, menü asla kendiliğinden açılmaz |
| "Görselsiz saçma yazılar, karışık" | Video kartları **ekran görüntüsünden** bulunur (erişilebilirlik ağacı küçük resimleri vermiyor) |
| "Her şeyi blok blok alıp seçsin" | Menü = sayfanın kendisi, her tıklanabilir şey ayrı çerçeve |
| "Küçük şeylerde büyüsün, videolar küçülmesin" | Büyütme kararı **bakılan hedefin boyutuna** göre |
| "Google'a geçemiyorum" | Görev çubuğu uygulama düğmeleri (sistem tepsisi hariç) |
| "Arama kutusunu seçiyorum ama yazamıyorum" | Göz klavyesi |

Son canlı test (7,3 dk): YouTube görev çubuğundan açıldı → arama kutusu → klavyeyle yazıldı → Ara →
sonuçtan video açıldı → tam ekran; ardından Google'da iki arama yapıldı.

| Ölçüm (son testler) | Sonuç |
|---|---|
| Oturum kalibrasyonu (9 nokta, düzeltilmiş medyan hata) | 1,1 – 2,9 cm (gün ve oturuşa göre değişiyor) |
| Menüde bir seçim | medyan 5–6,5 sn |
| Klavyede bir harf | medyan 3,3 sn; her 3–4 harfte bir düzeltme (Sil) |
| Menü açılışı (ekran görüntüsü + kart bulma + erişilebilirlik ağacı) | ~0,4–0,6 sn |
| Ekrandan video kartı bulma | ~80 ms; test görüntülerinde ana sayfa 6/6, izleme sayfası yan listesi 4/4, kanal rafı 12/12 |

## Nasıl çalışır?
1. **MediaPipe Face Mesh** her karede yüzde 478 nokta bulur (göz bebekleri dahil).
2. [`gaze_mouse/features.py`](gaze_mouse/features.py) bu noktalardan 16 özellik çıkarır:
   göz bebeğinin göz köşelerine ve kapaklarına göre konumu, göz açıklığı, başın konumu ve dönüş açıları.
3. Kullanıcı ekranda noktalara bakarak ~1,5 dakikalık bir **kalibrasyon** yapar.
4. Bu veriyle kişiye özel bir **regresyon modeli** (scikit-learn) eğitilir: özellikler → ekran koordinatı.
5. Göz açıklığı (EAR) eşiklerle izlenerek kırpma ve uzun kapatma algılanır.
6. Her oturum başında **9 noktalık kısa kalibrasyon** modeli o günkü oturuşa uyarlar
   (hata 3 cm'yi geçerse bir kez tekrarlanır, bozuk ölçülen noktalar atılır).
7. Menü açılınca:
   - Tıklanabilir öğeler **Windows UI Automation** ile bulunur
     ([`targets.py`](gaze_mouse/targets.py)); ekranda gerçekten görünmeyenler elenir.
   - Video kartları ekran görüntüsünden **OpenCV** ile bulunur ([`vision.py`](gaze_mouse/vision.py)):
     zemin rengi → içerik maskesi → 16:9 / 9:16 dikdörtgenler → ızgaraya hizalama → başlık bloğu.
   - Menü ([`menu.py`](gaze_mouse/menu.py)) ve klavye ([`keyboard.py`](gaze_mouse/keyboard.py)) Pillow ile çizilir.

## Yol haritası
- [x] Yüz ve göz bebeği takibi (MediaPipe Face Mesh, iris noktaları)
- [x] Ekranda noktalara bakarak **kişiye özel kalibrasyon**
- [x] Bakış tahmin modeli ve **cm cinsinden ölçülmüş doğruluk**
- [x] Çok oturumlu model + oturum başı 9 noktalık düzeltme
- [x] Canlı imleç kontrolü, bakıp bekleyerek seçim
- [x] Blok menüsü, ekrandan video kartı bulma, boyuta göre büyütme
- [x] Görev çubuğundan uygulama değiştirme
- [x] Göz klavyesi
- [ ] Daha hızlı yazma (kelime tahmini, sık harfler ortada)
- [ ] Farklı kullanıcılar ve ışık koşullarıyla test
- [ ] Kurulum kolaylığı (tek tıkla başlatma)

## Kurulum
```bash
pip install -r requirements.txt
```

## Kullanım
```bash
python experiments/02_collect_calibration.py   # ilk kez: ~1,5 dk kalibrasyon verisi (birkaç oturum önerilir)
python experiments/07_train_multi_session.py   # tüm kalibrasyon oturumlarından modeli eğit
python -m gaze_mouse                           # çalıştır: önce 9 noktaya bak, sonra kullan
```
F8: duraklat / devam, F9: kapat.

## Deneyler
```bash
python experiments/01_face_iris_test.py        # yüz/göz bebeği yapılabilirlik testi
python experiments/03_train_evaluate.py        # modelleri karşılaştır, hatayı cm olarak ölç
python experiments/04_cursor_stability.py      # imleç sabitleme ayarları
python experiments/05_ui_targets.py            # ekrandaki tıklanabilir öğeler (UI Automation)
python experiments/06_snap_simulation.py       # hedefe yapıştırma simülasyonu
python experiments/07_train_multi_session.py   # oturumlar arası doğruluk (bir oturumu dışarıda bırak)
```

## Yapı
```
gaze_mouse/    Paket: özellikler, kalibrasyon, imleç, menü, klavye, ekrandan kart bulma
experiments/   Numaralı deneyler (her biri tek başına çalışır)
docs/          Sonuç görselleri
data/          Toplanan kalibrasyon verileri ve modeller (git'e eklenmez)
```

## Gizlilik
Program kamera görüntülerini **kaydetmez**. Sadece yüz üzerindeki nokta koordinatlarını
(sayıları) yerel diske yazar. Hiçbir veri internete gönderilmez.
- Menü için alınan **ekran görüntüleri sadece bellekte** tutulur, diske yazılmaz.
- Ekrandaki öğelerin adları ve **göz klavyesiyle yazılan metin kayda geçmez**;
  oturum kaydında sadece olay türleri ve süreler bulunur.

## Uyarı
Bu bir araştırma prototipidir, tıbbi bir cihaz değildir.
