"""Word suggestions for the eye keyboard.

Typing costs 2-3.5 s per letter with the eyes, so completing a word after its first letters
saves most of the work. The lists are built in, written for this project, and roughly ordered
by how common the words are in everyday use and in searches (frequent words first). Nothing
the user types is stored or learned: typed text never leaves the screen (see the privacy
notes in the README).
"""

from __future__ import annotations

_TR = """
ve bir bu da de için ile ne çok daha var en gibi ama olarak sonra kadar her nasıl neden
şimdi yeni ben sen biz siz onlar evet hayır merhaba teşekkürler lütfen tamam günaydın
iyi geceler kolay gelsin hoşça kal görüşürüz nasılsın iyiyim
youtube google haber haberleri hava durumu müzik şarkı şarkıları film filmi filmler dizi dizisi
diziler izle izlemek video videolar canlı yayın maç maçı özeti futbol basketbol galatasaray
fenerbahçe beşiktaş trabzonspor türkiye istanbul ankara izmir bursa antalya adana konya mersin
tarif tarifi yemek yemekleri tatlı kek pasta çorba çiçek çiçekler sipariş kargo indirim kampanya
fiyat fiyatı fiyatları satın almak ücretsiz online harita yol tarifi saat bugün yarın dün
hafta ay yıl sabah akşam gece öğle zaman tarih
anne baba kardeş abla abi aile arkadaş çocuk bebek kitap kitaplar okul üniversite ders dersleri
sınav sonuçları kpss yks lgs ödev matematik fizik kimya biyoloji tarih coğrafya ingilizce
türkçe almanca çeviri sözlük anlamı nedir nasıl yapılır nerede kimdir ne zaman kaç
sağlık hastane doktor eczane nöbetçi ilaç randevu belediye e-devlet vergi banka kredi
borsa dolar euro altın fiyatları hesap makinesi oyun oyunlar oyunu müzikleri radyo podcast
komik eğlenceli belgesel çizgi kısa uzun en iyi en yeni popüler trend gündem son dakika
spor spor toto lig süper ligi şampiyonlar
merkez mesaj mail e-posta telefon numara adres iletişim giriş kayıt şifre ayarlar yardım
araba otobüs uçak bilet otel tatil deniz plaj kamp yürüyüş
ev kira satılık kiralık iş ilanları maaş emekli bayram ramazan kurban doğum günü hediye
düğün nişan kına aşk sevgi mutluluk hayat dünya ülke şehir köy doğa hayvan kedi köpek kuş
resim fotoğraf çizim boyama el işi örgü dikiş moda elbise ayakkabı çanta saç makyaj cilt
bakım diyet spor egzersiz yoga uyku rüya tabiri burç burcu yorum yorumları inceleme
"""

_EN = """
the and for with how what why when where who is are to of in on a an my your
hello thanks please yes no ok good morning night weather news music song songs movie movies
series watch video videos live stream game games match highlights football soccer basketball
recipe recipes food cake soup flowers order delivery discount sale price prices buy free online
map directions time today tomorrow yesterday week month year
mom dad family friend friends kids baby book books school university lesson exam results
homework math physics chemistry biology history geography english translate dictionary meaning
health hospital doctor pharmacy appointment bank account calculator radio podcast
funny documentary cartoon short best new popular trending latest breaking
email phone number address contact login sign settings help
car bus plane ticket tickets hotel holiday beach camping hiking house rent jobs salary
birthday gift wedding love life world country city nature animals cat dog bird
photo photos drawing fashion dress shoes bag hair makeup skin care diet exercise yoga sleep
"""

WORDS = {
    "tr": list(dict.fromkeys(_TR.split())),
    "en": list(dict.fromkeys(_EN.split())),
}


def current_word(text: str) -> str:
    """The word being typed: everything after the last space."""
    return text.rsplit(" ", 1)[-1]


def next_letters(text: str, lang: str) -> frozenset[str]:
    """Letters that continue the word being typed into a known word (empty: no opinion - no
    word started, or the word is not in the list, for example a name)."""
    prefix = current_word(text)
    if not prefix:
        return frozenset()
    n = len(prefix)
    words = WORDS.get(lang, WORDS["en"])
    return frozenset(w[n] for w in words if len(w) > n and w.startswith(prefix))


def suggest(text: str, lang: str, n: int = 3) -> list[str]:
    """Up to ``n`` words that start with the word being typed (most common first).

    No suggestions before the first letter of a word, for numbers, or once the typed word is
    already longer than any match."""
    prefix = current_word(text)
    if not prefix or any(ch.isdigit() for ch in prefix):
        return []
    words = WORDS.get(lang, WORDS["en"])
    return [w for w in words if w.startswith(prefix) and w != prefix][:n]
