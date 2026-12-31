---
baslik: Build Görüntüleyici
ozet: Path of Building 2 koduyla hazır bir build'i incele: skill'ler, eşyalar, pasif ağaç ve DPS tek sayfada.
sira: 7
esdeger: build
---

## Ne işe yarar?

**Build** sayfası ([aç](/build)) hazır bir build'i incelemek içindir: bir Path of Building 2 kodu yapıştırırsın, karakter tek sayfada açılır.

![Build görüntüleyici: özet ve skill kartları](build-ozet.webp)

## Kod nereden bulunur?

1. Kod ekranının altındaki **Build mi arıyorsun?** bölümünde resimlerden seç: önce sınıf (ve ascendancy), sonra sekmelerden **Skill'ler** (ana ya da Spirit skill, skill'e bağlı support), **Pasifler** (pasif, anoint, skill özelliği), **Eşyalar** (ekipman, silah, silah düzeni, Squire, belirli taban ve mod) ve **Sınırlar** (seviye, Life, ES, EHP, DPS). Seçtiklerin altta etiket olarak toplanır; **poe.ninja'da ara** düğmesi bunları poe.ninja'nın kendi adres parametrelerine çevirip listeyi yeni sekmede açar. Exilepedia poe.ninja'dan veri çekmez. Filtreler bu tarayıcıda hatırlanır, **Temizle** ile sıfırlanır. En çok Life/ES/EHP ve DPS sınırlarını poe.ninja kabul etmezse yok sayar.
2. Beğendiğin karakterin sayfasında **Import code for Path of Building** kodunu kopyala.
3. Kodu kutuya yapıştır; build kendiliğinden açılır. Kendi Path of Building 2 kodun da olur.

Bağlantı (link) değil, **kodun kendisi** gerekir. Exilepedia poe.ninja'dan veri çekmez. Path of Exile 1 kodları kabul edilmez.

## Sayfada neler var?

