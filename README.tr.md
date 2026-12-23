# Gaze Mouse

**Sıradan bir web kamerasıyla, elleri kullanmadan bilgisayar kontrolü.**

Felç, ALS ya da omurilik yaralanması gibi nedenlerle ellerini kullanamayan kişiler için ücretsiz
ve açık kaynak bir erişilebilirlik aracı. İmleç gözle hareket eder, bakarak seçilir, göz
klavyesiyle yazılır; **konuşma panosuyla günlük ihtiyaçlar sesli söylenir ve yardım çağrılır**.
Ek donanım ve internet gerekmez, kamera görüntüsü hiçbir zaman kaydedilmez.

🇬🇧 [English README](README.md) (ayrıntılı sonuçlar, mimari ve geliştirme bilgisi)

**Demo (3:42):** gözle gezinme, YouTube, göz klavyesi ve konuşma panosu.

https://github.com/user-attachments/assets/6e534b5c-4075-4b24-a665-92f69eadba36

| Blok menüsü | Göz klavyesi | Görev çubuğu |
|---|---|---|
| ![Blok menüsü](docs/images/menu_cards.png) | ![Göz klavyesi](docs/images/eye_keyboard.png) | ![Görev çubuğu](docs/images/menu_taskbar.png) |

## Öne çıkanlar

- Dizüstü bilgisayar kamerasıyla, modelin hiç görmediği noktalarda **1,47 cm** medyan bakış hatası.
- **52 oturumda 4 saat gerçek kullanım:** YouTube'da, alışveriş sitelerinde ve WhatsApp'ta
  gezinmek, uygulama değiştirmek, gözle yazarak Google'da arama yapmak - sadece gözle.
- Programı **hiç görmemiş ikinci bir kişi**, ilk 6 dakikasında ilk kullanıcının ortalama hızında
  kullandı.
- Tüm etkileşimi sanal bir kullanıcıyla deneyen **212 test**; Python 3.10-3.12'de otomatik test (CI).
- **Kullanıcısıyla birlikte tasarlandı:** 40'tan fazla canlı test; her kuralın nedeni
  [docs/DESIGN.md](docs/DESIGN.md) dosyasında.

## Ne yapabiliyor?

- **İmleç** bakılan yere gelir; okurken titremez.
- Gözü **~0,6 sn kapalı tutmak** blok menüsünü açar: ekranın kendisi gösterilir, tıklanabilir her
  şey ayrı bir çerçevedir.
- İstenen bloğa **bakıp beklemek** onu seçer (köşedeki halka dolar); göz kırpmak gerekmez.
- **Kart sayfalarında** (videolar, ürünler) büyütme yapılmaz; **küçük hedeflerin** çevresi 1,6 kat büyütülür.
- **Görev çubuğuna** bakınca uygulamalar büyük kutular olarak çıkar, yanında Ses +/- ve Sessiz.
- Bir yazı alanı seçilince **göz klavyesi** açılır: büyük Türkçe tuşlar, bakış biraz kayınca
  değişmeyen "yapışkan" tuşlar ve ilk harflerden sonra **kelime önerileri**.
- **Konuşma panosu:** "Susadım", "Ağrım var", "Tuvalete gitmem lazım" gibi büyük kutular seçilince
  bilgisayar **sesli söyler** (Windows'un Türkçe sesi, internetsiz, tam ses). **Yaz, söyle** ile
  yazılan cümle seslendirilir. Aile, kişinin kendi cümlelerini `phrases.txt` dosyasına ekleyebilir.
- **YARDIM** düğmesi kırmızı bir ekran açar, iki tonlu ambulans sesi çalar ve "Yardım istiyorum"
  der. Müzik durur, diğer programlar susar; **Durdur** seçilene kadar kapanmaz.
- **Güvenli tıklama:** tıklamadan hemen önce öğe tekrar aranır; kaybolan bir düğmeye (reklamın
  *Atla* düğmesi) tıklanmaz, yeri değişen bir bağlantıya yeni yerinde tıklanır.
- Her seçim kalibrasyonu biraz düzeltir; oturuş değişirse menüde 15 saniyelik yeniden ayar çıkar.

## Kurulum

Gerekenler: Windows 10/11, web kamerası ve [Python 3.10-3.12](https://www.python.org/downloads/)
(kurulumda *Add python.exe to PATH* kutusunu işaretleyin).

1. Projeyi indirin ([ZIP](https://github.com/NidanurSigirta/gaze-mouse/archive/refs/heads/master.zip))
   ve klasöre çıkarın.
2. **`install.bat`** dosyasına çift tıklayın - bir kez; her şeyi kurar, isterseniz masaüstüne
   kısayol koyar.
3. **`start.bat`** dosyasına çift tıklayın - her seferinde. İlk seferde noktalara 2 kez baktırır
   (~2'şer dakika); sonra 15 saniyelik noktalarla doğrudan başlar. **F8** duraklatır, **F9** kapatır.

Yüzünüze önden iyi ışık gelmesi, sonucu her şeyden çok etkiler.

Bir bilgisayarda birden fazla kişi: `start.bat İSİM` (ya da komutlara `--profile İSİM`); herkesin
modeli ayrıdır. `gaze-mouse report` tüm oturumların isimsiz özetini verir.

## Gizlilik

- Kamera görüntüsü **hiçbir zaman kaydedilmez ve gösterilmez**; sadece yüz noktalarının koordinatları tutulur.
- Menü için alınan ekran görüntüleri **sadece bellekte** kalır.
- Yazılan metin ve ekrandaki öğelerin adları **kayda geçmez** (bunu bir test denetler).
- İnternete hiçbir veri gönderilmez.

## Uyarı

Bu bir araştırma prototipidir, **tıbbi bir cihaz değildir**. Yardım alarmı sadece odada duyulur:
kimseyi aramaz, mesaj göndermez ve programın açık olmasını gerektirir. Yardım çağırmanın tek yolu
olarak ona güvenmeyin.

Lisans: [MIT](LICENSE)
