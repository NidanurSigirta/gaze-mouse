# Gaze Mouse

**Sıradan bir web kamerasıyla elleri kullanmadan bilgisayar kontrolü.**
Felç, ALS, omurilik yaralanması gibi nedenlerle ellerini kullanamayan kişiler için ücretsiz ve
açık kaynak bir erişilebilirlik aracı. İmleç gözle hareket eder, bakarak seçilir, göz klavyesiyle
yazılır. Ek donanım gerekmez.

🇬🇧 [English README](README.md) (ayrıntılı sonuçlar, mimari ve geliştirme bilgisi orada)

> **Durum:** çalışan prototip. Canlı testte YouTube açıldı, gözle yazılarak video arandı ve
> oynatıldı - **sadece gözle**. Şimdiye kadar tek kullanıcıyla test edildi; çok kullanıcılı
> çalışma sürüyor ([protokol](docs/USER_STUDY.md)).

## Ne yapabiliyor?

- **İmleç** bakılan yere gelir; okurken titremez.
- Gözü **~0,6 sn kapalı tutmak** blok menüsünü açar: ekranın kendisi gösterilir, tıklanabilir her
  şey ayrı bir çerçevedir.
- İstenen bloğa **bakıp beklemek** (2 sn, dolan halka) onu seçer; göz kırpmak gerekmez.
- **Büyük hedefler** (video kartları) olduğu gibi kalır, **küçük hedeflerin** çevresi 1,6 kat büyütülür.
- **Görev çubuğuna** bakınca uygulamalar arasında geçilir; sistem tepsisi asla gelmez.
- Arama kutusu seçilince **göz klavyesi** açılır (büyük Türkçe tuşlar, harf başına 1,3 sn).
- Her seçim kalibrasyonu biraz düzeltir (**kendini düzelten kalibrasyon**).
- Kalibrasyon modele baş hareketini de öğretir; oturuşun değişirse menüde 15 sn'lik yeniden ayar düğmesi (Ayarla) çıkar.

## Öne çıkan sonuçlar

| Ölçüm | Sonuç |
|---|---|
| Modelin görmediği noktalarda medyan bakış hatası | **1,47 cm** |
| Yeni gün, düzeltmesiz / 9 noktalık oturum düzeltmesiyle | 7,64 cm → **2,23 cm** |
| Canlı kullanım: seçim başına süre | 6,1 sn (116 seçim, 42 dk) |
| Harf başına süre | 3,4 sn |
| Doğrudan bakışla doğru hedefe tıklama (simülasyon) | %8 → bu yüzden blok menüsü |

## Kurulum ve kullanım

Windows 10/11, Python 3.10-3.12 ve bir web kamerası gerekir.

```bash
python -m venv .venv && .venv\Scripts\activate
pip install -e .
gaze-mouse calibrate      # ~2 dk noktalara bak; farklı oturuşlarda 2-3 kez yap
gaze-mouse train          # kişisel bakış modelini eğit
gaze-mouse run            # 15 sn noktalar, sonra kullan. F8 duraklat, F9 kapat
```

Bir bilgisayarda birden fazla kişi: her komuta `--profile İSİM` ekleyin; herkesin modeli ayrıdır.
`gaze-mouse report` tüm oturumların isimsiz özetini verir.

## Gizlilik

- Kamera görüntüsü **hiçbir zaman kaydedilmez ve gösterilmez**; sadece yüz noktalarının koordinatları tutulur.
- Menü için alınan ekran görüntüleri **sadece bellekte** kalır.
- Yazılan metin ve ekrandaki öğelerin adları **kayda geçmez** (bunu bir test denetler).
- İnternete hiçbir veri gönderilmez.

## Uyarı

Bu bir araştırma prototipidir, **tıbbi bir cihaz değildir**.

Lisans: [MIT](LICENSE)