- **Takma sırası:** ekipmanın altında eşyalar gereken seviyeye göre sıralanır; birine tıklayınca kartı açılır.
- **Yazarın notu:** koddaki PoB notu varsa aşama düğmelerinin altında açılır bir kutuda durur.
- **Özet:** ascendancy, seviye, ana skill'in DPS'i, Life, Energy Shield ve pasif puan sayısı.
- **Karakter değerleri (ekipmanın yanında):** ana skill'in DPS'i, hızı ve kritik şansı; Strength, Dexterity, Intelligence, hareket hızı, Life, Energy Shield, Runic Ward, Mana, Spirit, Armour, Evasion, block şansı, dirençler, EHP ve tek vuruşta dayanılan en yüksek hasar. Path of Building hesaplar; PoB motoru o an kapalıysa bölüm görünmez.
- **Skill'ler:** her skill'in koddaki seviyesi, support'ları ve DPS'i; gereken nitelik üstte yazar. Bir gem'in ya da support'un üzerine gelince bilgi penceresi açılır, tıklayınca kartı.
- **Ekipman:** bir eşyaya tıklayınca modları ve **Ticarette ara** bağlantısı görünür. Unique eşyalar adıyla aranır; diğerlerinde eşleşen modların yarısı tutan eşyalar gelir. Aramaya eklenemeyen mod sayısı yazılır. Lig adı kod ekranından değiştirilir. Yuvaya göre ayarlanabilen arama için aşağıdaki **Benzerini ara** bölümüne bak.
- **Pasif ağaç:** solda küçük ağaç haritası (alınan node'lar altın, ascendancy sol altta), sağda keystone ve notable listesi. Node'lar gerçek simgeleriyle çizilir. Haritayı sürükle, **fare tekerleğiyle** (ya da **+ / −** ile) yakınlaştır, **Tüm ağacı göster** ile bütününü gör, **⛶** ile tam ekrana geç (Esc ile çık); ascendancy penceresini adının yazdığı düğmeyle açıp kapatabilirsin; listedeki bir satıra tıklayınca node haritada işaretlenir. Haritanın sol üstündeki **arama kutusu** [pasif ağaçtaki arama](/rehber/agac) gibi çalışır. **Ağaçta göster** node'ları [pasif ağaç](/rehber/agac) sayfasında açar (mevcut ağacın değişeceği için önce sorar).
- **Ascendancy görünümü:** köşedeki ascendancy penceresine dokun; harita alanını kaplar ve düğüm adları yazar. Altın halkalı olanlar alınan, soluklar alınmayan. **← Ana ağaç** geri döner.
- **Ascendancy seçimleri:** oyunda "Select One" diye soran düğümlerin seçenekleri haritanın altında oyundaki sırayla durur. Yeşil **✓ Bunu seç** build'in seçtiğidir. Build'de yazmıyorsa bilinmediği söylenir; eski kayıtlarda build kodunu yeniden yüklemek yeter.

![Ekipman bölümü](build-ekipman.webp)

![Pasif ağaç haritası ve listesi](build-pasif.webp)

## Sayfada gezinme

Sağ kenardaki **bölüm rayı** Özet, Skill'ler, Ekipman ve Pasif ağaç bölümlerine tek tıkla götürür (telefonda alttaki çubuk). Aşağı kaydırınca DPS, Life ve Energy Shield üst menünün altında kalır.

## Aşamalar

Sayfa yalnız kodda ne varsa onu gösterir: skill'ler, support'lar, eşyalar ve pasif ağaç yazarın koyduğu gibidir. Exilepedia yedek support, alınma sırası ya da seviyeye göre tahmin **önermez**.

Bazı rehber kodlarında birden çok **aşama** bulunur. O zaman üstte aşama düğmeleri çıkar ve sayfanın tamamı (DPS dahil) seçtiğin aşamayı gösterir; en son baktığın aşama build başına hatırlanır. Aşamaları olmayan kodlar (poe.ninja kodları gibi) karakterin yalnız bir anını taşır: ara seviyelerde kullanılanlar kodda yoktur.

## Gem kuralları

Skill başına aynı kategoriden tek support takılır. Lineage ve Spirit ayıran support'lar (ör. Clarity) karakterde yalnız bir skill'e takılır. Aynı skill gem'i bir kez eklenir (Spectre ve Companion hariç), elle en fazla 9 skill gem'i. Son iki kural rehber kaynaklarına dayanır.

## Benzerini ara

Mücevher, flask ve charm dışındaki eşyalarda **⚙ Benzerini ara** düğmesi bir panel açar:

- Eşyanın hangi özellikleri aransın (kutuyu işaretle) ve istersen en az değeri.
- İşaretlilerden en az kaçı tutsun.
- **+ Özellik ekle**: o eşya türünde çıkabilen özellikler ve **toplam direnç, Life, Mana, Energy Shield** aramaları. Eklediklerin her sonuçta bulunur.
- **En fazla fiyat:** bu fiyata kadar olan ilanlar. Yanındaki listeden para birimini seç (başta **Exalted Orb** seçilidir); **Fark etmez** seçiliyken sayı Exalted karşılığı sayılır. Bir para birimi seçersen yalnız onunla satılanlar gelir.
- **Unique eşyada** panel, sıradan özellikleriyle **unique olmayan** bir benzerini arar; unique'e özel etkiler aramaya eklenemez.
- **Gereken seviyesi en fazla:** kutuya yazdığın seviyeyle takılabilen eşyalar gelir; işareti kaldırırsan seviye sınırı olmaz. Kutu, aşama adında seviye aralığı varsa onun üstüyle, yoksa koddaki karakter seviyesiyle dolu gelir.

**Ticarette ara** aramayı ticaret sitesinde açar. Implicit ve rune özellikleri aramaya girmez; en ucuz eşya önce gelir.

## DPS nasıl hesaplanır?

Path of Building'in hesap motoru, kodun içindeki eşyalar, ağaç, mücevherler ve ayarlarla çalışır. Bunun için kod sunucumuza gönderilir ve **saklanmaz**. PoB her etkiyi hesaplamaz; sayı kodu üreten programdaki ayarlara da bağlıdır.

## Sınırlar

> Kodda pasiflerin alınma sırası yoktur: ağaç haritası ve liste node'ların tamamını gösterir. İkinci silah setine özel pasifler gösterilmez.

Açtığın son build tarayıcında saklanır. **Başka build aç** ile yenisini yapıştırırsın.

## Build kaydetme

Üst şeritteki **Kaydet** ile build'e bir ad verip saklarsın (en çok 30). Kayıtların, üst şeritteki **Build'lerim** düğmesiyle açılır (kod ekranında da görünür): **Aç**, **Adını değiştir**, **Sil**. Kayıtlar yalnız bu tarayıcıdadır; sunucuya gönderilmez, başka cihazda görünmez ve tarayıcı verisini silersen gider.
