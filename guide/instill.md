---
baslik: Instilling Hesaplayıcı
ozet: Amulete notable işlemek için gereken Liquid Emotion tarifleri, stoğuna göre ne üretebileceğin, bench adımları ve maliyet.
sira: 7
esdeger: instill
---

## Instilling nedir?

Path of Exile 2'de bir amulete pasif ağaçtaki bir **notable**'ı işlemek (instill) için **tam 3 Liquid Emotion** gerekir. **Sıra önemlidir**: `Ire → Greed → Greed` ile `Greed → Ire → Greed` farklı notable'lar verir. **Instilling** sayfası ([aç](/instill)) bütün tarifleri listeler ve stoğuna göre hesap yapar.

## Duygu kademeleri

Düşükten yükseğe 10 kademe vardır: **Ire** (1), Guilt, Greed, Paranoia, Envy, Disgust, Despair, Fear, Suffering, **Isolation** (10). Yeniden döküm tezgahında (bench) **3 aynı duygu 1 üst kademe** olur. Bu yüzden kademe *t*, **3^(t-1) Ire** eder; bir Isolation 19.683 Ire eşdeğeridir.

**Potent** duygular (Melancholy, Ferocity, Contempt) bu zincirin dışındadır: yükseltilemez ve bench'ten çıkmaz. Yalnız ağaçta bulunmayan, **yalnız instill ile alınan** notable'ların tariflerinde geçerler. **Ancient** duygular yalnız Time-Lost mücevherlerde çalışır, amulette değil; bu yüzden tariflerde yoktur.

## Sayfa nasıl kullanılır?

- **Stokun:** üstteki ızgarada her duygunun simgesi, oyundaki adı ve **−  / adet / +** kutusu vardır; her duygudan kaç tane olduğunu yaz. **Bench kullan** açıkken eksik kalan duygular, alt kademelerden 3:1 yükseltilerek karşılanır. Bir **simgenin üzerine gelince** (telefonda dokununca) bilgi penceresi açılır: adı, kademesi, Ire eşdeğeri, bench'te neye dönüştüğü, kaç tarifte geçtiği ve stokun.
- **Tarif kartları:** notable'ın adı ve etkileri solda, tarifin **3 duygusu sırayla (1, 2, 3 numaralı simgeler)** sağdadır; simgelerin üzerine gelince yine bilgi penceresi açılır. Stok girdiysen kartta **Üretilebilir**, **Bench ile üretilebilir** (açılır **Bench adımları** alttan üste yazar, örn. *6× Greed → 2× Paranoia*) ya da **Eksik: …** rozeti çıkar.
- **Ire eşdeğeri:** tarifin bench'e göre ham maliyeti. Potent duygular ayrı sayılır.
- **Arama ve süzgeçler:** notable adı ya da etki yaz (İngilizce ya da Türkçe). **Yalnız üretilebilenler**, **Yalnız-instill notable'larını göster**, **Potent tarifleri gizle** ve sıralama (ad, Ire eşdeğeri, piyasa maliyeti) vardır. Etki satırları üstteki TR | EN seçiminin dilinde gelir.
- **Yuva simülatörü:** üç yuvaya sırayla duygu seç, hangi notable çıktığını gör. Altında aynı üç duygunun **diğer sıralamaları** ve çıkan notable'lar listelenir.
- **Fiyatlar (isteğe bağlı):** duygu başına piyasa fiyatı ve bir birim adı gir. Hesaplayıcı her duygunun en ucuz edinme yolunu bulur (*kademe t için: piyasa fiyatı ile 3 × bir alt kademenin en ucuz fiyatından küçüğü*) ve alt kademeleri yükseltmenin daha ucuz olduğu tarifleri **tasarruf** olarak gösterir. Fiyatlar yalnız tarayıcında saklanır; sitede hazır fiyat yoktur.

## Dikkat

> - **Corrupted, Mirrored ve Sanctified** amuletler instill edilemez.
> - Ağaçta **zaten aldığın** bir notable'ı instill etmek ek etki vermez.
> - Mevcut bir instill **silinemez**, yalnız yeni bir tarifle üzerine yazılır.
> - Sınıf başlangıç notable'ları tariflerde yoktur.
> - 1.0'da duygular Waystone'a uygulanmaz (0.5.4 mekaniğiydi).

## Veri ve sınırlar

Tarifler Grinding Gear Games'in resmi pasif ağaç verisinden (`poe2-skilltree-export`) alınır: **959 tarif**, bunların 18'i yalnız instill ile alınır (17 notable ve **Zarokh's Gift**, bir Sinister mücevher soketi). Bench (3:1), Potent ve Ancient kuralları veride yer almaz, oyun rehberlerine dayanır; değişirse oyunda doğrula. Üretilebilirlik hesabı her duyguyu tek bir yerde harcar (aynı stok iki kez sayılmaz).
