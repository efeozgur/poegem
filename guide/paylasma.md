---
baslik: Paylaşma ve içe aktarma
ozet: Bağlantı ve kodla paylaşma, Path of Building 2 içe aktarma, verilerin taşınması.
sira: 9
esdeger: sharing
---

## Pasif ağaç build'ini paylaşma

**Ağaç** sayfasında alınan node'lar, sınıf, ascendancy, nitelik seçimleri ve Skiller sekmesindeki skill'ler kısa bir **kod** olarak yazılır (yaklaşık 300 karakter).

- **Link kopyala**: `exilepedia/agac?b=…` biçiminde bir bağlantı kopyalar. Telefonda paylaşım menüsünü açar. Linki açan kişi build'ini görür; kendi ağacında seçim varsa üzerine yazılmadan önce **sorulur**. Mesajlaşma uygulamalarında bağlantı önizlemesi sınıfı, ascendancy'yi, puanı ve bazı notable adlarını gösterir.
- **Kodu kopyala**: aynı bilgiyi bağlantısız kod olarak verir.
- **Kod yükle**: aşağıdaki kod türlerini kabul eder.

> **Not:** Paylaşılan build linkleri arama motorlarına kapalıdır; yalnızca linki bilenler görür.

## Hangi kodlar yüklenebilir?

**Kod yükle** düğmesine şunlardan birini yapıştırabilirsin:

- Exilepedia'nın kodu ya da `agac?b=` bağlantısı.
- **Path of Building 2** kodu (PoB2'de *Import/Export > Generate* ile alınan metin).

### Path of Building 2 içe aktarma

Yapıştırdığın PoB2 kodundan şunlar alınır: **sınıf ve ascendancy**, aktif **pasif ağaç node'ları**, nitelik node'larındaki Str/Dex/Int seçimi ve aktif skill setindeki **skill grupları** (her grubun ilk aktif gem'i skill, diğerleri support olur).

Şunlar **alınmaz**: silah setleri, mücevherler, eşyalar, notlar ve mastery seçimleri. Başlangıç node'ları ve bu ağaçta bulunmayan node'lar atlanır ve kaç tane olduğu bildirilir.

> **Uyarı:** **Path of Exile 1** için üretilmiş Path of Building kodları reddedilir; yalnızca Path of Exile 2 build'leri yüklenir. pobb.in gibi **bağlantılar** alınamaz (tarayıcı güvenliği yüzünden); o sitede kodu kopyalayıp buraya yapıştırman gerekir.

## Build Planı'nı yayınlama

**Build Planı > Plan** ekranının altındaki **Yayınla ve link al** düğmesi build'ini sunucuya kaydeder ve `exilepedia/b/…` biçiminde kısa bir link verir (telefonda paylaşım menüsü açılır, bilgisayarda link panoya kopyalanır).

- Yayına **sınıf, ascendancy, skill'ler, adımlar, pasif ağaç yolu ve adım notları** girer. Eşya önerileri ve "neden" satırları girmez.
- Linki açan kişi build'i **salt-okunur** görür. **Kendi build'ime kopyala** onu kendi Build Planı'na alır (mevcut build'in yerine geçer, önce sorulur), **Ağaçta göster** her adımın pasif yolunu ağaç sayfasında açar.
- Yayınlar **yalnızca linki bilenlere** açıktır: arama motorlarında çıkmaz, bir listede gösterilmez. Notlarına kişisel bilgi yazma.
- **Yayından kaldır**: Plan ekranındaki "Yayınladıkların" listesinden silersin, link çalışmaz olur. Silme anahtarı **bu tarayıcıda** saklanır; tarayıcı verisini silersen ya da başka cihaza geçersen o yayını kaldıramazsın.
- Oyun güncellenirse yayınlanan build'deki kalkmış skill'ler gösterilmez ve bu bir mesajla belirtilir.

## Gem kurulumunu paylaşma

**Kurulum** sayfasındaki **Link kopyala / Kodu kopyala / Kod yükle** düğmeleri aynı şekilde çalışır (`kurulum?k=…`). Linki açınca mevcut kurulumunda skill varsa değişeceği sorulur.

## Oyun güncellenirse eski linkler

Pasif ağaç ya da gem listesi oyun yamasıyla değişirse eski bir link şunlardan birini söyleyebilir:

- Ağaç sürümü farklıysa: link başka bir ağaç sürümüne ait olduğu için yüklenmez (yanlış node'lar göstermemek için).
- Gem listesi değiştiyse: ağaç yüklenir ama skill'ler atlanır ve bu bir mesajla bildirilir.

## Verilerini başka cihaza taşıma

Kayıtlı build'lerin, kurulumların ve Build Planı **tarayıcında** saklanır; yalnızca **Yayınla** dediğin build sunucuya gider. Cihaz değiştirirken ağaç build'lerini ve kurulumlarını **Kodu kopyala** ile alıp yeni cihazda **Kod yükle** ile yükleyebilirsin. Build Planı'nı taşımak için onu **yayınlayıp** linkini yeni cihazda açabilir, **Kendi build'ime kopyala** diyebilirsin.
