---
baslik: Build Planı
ozet: Altı ekranlı sihirbaz: karakter, skill, pasif ağaç yolu, keystone, ekipman ve seviye planı; eşya ve mücevher önerisi.
sira: 7
esdeger: build
---

## Genel bakış

**Build** sayfası, bir karakteri sıfırdan seviye seviye planlamanı sağlar. Sayfa altı ekranlı bir **sihirbazdır**; her ekranda tek bir karar vardır:

1. **Karakter**: sınıf ve ascendancy.
2. **Skill'ler**: skill'ler, rolleri ve support'lar.
3. **Pasif ağaç**: öncelik seç, **Yol çiz**.
4. **Keystone**: isteğe bağlı keystone önerileri.
5. **Ekipman**: isteğe bağlı eşya tercihleri.
6. **Plan**: seviye adımların: pasif ağaç, eşya, mücevher, skill ve notlar.

Üstteki numaralı **adım göstergesi** hangi ekranda olduğunu gösterir; tamamlanan ekranlarda ✓ çıkar ve herhangi birine tıklayarak atlayabilirsin. Altta **← Geri** ve **İleri** düğmeleri vardır; yalnız Karakter ekranında sınıf, Skill'ler ekranında en az bir skill seçilmeden İleri açılmaz (nedeni yanında yazar). Göstergenin altındaki **özet çipleri** (sınıf, ascendancy, skill sayısı, yol durumu) ve sağdaki **Temizle** düğmesi her ekranda durur.

> **Not:** Build'in tarayıcında otomatik saklanır ve sayfaya geri döndüğünde kaldığın ekranda açılır. Build Planı henüz bağlantıyla paylaşılamaz; pasif ağaç ve gem kurulumu paylaşılabilir ([Paylaşma ve içe aktarma](/rehber/paylasma)).

## Hazır bir karakterden başla

Sıfırdan kurmak yerine gerçek bir oyuncunun karakterini alıp üzerinde çalışabilirsin. Karakter ekranındaki kutu:

1. **poe.ninja'da ara** bağlantısı, seçtiğin sınıf, ascendancy ve ana skill ile süzülmüş listeyi yeni sekmede açar.
2. Beğendiğin karakterin sayfasında **Import code for Path of Building** kodunu kopyala.
3. Kodu kutuya yapıştır, **İçe aktar**'a bas. Kendi Path of Building 2 kodun da olur.

Sınıf, ascendancy, seviye, skill ve support'lar, pasif ağaç ve eşyalar gelir; eşyalar Plan > **Eşyalar** sekmesinde "Ticarette ara" bağlantılarıyla görünür. Bilmen gerekenler:

- Exilepedia poe.ninja'dan kendisi veri çekmez; kodu sen kopyalarsın. Kod tarayıcında açılır.
- Kodda pasifleri alma sırası yoktur: seviye adımlarındaki sıra **tahmindir**, son adım karakterin kendisidir.
- İkinci silah setine özel pasifler alınmaz.
- Eşya aramasına eşlenemeyen modlar kartta sayıyla belirtilir.
- İçe aktarmak mevcut build'in yerine geçer (önce sorulur). Eşyalar yayınlanan build'e eklenmez.

## 1. Karakter

![Karakter ekranı: sınıf kartları ve ascendancy seçenekleri](build-karakter.webp)

Oynayacağın sınıfı kartlardan seç. **Ascendancy** için "Otomatik (skill'lerine göre)" seçili kalabilir; "Yol çiz" sonra skill'lerine en uygun ascendancy'yi kendisi seçer. İstersen şimdi elle de seçebilirsin. **Build adı** isteğe bağlıdır.

## 2. Skill'ler

