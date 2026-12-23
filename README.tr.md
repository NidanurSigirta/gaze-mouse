# Gaze Mouse

**Sıradan bir web kamerasıyla elleri kullanmadan bilgisayar kontrolü.**
Felç, ALS, omurilik yaralanması gibi nedenlerle ellerini kullanamayan kişiler için ücretsiz ve
açık kaynak bir erişilebilirlik aracı. İmleç gözle hareket eder, bakarak seçilir, göz klavyesiyle
yazılır; **konuşma panosuyla sesli konuşulur ve yardım çağrılır**. Ek donanım gerekmez.

🇬🇧 [English README](README.md) (ayrıntılı sonuçlar, mimari ve geliştirme bilgisi orada)

> **Durum:** çalışan prototip. İlk kullanıcısı tarafından **26 canlı oturumda 2,5 saat**
> kullanıldı: YouTube'da ve bir alışveriş sitesinde gezinmek, uygulama değiştirmek, gözle yazarak
> Google'da ve YouTube'da arama yapmak - **sadece gözle**. Çok kullanıcılı çalışma sürüyor
> ([protokol](docs/USER_STUDY.md)).

| Blok menüsü | Göz klavyesi | Görev çubuğu |
|---|---|---|
| ![Blok menüsü](docs/images/menu_cards.png) | ![Göz klavyesi](docs/images/eye_keyboard.png) | ![Görev çubuğu](docs/images/menu_taskbar.png) |

## Ne yapabiliyor?

- **İmleç** bakılan yere gelir; okurken titremez.
- Gözü **~0,6 sn kapalı tutmak** blok menüsünü açar: ekranın kendisi gösterilir, tıklanabilir her
  şey ayrı bir çerçevedir.
- İstenen bloğa **bakıp beklemek** (2 sn, dolan halka) onu seçer; göz kırpmak gerekmez.
- **Kart sayfalarında** (videolar, mağaza ürünleri) büyütme yapılmaz; **küçük hedeflerin** çevresi 1,6 kat büyütülür.
- **Görev çubuğuna** bakınca uygulamalar büyük kutular olarak çıkar, yanında Ses +/- ve Sessiz; sistem tepsisi asla gelmez.
- Arama kutusu seçilince **göz klavyesi** açılır (büyük Türkçe tuşlar, harf başına 1,3 sn). Bakılan tuş
  "yapışkandır": bakış biraz kayınca harf değişmez. İlk harflerden sonra **kelime önerileri** çıkar
  ("mer" → *merhaba*); yazılanlar hiçbir yere kaydedilmez.
- Menüdeki **Konuş** düğmesi konuşma panosunu açar: "Susadım", "Ağrım var", "Tuvalete gitmem lazım"
  gibi büyük kutular, seçilince bilgisayar **sesli söyler** (Windows'un Türkçe sesi, internetsiz;
  ses kısık olsa bile %100 sesle). Pano açıkken arkadaki video ve müzik durur, panodan çıkınca
  devam eder.
  **Yaz, söyle** ile göz klavyesinde yazılan cümle seslendirilir. Aile, kişinin kendi cümlelerini
  profil klasöründeki `phrases.txt` dosyasına (her satıra bir cümle) yazabilir.
- **YARDIM** düğmesi kırmızı bir ekran açar, bilinen iki tonlu **ambulans sesi** çalar ve "Yardım istiyorum" der; çalan
  video ya da müzik duraklatılır, diğer programların sesi kısılır, ses %100'e çıkar. Kendiliğinden
  kapanmaz, sadece **Durdur** seçilince susar; sonra her şey (müzik dahil) eski haline döner.
- Menü açıkken kaybolan bir düğmeye (reklamın *Atla* düğmesi gibi) **tıklanmaz**.
- Her seçim kalibrasyonu biraz düzeltir (**kendini düzelten kalibrasyon**).
- Kalibrasyon modele baş hareketini de öğretir; oturuşun değişirse menüde 15 sn'lik yeniden ayar düğmesi (Ayarla) çıkar.

## Öne çıkan sonuçlar

| Ölçüm | Sonuç |
|---|---|
| Modelin görmediği noktalarda medyan bakış hatası | **1,47 cm** |
| Yeni gün, düzeltmesiz / 9 noktalık oturum düzeltmesiyle | 7,64 cm → **2,23 cm** |
| Canlı kullanım: seçim başına süre | 5,4 sn (527 seçim, 154 dk) |
| Harf başına süre (son oturum) | 2,3 sn, hiç silme yok |
| Doğrudan bakışla doğru hedefe tıklama (simülasyon) | %8 → bu yüzden blok menüsü |

## Kurulum ve kullanım

**En kolayı, Python gerekmez:** [son sürüm](https://github.com/NidanurSigirta/gaze-mouse/releases/latest)
sayfasından `GazeMouse-<sürüm>-windows.zip` dosyasını indirin, ayıklayın ve **`GazeMouse.exe`**'ye
çift tıklayın. İlk seferde noktalara 2 kez baktırır (~2'şer dk), sonra doğrudan başlar. İçindeki
`OKU-BENI.txt` her şeyi anlatır. Windows "imzasız program" uyarısı verirse: *Ek bilgi* → *Yine de çalıştır*.

**Kaynak koddan** (Windows 10/11, [Python 3.10-3.12](https://www.python.org/downloads/), web kamerası):
projeyi indirin ([ZIP](https://github.com/NidanurSigirta/gaze-mouse/archive/refs/heads/master.zip)),
sonra çift tıklayın:

1. **`install.bat`** - bir kez; her şeyi kurar, isterseniz masaüstüne kısayol koyar.
2. **`start.bat`** - her seferinde; `GazeMouse.exe` ile aynı işi yapar. F8 duraklat, F9 kapat.

**Komut satırından:**

```bash
python -m venv .venv && .venv\Scripts\activate
pip install -e .
gaze-mouse setup          # ilk kullanım: 2 kalibrasyon (~2'şer dk) + eğitim
gaze-mouse run            # 15 sn noktalar, sonra kullan. F8 duraklat, F9 kapat
```

Bir bilgisayarda birden fazla kişi: her komuta `--profile İSİM` ekleyin (ya da `start.bat İSİM`);
herkesin modeli ayrıdır.
`gaze-mouse report` tüm oturumların isimsiz özetini verir.

## Gizlilik

- Kamera görüntüsü **hiçbir zaman kaydedilmez ve gösterilmez**; sadece yüz noktalarının koordinatları tutulur.
- Menü için alınan ekran görüntüleri **sadece bellekte** kalır.
- Yazılan metin ve ekrandaki öğelerin adları **kayda geçmez** (bunu bir test denetler).
- İnternete hiçbir veri gönderilmez.

## Uyarı

Bu bir araştırma prototipidir, **tıbbi bir cihaz değildir**. Yardım uyarısı sadece odada duyulur:
kimseyi aramaz veya mesaj göndermez ve programın açık olmasını gerektirir. Yardım çağırmanın tek
yolu olarak ona güvenmeyin.

Lisans: [MIT](LICENSE)