![Skill'ler ekranı: skill kutuları, rol menüsü ve support slotları](build-skill.webp)

Gem Kurulumu'ndakiyle aynı düzenleyicidir ([Gem Kurulumu](/rehber/kurulum)): skill ekle, seviye ve slot ayarla, support tak, hedef seç, **⭐ En iyileri ekle** ile boş slotları doldur. Skill ararken liste süzülür. Karakter ekranında **silah** seçtiysen silah isteyen skill'lerden yalnız o silahla kullanılabilenler görünür; silah istemeyenler (büyüler vb.) sınıfının niteliğine (Str / Dex / Int) göre süzülür. Seçtiğin silahın skill'leri listenin başındadır; trap'ler için **Dagger & Trap**'i seç. Gem olarak kesilemeyen (silah, eşya ya da ascendancy ile gelen) skill'ler gizlidir. **Tüm skilleri göster** kutusuyla hepsi açılır; uymayanın yanında nedeni yazar.

> Sınır: PoE2'de skill gem'ler sınıfa bağlı değildir. Sınıfların nitelikleri elle yazılmıştır, oyun verisinden doğrulanmadı.

### Support kombinasyonları

Bir skill'deki **🎲 Kombinasyonlar** dört set gösterir: **Dengeli**, **Hasar**, **Ailment** ve **Kullanım**. Aynı çıkan setler bir kez gösterilir. **↻ Başkası** o türden farklı support'larla yeni bir set üretir, **Bunu kullan** takılı support'ların yerine seti takar. Sen basmadan hiçbir şey değişmez.

Setler ve **⭐ En iyileri ekle**, başka skill'inde takılı support'ları geri plana alır; Lineage support ikinci bir skill'e hiç önerilmez. Bunlar oyunun önerilerine ve metinlerindeki sözcüklere dayanır, DPS hesabı değildir.

Tek skill ile build yapmak zorunda değilsin. Burada ek olarak her skill'in **rolü** vardır; ilk eklediğin **Ana skill**, sonrakiler **Yan skill** olur (menüden değiştirebilirsin):

- **Ana skill**: pasif ağaç ve eşya önerisinde tam ağırlıkta sayılır.
- **Yan skill**: yarım ağırlıkta sayılır.
- **Hasarsız**: ağaç yolunda ve eşya önerisinde dikkate alınmaz (ör. aura, hareket skill'i).

## 3. Pasif ağaç

![Pasif ağaç ekranı: öncelik kartları ve Yol çiz düğmesi](build-agac.webp)

**Öncelik** kartları pasif ağaç yolunun savunmaya ne kadar ağırlık vereceğini belirler: *Hasar ağırlıklı*, *Dengeli* (önerilen) ya da *Dayanıklı*. **Yol çiz**'e bastığında site skill'lerine göre bir pasif ağaç yolu hesaplar ve bunu altı seviye adımına böler: **Sv 1-10, 11-20, 21-30, 31-50, 51-70, 71-90**. Her adımda o seviyeye kadar harcayacağın pasif puan (seviyeden ve görev ödüllerinden gelen yaklaşık değer) kadar node alınır; ascendancy puanları da hesaba katılır. Bir silaha özel bonuslar (ör. "with Quarterstaves") yalnız skill'lerinden biri o silahı kullanıyorsa alınır; tuzak ve büyüler silah kullanmaz. Aynı şekilde minion isteyen bonuslar minion'un yoksa, "Life harcayan büyü" bonusları da büyülerin Life harcamıyorsa sayılmaz. Ana skill'in kritik vuramıyorsa (Controlled Destruction, Resolute Technique) kritik bonusları alınmaz. Physical hasarını ateşe, soğuğa ya da yıldırıma dönüştüren skill'ler o türle de sayılır.

Sonuç özeti ("6 adım · 113 pasif puan · Infiltrator"), ascendancy uyum puanları ve "Dışlanan" çipleri bu ekranda görünür. Bir adımdaki node'u istemezsen Plan ekranında **✕** ile dışlarsın; yol o node olmadan yeniden çizilir.

> **Sınır:** Yol **tahminidir**. Node'lar skill etiketlerine ve node metinlerine göre puanlanır; hasar hesaplanmaz. Kendi ölçümümüzde (Shadow ile üç tuzak skill'i) planlayıcının yolu Path of Building'in optimumunun kabaca %67-97'sine ulaştı; her build için aynı sonucu vaat etmez.

Yolu yeniden çizmek (ya da keystone / soket eklemek) adım kartlarını yeniden kurar ama **notların, özel adım adların ve elle düzenlediğin adım skill'leri korunur**; eşleşmeyen bir adımın notu başka bir adıma taşınır ve kaybolmaz.

## 4. Keystone

![Keystone ekranı: uyan, duruma bağlı ve çelişen keystone'lar, her birinin maliyeti](build-keystone.webp)

Keystone'lar güçlü ama **çift kenarlı** node'lardır (bir şey verir, bir şeyi kapatır). Bu yüzden yol planlayıcı onları kendiliğinden almaz; sen karar verirsin. Ekran skill'lerine göre üç grupta listeler:

- **Skill'lerine uyanlar**: ör. yalnız ateş hasarı veren bir build için Avatar of Fire.
- **Duruma bağlı**: skill verinden hüküm veremediğimiz keystone'lar (savunma stratejisine bağlı olanlar gibi); metni ve kısa bir not gösterilir.
- **Dikkat: skill'lerinle çelişenler**: ör. kritik hedefin varken Resolute Technique (kritiği kapatır).

Her satırda **ek pasif puan maliyeti** ("33 ek pasif puan · Sv 30'da karşılanır"), **Yola ekle** ve **Ağaçta göster** vardır. Yola ekleyince keystone'a giden yol plana girer; bütçeden o kadar puan düşer ve planın en düşük puanlı node'larından bazıları çıkar. Eklenen keystone'u **Yoldan çıkar** ile (adım kartında ya da çipinde) geri alırsın.

> **Sınır:** Kurallar elle yazılmıştır ve Path of Building ile doğrulanmamıştır; yalnızca ölçülebilen durumlarda "uygun" ya da "çelişir" denir. "Nasıl hesaplanıyor?" kutusunda ayrıntısı yazar.

## 5. Ekipman

![Ekipman ekranı: zırh türü, silah, yan el ve lig](build-ekipman.webp)

Eşya önerisinin hangi koşullarda aranacağını burada seçersin:

- **Zırh türü**: Enerji kalkanı (Int), Evasion (Dex) ya da Zırh (Str). Bazı modlar yalnız belli zırh türüne çıkar.
- **Silah**: varsayılan "Ana skill'e göre": skill'in gem'indeki silah kısıtından seçilir (büyülerde asa). Ana skill bir tuzaksa (ve karakterde silah seçmediysen ya da Dagger & Trap seçtiysen) **Tuzak (Trap)** silahı aranır. İstersen 18 silah türünden birini seçersin.
- **Yan el**: silaha göre otomatik (yay: ok kılıfı, asa ve sceptre: odak, tek elli silahlar: kalkan, çift elli silahlar ve tuzak: yok); ya da elle seçersin.
- **Lig**: Ticaret sitesindeki lig adı (örn. `Conquerors of Wraeclast`). Yeni sezonda burayı güncellemen gerekir.

Bu ekran isteğe bağlıdır; ayarlar tarayıcında saklanır.

## 6. Plan

![Plan ekranı: seviye çipleri ve seçili adımın kartı](build-plan.webp)

Üstteki **zaman çizelgesi**nde her seviye aralığı bir çiptir. Birini seçince altında o adımın kartı açılır; seviye aralığı ve adım adı kutularını değiştirebilir, **+ Adım** ile yeni adım ekleyebilir, **✕** ile silebilirsin. Aralıklar çakışırsa ya da boşluk kalırsa çizelgenin altında uyarı çıkar. Kartın beş alt sekmesi vardır:

### Pasif ağaç

O adımda önceki adıma göre **yeni alınan** node'ların büyük olanları (notable, keystone, mücevher soketi) açıklamalarıyla listelenir: Türkçe satırlar ve "Neden: skill'lerin için hasarını artırır" gibi bir gerekçe. **✕** o node'u dışlar ve yolu yeniden çizer. **Ağaçta göster**, o adıma kadar alınan tüm node'ları pasif ağaç sayfasında açar.

### Eşyalar

![Eşyalar sekmesi: slot kartları, modlar ve Ticarette ara bağlantıları](build-esya.webp)

**Eşya öner**'e basınca adımın seviyesine göre **silah, yan el, kask, gövde, eldiven, bot, kemer, yüzük ve kolye** için skill'lerine en uygun **3 ön ek (prefix) ve 3 son ek (suffix)** modu gösterilir. Her mod için o seviyede çıkabilen en yüksek kademenin aralığı yazılır (ör. `[19-35]`) ve açıklaması Türkçedir.

Her slottaki **Ticarette ara**, resmi ticaret sitesini **yeni sekmede** açar: o slot için önerilen modlardan en az 3 tanesi olan ve gereken seviyesi **adımının seviye aralığında** olan eşyaları arar (örn. Sv 31-50). Site ticaret sitesine kendisi istek atmaz; bağlantı yalnızca bir adrestir.

> **İpucu:** Eşya seviyesi ile gereken seviye her zaman örtüşmez; az sonuç çıkarsa ticaret sitesinde seviye aralığını genişlet. Dirençlerini (75) tamamlamayı unutma: öneri bunu garanti etmez.

### Mücevher

![Mücevher sekmesi: normal ve Time-Lost mücevher modları, soket önerileri](build-mucevher.webp)

Mücevherler pasif ağaçtaki **mücevher soketlerine** takılır (ağaçta toplam 60 soket vardır). Sekme şunları gösterir:

- **Soket alınan adımlar:** "Sv 1-10: – · Sv 51-70: +1" gibi çipler; hangi seviye adımında kaç yeni soket alındığını söyler.
- **Soket önerileri:** Yolunun **en çok kaç ek pasif puan yakınındaki** soketlerin listeleneceğini bir menüyle (1-20, varsayılan 5) seçersin. Her satırda yanındaki notable'ın adı, ek puan maliyeti ve hangi adımdaki node'a bağlandığı yazar. **Yola ekle** soketi ve ona giden yolu plana ekler (hangi adımda alındığı çiplerde görünür), **Yoldan çıkar** geri alır, **Ağaçta göster** yolu ağaçta açar. En çok 8 soket eklenebilir.
- **Mücevher öner:** Ruby (Güç), Emerald (Çeviklik), Sapphire (Zeka), Diamond (her tür) ve yarıçaplı **Time-Lost** mücevherler için skill'lerine göre en iyi **2 ön ek + 2 son ek** (nadir bir mücevherde en çok 4 mod çıkar) ve **Ticarette ara** bağlantısı. Mücevherlerin gereken seviyesi olmadığından aramada seviye aralığı yoktur.
- **Unique mücevherler:** 13 unique mücevher Türkçe açıklamalarıyla listelenir. **Uygun** işareti yalnızca doğrudan ölçebildiğimiz durumda çıkar: ana skill'inin adıyla seçilen **Prism of Belief** (+1 ile +3 skill seviyesi). Diğerlerinin gücü hesaplanmaz.

> **Sınır:** Yol planlayıcı soket almaz, bu yüzden çizilen yolda soket yoktur; soketleri sen eklersin. Soketin çevresindeki node'ların kalitesi ya da yarıçapı puanlanmaz; öneri yalnızca **maliyete** (ek puan) göredir.

### Skill'ler

O adım için ayrı bir skill ve support düzenleyicisi. Yolu çizdiğinde her adıma plandaki skill'lerin gem seviyesi o adımın seviyesine göre kırpılarak kopyalanır. Bu sekmede bir şeyi değiştirirsen adım **"elle düzenlendi"** olur: yolu yeniden çizsen bile bu adımın skill'leri korunur (ama plana sonradan eklediğin skill'leri almaz). **Plan skill'lerine dön** adımı yeniden plandaki skill'lerle doldurur; **Önceki adımın skill'lerini kopyala** önceki adımın skill'lerini getirir.

### Notlar

O adım için serbest not alanı ("neyi neden alıyorsun, ne zaman geçersin").

### DPS tahmini

Adım kartının altındaki **DPS tahmini**, o adımın seviyesindeki karakteri [Path of Building](https://github.com/PathOfBuildingCommunity/PathOfBuilding-PoE2) motoruyla hesaplar: pasif yolun, skill'lerin, support'ların ve bir **eşya varsayımı**. Eşya varsayımı: o seviyede sitenin önerdiği modların hepsi silah, zırh ve takılarında var, orta değerlerle; mücevher yok. Gerçek eşyaların daha zayıfsa sayı da daha düşük olur.

- Skill'ler **ayrı ayrı** gösterilir, toplanmaz. Tuzak gibi bazı skill'lerde PoB saniyelik değer vermez; **vuruş başına ortalama hasar** yazar.
- **Düşman donmuş ve yanıyor** kutusu o durumlara bağlı bonusları açar.
- PoB her etkiyi (ör. bazı ascendancy node'larını) hesaplamaz ve sayı oyunda doğrulanmadı: build'leri birbiriyle kıyaslamak için kullan.
- Düğme görünmüyorsa hesap motoru o an kapalıdır.

### Yayınla ve paylaş

Plan ekranının en altındaki **Yayınla ve link al** build'ini herkesin açabileceği kısa bir linke çevirir. Ayrıntı: [Paylaşma ve içe aktarma](/rehber/paylasma).

## Temizle

Sağ üstteki **Temizle** düğmesi onay sorar; onaylarsan sınıf, ascendancy, skill'ler, adımlar, pasif ağaç yolu, keystone ve soket seçimleri ve açık eşya önerileri tek seferde silinir ve sihirbaz ilk ekrana döner. **Geri alınamaz.** Ekipman ayarların (silah, lig…) ve pasif ağaç sayfasındaki kendi ağacın silinmez.

> **İpucu:** Hangi ekranda ne yapacağını unutursan göstergedeki numaralara tıklayıp başa dönebilirsin; hiçbir ekran seni kilitlemez.
