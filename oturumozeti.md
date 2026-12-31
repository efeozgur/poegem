# Exilepedia (eski adı PoeGems) oturum özeti (güncelleme: 31 Aralık 2026)

## Nerede kaldık (31 Aralık 2026): canlı 1.69, `sirali-adimlar` dalında 1.70 + 1.71 + 1.72 bekliyor

**Öteki bilgisayarda başlarken:** `git fetch`, `git switch sirali-adimlar`, `git pull --ff-only`. Yeni işler `main`'de DEĞİL, bu dalda. Canlı site 1.69 (main `eef6cdb`).

**Dalda duran, canlıya gönderilmemiş işler (yayın onayı YOK):**
- **1.70:** "Bunu oyna"dan sonraki adımlar (skill'ler, ağaç yolu, eşyada ne aranacağı; `simple.py`, `web/home.js`).
- **1.71:** Silah DPS hesaplayıcı + skill/support seçimi (`/hesaplayici`, `weapongems.py`, `web/weapondps.js`, `web/calculator.js`).
- **1.72:** Deneme Alanı (`/deneme`, `lab.py`, `web/lab.js`): tek şeyi değiştir, hasarın ne kadar ve neden değiştiğini gör. Kullanıcı henüz "olmuş" demedi.
- "Şu an bakamadık" hatası (`simple.py`'de iki `worth`) düzeltildi, testi var; canlıda bu hata hiç olmadı.
- Son kontrol: 737 Python ve 152 JS testi geçti, çeviri ve rehber denetimi hatasız. Hasar sayıları oyunda denenmedi.

**Şu an konuşulan: sitenin yol haritası. KOD YAZMA, kullanıcı "başla" demeden hiçbir şeye başlama.**
- Çıkış: kullanıcı goffmeta.com'u çok beğendi (derli toplu, amacı belli: Veritabanı, Buildler, Crafting, Campaign, Endgame, Rehberler; build maliyeti gösteriyor). Bizim siteye "en baştan bir el değmesi lazım" dedi.
- **Netleşen tek karar:** site herkes için, GoffMeta gibi derli toplu olacak.
- **Önerildi, cevap gelmedi:** bizi ayıran şey "Path of Exile 2'yi deneyerek öğrendiğin yer" olsun.
- **Önerilen bölümler (onaysız):** Veritabanı, Crafting, Build'ler, Dene, Rehberler; Campaign ve Endgame sonraya. Sıra: yeni görünüm + menü + Veritabanı, sonra Crafting, sonra Build'ler.
- Eşya sayfası fikri (onaysız): her eşyaya ayrı sayfa; solda eşya kartı, sağda gelebilecek satırlar, essence'lar, unique'ler. Verinin çoğu `data/catalog.json`, `items.json`, `craft.json`'da var; nerede düştüğü yok.
- Engeller: fiyat verisi yok (poe.ninja yasak, izinli kaynak araştırılmadı); build yazıları oyunda birinin denemesini ister. GoffMeta'nın düzen fikri alınabilir, tasarımı ve yazıları kopyalanmaz.
- Kullanıcı yanlış yönlendirmelerden yoruldu, güveni azaldı: kısa ve sade yaz, her seferinde tek soru sor, bilmediğine "bilmiyorum" de, tek sayfa yapıp göster.

**Bu bilgisayarda kalanlar (git'te yok):** `data/` klasörü, özellikle yeni skill videoları (`data/videos/net-*`, yaklaşık 170 MB, 1.70 için). Öteki bilgisayarda yoksa ana sayfa eski videoları gösterir; canlıya göndermek için videoların olduğu bilgisayar gerekir.

## Nerede kaldık (24 Aralık, akşam, ev): sürüm 1.51, site geneli arama

Ana sayfa araması artık her şeyi arıyor (`sitesearch.py`, `/api/search`, `web/sitesearch.js`; ayrıntı `web/CLAUDE.md` Site search maddesi); tırnak içi aynen aranır. Taban eşyada "Ticarette ara" yalnız Normal (beyaz) eşyaları arıyor.

- Ev bilgisayarında pull yapılmadan çalışılmıştı; işyeri işlerinin üstüne elle birleştirildi. **İşe başlarken önce `git pull`.**
- Hasar Laboratuvarı yalnız evde, `yedek-ev-24aralik` yerel dalında (ve `git stash`) duruyor; çalışma ağacında ve yayında yok.
- İngilizce ana sayfada "Gem'leri gez" ve "Skill planla" düğmeleri hâlâ Türkçe (eski kusur, dokunulmadı).

## Nerede kaldık (24 Aralık): sürüm 1.50 CANLIDA, oyun 1.0.1; her şey commit'li ve gönderilmiş
Canlıdaki sürüm **1.50** (altbilgide "Oyun sürümü 1.0.1"). Son commit'ler: `c117b64` (sürüm arşivi), `5677caf` (Eşya karşılaştır), `b942b49` (yeni menü). Çalışma ağacı temizdi, bekleyen yerel iş yok. Yerel sunucu `python -I server.py --no-browser` ile 8765'te açıktı; `index.html` şablonu açılışta okunduğu için menü/şablon değişince sunucuyu yeniden başlat.

**24 Aralık'ta yapılanlar (sırayla):**
- **Oyun 1.0.1 yaması:** PoB commit'i `b1c563eee0`, ağaç commit'i `1a72b08b75`; `Scopes.get` PoB'da eksik stat dosyasında (detonate.lua) çökmüyor, uyarı yazıp devam ediyor. `tools/patchdiff.py` farkı üretir (gem, pasif düğüm, eşya; buff/nerf yönü temkinli, emin değilse mavi "DEĞİŞTİ"). **Yenilikler sayfası** (`/yenilikler`, `/en/news`, `web/news.js`): yeni/değişen gem'ler (▶ video rozeti), pasif ağaç, eşyalar; arama; düğüme tıklayınca ağaçta seçer (`?n=`); Önce/Şimdi; **sürüm sürüm arşiv** (`data/changes/<sürüm>.json`, **git'te tutulur**, sürüm seçici `?v=`, `/api/patch?v=`). Ana sayfada "Yeni sürümde neler değişti?" kartı.
- **Elle güncelleme denetimi:** `Guncelle.bat` → `tools/guncelleme_kontrol.py` (pinli commit'leri HEAD ile karşılaştırır, her adımda onay ister, komutları yazar ama çalıştırmaz). Yeni oyun sürümünde bunu çalıştır; arşiv kendiliğinden büyür, canlıya `--deploy-only`.
- **Eşya karşılaştır** (`web/compare.js`, `web/compare-page.js`) düzeltildi ve yeniden tasarlandı: (1) "reduced/less/slower" ve maliyet/gereksinim/alınan hasar satırlarının yönü doğru (anahtar birleşir, değer eksi alınır); (2) silah hükmü **kritik dahil DPS** (`cdps` = DPS × (1 + kritik şansı × kritik hasar bonusu), taban bonus %100, `+N% to Critical Damage Bonus` eklenir, `increased` çarpar); (3) **silah dışı eşyada hüküm yok**; (4) arayüz "karşı karşıya" (G): iki yarı + VS, satırlarda iyi taraf yeşil, kötü kırmızı, eşitse gri; CSS `.cm-duel/.cm-d-*`. Testler `tests/compare.test.js` (86 JS testi geçiyor).
- **Üst menü** 14 bağlantıdan 4 gruba indi (Gemler / Build / Eşyalar / Bilgi, Yenilikler ilk kez menüde): `web/index.html` `.dd/.menu`, `app.js` `closeMenus()` ve `showView` grup vurgusu, CSS "Üst menü" bloğu (860 px altı ☰ akordeon). Eski dar-ekran `nav` kuralları kaldırıldı. Rehberin "Üst menü" bölümü iki dilde güncel.
- **Oyun ayarları** (kullanıcının laptop'u, repo dışı): `poe2_production_Config.ini` yedeği alındı, yalnız parçacık/arka plan FPS ve Windows GPU tercihi değişti; kalite ayarlarına dokunulmadı.

**Açık noktalar:**
- **Sürüm notu eklenmedi:** Karşılaştır yenilemesi ve yeni menü 1.50'de yok; "1.51 olarak ekleyeyim mi" diye soruldu, cevap gelmedi (kural: yalnız büyük işte ve onayla).
- Yama notlarındaki **Toxic Residue** ve **Scattered Fragments** support'ları PoB'da henüz yok; `pending` olarak uyarı çıkıyor, PoB güncellenince bir sonraki güncellemede gelir.
- Karşılaştır'da **toplam direnç satırı ile tek tek direnç satırları birlikte** görünüyor (çift sayım gibi duruyor); kullanıcı istemediği için dokunulmadı. Türkçe sitede mod adları `+%# Fire Resistance` gibi çeviri kalıbıyla görünüyor (mevcut çeviri sistemi).
- Kritik hasar tabanı %100 birden çok kaynakta var ama oyunda doğrulanmadı; "Gain as Extra" silah satırına dahil mi bilinmediği için eklenmedi.
- Yeni menü telefon görünümü yalnız masaüstü tarayıcıda iframe ile denendi, gerçek telefonda bakılmadı.
- Buff/nerf yönü sezgisel; belirsizler mavi kalır. Oyun metni İngilizce olduğu için Yenilikler aramasında Türkçe sorgu node satırlarını bulmaz.
- Önizleme dosyaları yalnız geçici klasördeydi (repo'da yok); beğenilmeyen yönler (A, B, C, D, E, F) uygulanmadı.

**Teknik tuzaklar (bu oturumda yine yaşandı):** Bash heredoc'ları ters eğik çizgiyi yer (`\b` → backspace, `\'` kaybolur): regex ve kaçışlı dize için Edit aracı ya da tek tırnaklı betik dosyası kullan, sonra `node --check` ve `grep -c $'\x08'` ile bak. Çalışma ağacı dosyaları CRLF; `en.json`'a anahtarı metin olarak ekle, `json.dumps` ile yeniden yazma. Önizleme sayfalarında sitenin `#hero`, `.half`, `.vs` gibi genel sınıf/kimlikleri stili bozar (ad çakışması). Canlı kontrol için `curl --compressed` kullan (gzip).

**Eski bölümlerle ilgili not:** Aşağıdaki "Hasar Laboratuvarı" notları tarihçedir; o dosyalar (`lab.py`, `web/lab.js`) artık çalışma ağacında yok ve git'te hiç yoktu.

## Nerede kaldık (23 Aralık): Tetikleme sayfası CANLIDA (1.49)

`/tetikleme` (`/en/triggers`): kendiliğinden çalışan skill, eşya ve düğümler, ne zaman çalıştığına göre gruplu. Pencereler üst üste açılır ve sürüklenir, etiketler aynı etiketlileri listeler, tür rozeti, seviye, "Veren" satırı, eşyalarda "Ticarette ara". Ayrıntı `web/CLAUDE.md` Triggers maddesinde.

**Açık:** 20 verilen skill'in neyin verdiği bilinmiyor (ör. Cast on Melee Kill, Curse on Block, Impaling Blade, Voltaic Barrier); istenirse topluluk wiki'sinden tek tek bakılıp `triggers.py` `KNOWN_SOURCES`'a eklenir. Smash to Smithereens kaydı wiki'den, oyunda doğrulanmadı.

**Dikkat:** Hasar Laboratuvarı hâlâ yayında DEĞİL ve commit edilmedi (yerel sürüm notunda artık 1.50). `server.py`, `web/*` vb. dosyalarda Laboratuvar satırları yalnız yerelde duruyor: commit ederken `git add` ile bütün dosyayı ekleme, yalnız ilgili satırları hazırla.

## Hesaplama sayfası (22 Aralık akşam): önizleme aşaması

Kullanıcı ONAYLADI: ayrı bir Hesaplama sayfası; hasar (damage order), silah DPS ve savunma araçları; değerleri kullanıcı elle yazar (PoB kodu gerekmez), sonuç anında değişir, adımlar açıkta. Örnek: rankedboost.com/path-of-exile-2/calculator/ (yazı/tablo kopyalanmaz).

Sıradaki iş: `Desktop\POE\hesaplama-onizleme.html` (çalışan hesaplar, sitenin .pl stili, sekme/gizli bölüm yok), onaydan sonra uygulama. `savunma-onizleme.html` yanlış anlamaydı.

Formüller (PoB kaynağından bakıldı): zırh azaltması A/(A+10*vuruş), en çok %90; penetration direnci 0 altına indirmez, exposure indirebilir. Chaos ve Energy Shield ilişkisi (CalcDefence chaosESMultiplier) henüz doğrulanmadı.

## Nerede kaldık (22 Aralık): Hasar Laboratuvarı, YAYINDA DEĞİL, kullanıcı memnun değil
`/laboratuvar` (yerelde 1.50) yalnız yerelde; commit edilmedi (`git status`: `lab.py`, `web/lab.js`, testler, rehber, `tools/audit_lab.py` vb.). Canlıya gönderme, `data/gems.json` değiştiği için `--deploy-only` ister.

**Kullanıcının asıl isteği:** "çılgın (çok yüksek hasarlı) build'ler yapmama yardım et" ve bunu siteye ekle. Sınıf + ascendancy + seviyeye göre yalnız uygun şeyler, eşyalar ticarette aranabilsin, hata olmasın. Son tepki: yapılan sayfayı hiç anlamadı, çok kızgın ("olmuyor") ve "benim anlattığımı sen anlamıyorsun" dedi.

**Önerildi, CEVAP YOK (onaylanmadı):** yalnız sınıf + skill seçilsin, site hazır build versin (silah, kolye, support'lar, 2-3 cümle nasıl oynanır, her parçada tek cümle neden + "Ticarette ara"); kutu/grafik/çarpan ekrandan kalksın. Önce kullanıcıya ne istediğini kendi örneğiyle sordur / küçük bir önizleme göster, onaysız yeniden yazma.

**Hesap tarafı (yapıldı):** hasar türüne göre yeniden yazıldı, her zaman işleyen / şart isteyen support ayrımı, tuzaklarda yalnız Trap silahı; `tools/audit_lab.py` ile PoB karşılaştırması (ayrıntı `web/CLAUDE.md` Damage Lab maddesi). Ayrıca İngilizce ana sayfada Türkçe kalmış yazılar var (canlıda da; dokunulmadı).

## Nerede kaldık (21 Aralık)
Canlıdaki sürüm **1.48** (kod ve sunucu güncel). Bekleyen iş yok. 1.48: pasif ağaçta sonuç listeli arama (`/agac` ve `/build` haritası, Türkçe sitede Türkçe de aranır; `web/treesearch.js`) ve Workshop'ta karakter seviyesi kaydırıcısı + sınıf niteliğine uymayan kalkan/zırh süzgeci. Aşağıdaki "Açık noktalar"dan kalkan/seviye/nitelik ve canlı, İngilizce, telefon genişliği kontrolü kapandı (telefon yalnız yerelde 375 px çerçeveyle, gerçek cihazda değil).

**21 Aralık'ta (ev) canlıya alınanlar (hepsi Workshop):**
- **1.44-1.44.1:** "Fikir nereden başlasın?" (Karışık | Skill'den | Unique eşyadan, `poegems.workshopstart`); `workshop.items(uniques, art, gems)` artık `grants` (gem id) ve `evidence` (durum -> dayanak satırı) üretir. Silah uyumu: silahsız ana skill'in yanına silah isteyen partner girmez (`partners`); sınıfın tipik silahı `TYPICAL` (poe2db sınıf sayfalarındaki "Weapon:" alanı: Ranger Bow, Duelist Sword, Shadow Dagger, Warrior Mace, Huntress Spear, Mercenary Crossbow, Monk Quarterstaff; Witch/Sorceress/Druid'de alan tema yazıyor, tercih yok) skill'leri sıralar (`usual`, fikirlerin %15'i yok sayar) ve silah yuvasındaki eşyayı süzer (`classItem`/`KINDS`). PoE2'de sınıflar silaha kilitli DEĞİL; bu ağırlık, yasak değil.
- **1.45:** favoriler (`localStorage['poegems.workshopfavs']`, en çok 30, yalnız id/ad; kalkan veri "eski veri"), eşyanın "Özel gücü", "Neden" çizgisi dayanak satırını alıntılar, yalnız şans/birikim artıran satırda ve fikirde yaratan skill yoksa uyarı (`SOFT`), skill'i eşya veriyorsa 🎁 notu.
- **1.46:** orta bağ (`medium()`: eşya satırı skill'in konusunu sayıyla artırıyorsa; güçlü > orta > zayıf), skill kartında "Özel yanı" (`data.acts`), açıklamalar açıkta.
- **1.47:** Workshop **Skill planı tarzında** baştan: `hero()` (`.pl-hero`, `.pl-medal`, büyük harfli skill adı, düz cümle, Başka fikir ver + Favoriye ekle), `.ws-two` iki sütun: solda `skillPanel()` (`.pl-card` çerçevesi, hazırlık skill'i "Önce" satırı, `.pl-chain` zincirinde ana skill + support yuvaları nitelik halkalı, skill açıklaması, Özel yanı, her support'un ikonlu açıklaması), sağda `itemPanel()` (büyük resim, fikri kuran satır altın blokta) ve `ascPanel()`. `main:has(#workshop:not([hidden]))` site kabını 1240 px'e açar. "Kazan" adımı ve döngü satırı gösterilmez (`stepsFor` yalnız `prep` döner). Rehber (TR+EN) ve sürüm notları 1.44-1.47 yazıldı; ayrıntı `web/CLAUDE.md` Workshop maddesinde.

**Kullanıcının tasarım kuralları (çok tur sonra netleşti):** sekme yok, gizli bölüm yok, zaman çizgisi/numaralı adım yok, sitenin kendi stili (`.pl-*`) dışında kutu yok, ekranı daraltma (geniş kullan), açıklamalar açıkta (özellikle eşyanın özel gücü ve support açıklamaları, support ikonları dahil). Kısa ve sade Türkçe anlat; uzun teknik açıklama "karışık" bulunuyor. Her UI değişikliğinde önce önizleme (`Desktop\POE\workshop-onizleme-N.html`; ekran görüntüsü için geçici `python -m http.server` ile sun, sayfa gerçek `/style.css`'i bağlar), onay, sonra uygulama; "tamam" = commit + push + canlı.

**Açık noktalar (istenmedi):** kalkanlar sınıfa/niteliğe göre süzülmüyor (Shadow'a Tower Shield çıkabilir); seviye ve nitelik süzgeci yok; orta bağ yalnız metin eşleşmesi (gevşek eşleşme olabilir, `MODIFIER` kuralında düzelt); skill-önce modda fikir havuzu önce ascendancy'nin verdiği skill'lerle başlıyor; canlı sitede, telefon genişliğinde ve İngilizce sürümde gözle bakılmadı; `web/en.json`'da kullanılmayan eski Workshop anahtarları var (zararsız).

**Çalışma dersleri:** bash heredoc içinde Python yazarken `'` kaybolur ve `_('...'...')` sözdizimini bozar: JS'e apostrof içeren metni Edit aracıyla yaz. Tarayıcı aracı kullanıcının gerçek Chrome'unu sürer: `127.0.0.1:8765` localStorage'ını (sınıf, dil, favori) değiştirir; test sonrası temizle. Port 8765 `server.py`'de sabit; eski bir sunucu açıksa yenisi başlamaz. `workshop.py` değişince yerel sunucuyu yeniden başlat. Canlıya yalnız kod gidince `ssh -i ~/.ssh/poegems root@45.94.169.47 poegems-guncelle` yeter (bu bilgisayarda anahtar `~/.ssh/poegems`); `data/` gönderilmedi.

**PoB 0.27.0 notları:** `tools/build_pob.py` artık `const x = ...`, `(ifade)?.:f()` ve `a *= b`, `a /= b` yazımlarını da standart Lua'ya çeviriyor (derleme denetimi 1281 dosyada geçiyor). PoB 0.27.0 görev ödüllerini Config'ten **pasif ağaca** taşıdı (upstream, eski kodlar dönüştürülmüyor): eski PoB'dan alınmış kodlarda can biraz düşük görünür; sürüm notunda yazıyor. Hasar motoru canlıda yeni sürümle doğrulandı. GitHub API kimliksiz **saatte 60 istek** sınırı var: `update_data.py` bir güncellemede birkaç istek yapar, ama aynı saatte üst üste denemeler sınırı doldurur (403 "rate limit"; saat dolunca sıfırlanır, hiçbir şey bozulmaz, yedekten geri yükler).

**Bu bilgisayarda (ev):** `data/videos/` (234 MB, 196 video) indirildi; sunucuda zaten vardı, canlıya tekrar gönderilmez. `data/` git-ignored: işyerinde `git pull` yetmez, `Baslat.bat` eksik dosyaları üretir; `data/ai_translations.json` git ile gelir. `tools/build_videos.py` ~230 MB indirir, işyerinde yalnız gerekirse çalıştır (önce sor).

**Doctor temizliği (bu oturum):** kök `CLAUDE.md` 38.7k -> 15.2k karaktere indi; özellik notları `web/CLAUDE.md` ve `tools/CLAUDE.md` dosyalarına taşındı (değişiklik öncesi ilgilisini oku).

**Oyun yardımı (kullanıcının karakteri):** Shadow · Infiltrator, seviye 68, tuzak build. Dart Traps (Infiltrator skill'i) tuzaklar patlayınca **otomatik** tetiklenir; Shrapnel/Freezing/Concussive'i elle atar, düşman yaklaşınca patlar. Önerilen sıra Shrapnel -> Freezing -> Concussive (Impale -> buz parçaları -> donmuşu patlat). Takılı: Freezing = Freeze, Cold Attunement, Elemental Armament II, Ice Bite II; Shrapnel = Find Weakness, Armour Explosion, Bounty (Armour Explosion çıkıp Cooldown Recovery/Magnified Area önerildi); Concussive = Magnified Area II, Rearm II (+ Cooldown Recovery, Stun I); Dart = Deep Freeze, Ricochet, Living Lightning (4. slot: Elemental Armament I). Eldiven Grip of Winter (corrupted, Freeze Buildup %48) şimdilik tutulabilir, savunması zayıf.

**Kurallar (kullanıcıdan):** kısa ve sade Türkçe yaz; "tamam" denince sormadan commit + push + canlı; büyük indirme/silme gibi işleri önce sor (234 MB video indirmesi sorulmadı, kullanıcı hoşlanmadı); poe.ninja ve pobb.in'den veri ÇEKİLMEZ; `deepseek.key` ve `.env` commit edilmez; sunucu başka siteleri de barındırır, onlara dokunma.

**Canlıya alma:** `POEGEMS_DEPLOY=root@45.94.169.47 POEGEMS_SSH_KEY=~/.ssh/poegems_ed25519 python -I tools/update_data.py --deploy-only` (veri + `poegems-guncelle` + PoB yenileme + `poegems-dps` yeniden başlatma); yalnız kod için `ssh -i ~/.ssh/poegems_ed25519 root@45.94.169.47 poegems-guncelle` (çıktı sonu `active`).

## Eski notlar (18 Aralık, sürüm 1.35)

Canlıdaki sürüm **1.35** (ev oturumu): gem'in **sınıfa uygunluğu** (gem kartında "Sınıflara uyum", Gemler'de 4. filtre "Sınıfıma uygun"; `web/classfit.js`, `tests/classfit.test.js`) ve ana sayfa yenilemesinin sürüm notu. Ev bilgisayarında SSH anahtarı `~/.ssh/poegems_ed25519`.

**Çalışma kuralları (kullanıcıdan):** her UI değişikliği için önce HTML önizleme (`Desktop\POE\*-onizleme.html`, silinebilir), onay, sonra uygulama; commit/push/deploy ayrı onayla; **sürüm notu yalnız büyük değişikliklerde ve önce sorarak** (küçük işlerde sürüm/rehber güncellenmez, hafızada kayıtlı); poe.ninja'dan veri ÇEKİLMEZ, yalnız link.

**Bu oturumda yapılanlar**
- **/sinerji (1.33):** vitrin başlık, "ne yapmak istiyorsun?" kartları, sade sekmeler (varsayılan Gem'in eşleri; adreste `v` yalnız `ag` dışında yazılır), "Ne görüyorum?" satırları, kapalı gelen bilgi paneli, kombo adım şeridi + sonuç cümlesi. Veri katmanı ve adres anahtarları aynı. CSS `.sy-*`.
- **/gemler (1.34):** vitrin başlık, `#searchbox` Gemler'de `#gm-search` içine taşınır (`showView`), üç numaralı filtre kartı + "Daha fazla filtre", etkin filtre pill çubuğu (`activeFilters/paintActive/clearFilters`), "Buradan başla" şeridi (`paintStart`), kutucukta Skill/Support + tier rozeti, telefonda "Filtreler (n)" düğmesi. CSS `.gm-*`.
- **Ana sayfa (commit d33ebb4):** hedef cümleli başlık + gem madalyonları + 3 hızlı düğme, "Yeni misin?" şeridi (`poegems.newhere`), 8 araç kartı (Keşfet / Build'ini kur), sınıf kartlarında ana nitelik çizgisi (`CLASS_ATTR`, değerler GGG ağaç dışa aktarımındaki `base_str/dex/int`'ten) ve "Build'leri ara →", Yenilikler kutusu (`/api/rehber` artık `recent` döner) ve popüler skill'ler. CSS `.hm-*`, JS `paintHome()`. Geri dönüş etiketi: `onceki-anasayfa` (yerel).
- Test betikleri (scratchpad, repoda değil): sinerji 36/36, gemler 37/37, ana sayfa 27/27; node testleri 37/37; `check_i18n` 0 hata.

Ev oturumunda yapılanlar (hepsi canlıda):
- **1.22** `/sinerji` yeniden: Harita, Gem ağı, Kombo, Isı haritası.
- **1.23-1.24** `/build` baştan: yalnız PoB2 kodu yapıştırıp hazır build inceleme (build kurma ve paylaşma kalktı; eski `/b/<id>` okunur ve silinir). DPS PoB motorundan, gerçek bir PoB dışa aktarımıyla aynı değerler. poe.ninja tarzı ekipman paneli.
- **1.25-1.27** küçük pasif ağaç, seviyeye göre ekipman ve takma sırası, kurallı "Bu build nasıl çalışıyor" kartı (yapay zeka yok).
- **1.28-1.29** skill ve support'lar seviye kaydırıcısına uyar, seviyene uygun support önerisi; ticaret aramaları Instant Buyout.
- **1.30-1.30.1** build kaydetme (yalnız tarayıcıda, en çok 30) ve "Build'lerim" düğmesi.

İşyeri oturumunda yapılanlar (hepsi canlıda):
- **1.21** (17 Aralık): ters sinerji uyarıları (`synergy.py` `blocks/critUse/trigger`, `web/antisyn.js`), Spirit havuzu/verimlilik kutusu, sinerji grafiği.
- **1.31** `/build` kod ekranında **poe.ninja'da resimli ayrıntılı arama**: `web/ninja.js` (filtre -> poe.ninja adresi, `tests/ninja.test.js`), arayüz `build.js` `ninjaRow()` (sınıf portreleri, gem/pasif/eşya ikonları, 4 sekme, sabit seçim çubuğu, CSS `.nj-`). poe.ninja'dan veri ÇEKİLMEZ. Doğrulanmış parametreler: `class, name, skills, traits, keypassives, anointed, items, squireitems, weaponmode, linkedgems-<skill>, itembasetypes-<slot>, itemmods-<slot>, min-level, max-level, min-life, min-energyshield, min-ehp`. Doğrulanmadı (tahmin): `max-life, max-energyshield, max-ehp, min-dps, max-dps`, bir linkedgems'te birden çok gem. Silah/eşya adları poe.ninja Items listesinden doğrulandı (Quiver yalnız `Magic Quiver`; Axe/Flail/Claw yok).
- **1.31.1** `/build` pasif ağaç haritası (`web/minitree.js`): gerçek node simgeleri (ağaç sprite'ı), Ctrl'siz imlece doğru tekerlek yakınlaştırma, büyük ekran (⛶; tam ekran, yedek `.mt.big`), ascendancy penceresi aç/kapat (`poegems.mtasc`).

**Bilinen:** `e2e.mjs`, `syn2.mjs`, `lang2.mjs` (scratchpad, repo dışı) eski `/build` sihirbazı ve eski `/sinerji` için yazılmıştı, güncelliğini yitirdi (değişikliklerimden önce de kırıktı). Squire parametresi ve diğer slot taban/mod adları yalnız `Weapon` ile doğrulandı. Bekleyen fikirler: nginx `limit_req` `/api/build` için; Search Console'a sitemap'i yeniden gönder.

**Kurallar:** "tamam" denince sormadan commit + push + canlı. Her kullanıcıya görünen metin `_()` + `web/en.json` + iki dilli rehber ve sürüm notu (`check_i18n.py`, `check_guide.py`). poe.ninja ve pobb.in'den hiçbir şey çekilmez.

**İşyerinde:** `git pull`, sonra `Baslat.bat` (eksik `data/` dosyalarını üretir; eşya resimleri için `tools/build_item_art.py` dahil). DPS için aşağıdaki "İşyerinde yerel kurulum".

**Canlıya alma (yalnız kod):** `ssh -i <anahtar> root@<ip> 'poegems-guncelle'`; `tools/dps_engine.py` değiştiyse ayrıca `systemctl restart poegems-dps`. Eşya resmi/veri değiştiyse yalnız ilgili dosyaları gönder; bilgisayardaki `data/` sunucudakinden eski olabileceği için tüm veriyi basma.

**Sıradaki olası işler (istenmedi):** özet kartında hasar türü sinerji bağlantıları; seviye aşamalı build'i gerçek bir rehber koduyla denemek (yalnız sahte kodla denendi); Search Console'da sitemap yeniden gönderme. Varsayım: skill açılma seviyesi ("~" ile gösterilen) oyunda doğrulanmadı.

## Eski notlar: 1.20 oturumu (17 Aralık)
Sürüm **1.20**. 17 Aralık'ta tek oturumda 1.17-1.20 yapıldı, commit + push + canlıya alma bu oturumun sonunda yapıldı (canlı doğrulama sonucu en alttaki "Canlıya alma" notunda). **Yeni özellikler:**
- **1.17 Build yayınlama:** Plan ekranında "Yayınla ve link al", `/b/<id>` (anonim, silme anahtarı tarayıcıda, noindex). `buildstore.py` (sqlite, `POEGEMS_BUILDS`), `web/shared.js`.
- **1.18 Sinerji sayfası:** solda skill+support listesi, sağda ortaklar; support kartında da "Birlikte iyi çalışır". `synergy.py` support'ları da çözümler.
- **1.19 Instilling hesaplayıcı:** `/instill`, `tools/build_anoints.py` -> `data/anoints.json` (959 tarif), `web/instill.js`, `tests/instill.test.js`.
- **1.20 Bütün site İngilizce:** TR | EN düğmesi, İngilizce site `/en/...`, `i18n.py`, `web/i18n.js`, `web/en.json` (~830 çeviri), `guide/en/` (rehber), `tools/check_i18n.py`. Oyun metni dili artık yalnızca üstteki seçime bağlı (ayrı anahtar ve eski `poegems.lang` kaldırıldı).
**Kurallar (CLAUDE.md):** her yeni kullanıcıya görünen metin `_()` + `web/en.json` + iki dilli rehber/sürüm notu; `check_i18n.py` ve `check_guide.py` deploy'da çalışır.

İlk iş (kullanıcıda bekleyen kontrol): canlıda https://exilepedia.com/build → bir build yap → Yol çiz → Plan → DPS tahmini; Path of Building 2 ile karşılaştır (1.16'dan kalma). Yeni: `/en/` sayfalarını gözle gözden geçir (çeviriyi ben yazdım), rehber ekran görüntüleri İngilizce değil (Türkçe arayüzlü), bazı sabit cümlelerde "1 skills" gibi tekil/çoğul kusurları var.

Sıradaki olası işler (hiçbirine onay verilmedi):
- DPS eşya varsayımı **iyimser** (her eşyada istenen 4-6 modun hepsi, en üst kademenin ortası): daha gerçekçi bir varsayım (bir-iki kademe altı) önerildi.
- Yol planlayıcı karşılanmayan şartları hâlâ kısmen puanlıyor: ör. "Hide of the Bear" (yalnız shapeshift'te) Witch yoluna giriyor. Silah, minion, Life maliyeti ve kritik şartları düzeltildi (1.15.1, 1.15.4).

## 17 Aralık'ta yapılanlar (hepsi CANLIDA)
- 1.15.1 silahı kullanılmayan pasifler alınmıyor; 1.15.2 ekipmana Tuzak (Trap) silahı; 1.15.3 ilk skill Ana, sonrakiler Yan; 1.15.4 dönüştürülen hasar (Concussive Trap), minion / Life maliyeti şartları, kritik vuramayan skill (Controlled Destruction).
- **1.16 DPS tahmini:** Path of Building motoru ayrı süreçte (`tools/dps_engine.py` + `lupa`), PoB kodu `tools/build_pob.py` ile `data/pob/` altına iner (git'te yok). Ayrıntı CLAUDE.md "DPS estimate". On sınıfta da hesaplıyor; saldırı skill'leri silahsız 0 verir; tuzaklarda PoB vuruş başına hasar gösterir; minion sayıları incelenmedi.
- Sunucuda yeni servis **`poegems-dps`** (tanımı `deploy/poegems-dps.service`): `/opt/poegems-dps/venv` (lupa 2.8), soket `/run/poegems-dps/dps.sock`, site servisine `/etc/systemd/system/poegems.service.d/dps.conf` ile verildi. Bellek ~450 MB (yerel denemede 850 MB'a kadar çıktı), hesap ~1,4 sn, 300 hesapta kendini yeniler. Geri alma: `systemctl disable --now poegems-dps` (site DPS düğmesiz çalışır). Günlük: `journalctl -u poegems-dps`.
- `poegems-guncelle` yalnız site servisini yeniden başlatır: `dps_engine.py` ya da veri (`data/*.json`) değişince ayrıca `systemctl restart poegems-dps`. `update_data.py --deploy-only` bunu kendisi yapar.

## 17 Aralık, sonra: build yayınlama (sürüm 1.17)
Plan ekranında **Yayınla ve link al**: `buildstore.py` (sqlite), `/api/build`, `/b/<id>`, `web/shared.js`. Yerelde 18 kontrollük tarayıcı testi geçti (yayın, XSS, kopyala, sil). **Canlıya almadan önce:** `deploy/poegems-builds.conf`'u sunucuya `builds.conf` drop-in'i olarak koy (StateDirectory), nginx'e `limit_req` + `client_max_body_size` ekle, `daemon-reload`, `poegems-guncelle`; sonra canlıda uçtan uca dene. Hesap, herkese açık liste ve şikâyet ucu yapılmadı.

## 17 Aralık, sonra: Instilling hesaplayıcı (sürüm 1.19)
`/instill`: `tools/build_anoints.py` -> `data/anoints.json` (959 tarif), `web/instill.js`, `tests/instill.test.js` (14 test, `node --test tests/instill.test.js`), rehber sayfası `guide/instill.md`. Canlıya almadan önce: `python -I tools/build_anoints.py` çalıştır, `update_data.py --deploy-only` `anoints.json`'ı da gönderir (ya da scp), sonra `poegems-guncelle`. 1754 stat satırının 1733'ü Türkçe (21 satır çevrilmedi, `translate_all.py` için `deepseek.key` gerekir). Fiyatlar kullanıcı girişidir, hazır piyasa fiyatı yok. NotebookLM kaynak defteri: PoE2 Ajan ve Karakter Optimizasyon Motoru.

## 17 Aralık, sonra: bütün site İngilizce (sürüm 1.20)
TR | EN düğmesi, İngilizce site `/en/...` altında (`i18n.py`, `web/i18n.js`, `web/en.json` ~810 çeviri). Rehberin tamamı İngilizce (`guide/en/`, 11 sayfa + sürüm notları), sözlüğün 57 çekirdek terimi İngilizce, sayfa başlıkları/hreflang/sitemap iki dilde. Testler (scratchpad'de, repo dışı): İngilizce tarama (Türkçe metin ve eksik anahtar 0), dil geçişi 28 kontrol, Türkçe regresyon (e2e, synergy, instill) geçti. `tools/check_i18n.py` ve `check_guide.py` temiz. **Davranış değişikliği:** oyun metni dili artık yalnızca üstteki TR | EN ile belirleniyor (ayrı "Oyun metni" anahtarı ve eski `poegems.lang` kaydı kaldırıldı); Türkçe sitede gem/ağaç metinleri Türkçe çeviriyle gelir. Gemler sayfasındaki "Etkiye göre" düğmeleri ve birkaç aksansız Türkçe etiket (Skiller sekmesi, Plan alt sekmeleri, hedef düğmeleri) çevirisiz kalmıştı, düzeltildi; `check_i18n.py` artık aksansız Türkçe sözcükleri de yakalıyor. Canlıya almadan önce: nginx `/en.js` ve `/en/` yollarını Python'a yönlendirsin (genel vekil kuralı yetiyorsa bir şey gerekmez), `poegems-guncelle`, sonra canlıda `/en/` ve dil bağlantılarını dene; Search Console'da yeni adresler için sitemap yeniden gönderilebilir. Yapılmadı: İngilizce rehber ekran görüntüleri (Türkçe arayüzlü kalıyor), kalan tekil/çoğul ayrıntıları, Türkçe `/b/` içeriğinin çevirisi.

## Canlıya alma (17 Aralık, commit 6c0e8e7, CANLIDA)
Sürüm 1.20 https://exilepedia.com'da. Yapılanlar: sunucuda `/etc/systemd/system/poegems.service.d/builds.conf` (StateDirectory=poegems, `POEGEMS_BUILDS=/var/lib/poegems/builds.sqlite`; servis `ProtectSystem=strict` olduğu için gerekliydi), `update_data.py --deploy-only` (check_guide + check_i18n geçti, `data/anoints.json` gönderildi, `poegems-guncelle`, `poegems-dps` yeniden başlatıldı). Canlıda doğrulandı: `/`, `/en/`, `/en/gems`, `/instill`, `/en/instill`, `/sinerji`, `/en/synergy`, rehber (TR+EN), `/en.js`, `/api/anoints` (959 tarif), `/api/terms?lang=en`, sitemap (hreflang), `/en/nope` 404; build yayınlama uçtan uca denendi (yayın -> `/en/b/<id>` okuma -> silme, hepsi 200, deneme kaydı silindi).
**Yapılmadı:** nginx'e `/api/build` için `limit_req` + `client_max_body_size` eklenmedi (paylaşımlı sunucu; ayrıntı `deploy/poegems-builds.conf` yorumlarında). Uygulama içi koruma yalnız genel 30 yayın/dakika ve 20000 kayıt sınırı. Deploy komutu: `POEGEMS_DEPLOY=root@<ip> POEGEMS_SSH_KEY=~/.ssh/poegems python -I tools/update_data.py --deploy-only` (bu bilgisayarda anahtar `~/.ssh/poegems`). Search Console'da yeni `/en/` adresleri için sitemap yeniden gönderilebilir.

## 1.21 (17 Aralık, canlıda, commit 01d0701)
Notebook'taki sinerji prompt'undan veriyle doğrulanan kısımlar eklendi: `blocks/critUse/trigger` (synergy.py), `web/antisyn.js` uyarıları, Spirit havuzu/verimlilik kutusu, sinerji grafiği. Silah seti ayrımı ve doğrulanamayan kurallar (Frostfire %100, Gemling, Solus Ipse…) bilerek yapılmadı. Testler: tests/antisyn.test.js, scratchpad anti.mjs (repo dışı).

### Durum ve sıradakiler (evde devam için)
- Canlı: 1.21 (exilepedia.com). 1.20.2 (varsayılan dil İngilizce) de canlıda. Çalışma ağacı temiz olmalı.
- Deploy: `POEGEMS_DEPLOY=root@<ip> POEGEMS_SSH_KEY=~/.ssh/poegems python -I tools/update_data.py --deploy-only`; deploy sırasında birkaç saniye 502 normal.
- Bekleyen fikirler: nginx `limit_req` `/api/build` için (karar bekliyor); Search Console'da sitemap yeniden gönder; pasif ağaçtaki Skiller sekmesine (tree.js) Spirit havuzu/anti-sinerji uyarısı henüz eklenmedi (yalnız skilleditor.js: /build ve /kurulum); rehber ekran görüntüleri Türkçe arayüz.
- Dikkat: bash heredoc ile Python yazarken ters eğik çizgi/kaçışlar bozulabiliyor, Edit aracı daha güvenli; `_` parametre adı çeviri işlevini gölgeler.

## 1.20.2 (17 Aralık, canlıda)
Varsayılan dil İngilizce (kayıt yoksa Türkçe adresler `/en/`'e geçer, bot hariç; düğmeler EN | TR; x-default İngilizce). İngilizce seçiliyken kalan Türkçe yerler düzeltildi; `(_, k) =>` parametresi çeviri işlevini gölgelediği için boş support slotları çizilmiyordu, düzeltildi.

## İşyerinde yerel kurulum
- `git pull`, sonra `Baslat.bat` (eksik `data/` dosyalarını üretir; `data/items.json` yoksa `python -I tools/build_items.py`). Test için SSH anahtarı ve çeviri için `deepseek.key` repoda yok.
- Yerelde DPS istenirse: `python -I tools/build_pob.py`, `python -m pip install --target data/pob/lib lupa==2.8`, ayrı pencerede `python -I tools/dps_engine.py`. `build_pob.py`'yi motor kapalıyken çalıştır (Windows klasörü kilitler).

## Sunucu (15 Aralık akşamı salt-okunur kontrol edildi, hepsi sağlam)
- Adres: https://poe.ozgurapp.com (HTTP 200). IP, kullanıcı ve anahtar yolu bilerek yazılmadı (depo herkese açık).
- Ubuntu 22.04, Python 3.10. Sunucu **paylaşımlı**: nginx'te ozgurapp.com altında ve başka alan adlarında birçok site var, bunlara dokunma.
- Uygulama `/opt/poegems` altında, `poegems` kullanıcısıyla `poegems.service` (systemd) olarak çalışıyor. Ortam: `POEGEMS_HOSTS=poe.ozgurapp.com`, `POEGEMS_PUBLIC=1`. **16 Aralık: ana adres artık https://exilepedia.com** (nginx: `/etc/nginx/sites-available/exilepedia.com`, certbot sertifikası exilepedia.com + www; servis ortamı `/etc/systemd/system/poegems.service.d/domain.conf`: `POEGEMS_HOSTS=exilepedia.com,www.exilepedia.com,poe.ozgurapp.com`, `POEGEMS_BASE_URL=https://exilepedia.com`). `poe.ozgurapp.com` yedek olarak aynen çalışır (yönlendirme YOK; canonical yeni adrese işaret eder). Yapılmadı: www→apex ve eski adres→yeni adres 301, Search Console'da yeni mülk/adres değişikliği. `python3 -I server.py --no-browser` ile başlıyor, nginx ters vekil + Certbot HTTPS.
- Sunucudaki kod GitHub `main` ile aynı (6d82add). `data/` 256 MB, 196 video var.
- nginx `/video/` yolunu doğrudan `/opt/poegems/data/videos/` klasöründen sunuyor.
- Kod güncelleme: sunucuda `poegems-guncelle` (git pull --ff-only + servisi yeniden başlatır; `data/` değişmez). Veri gönderme: `tools/update_data.py --deploy-only` (`POEGEMS_DEPLOY=user@host`, isteğe bağlı `POEGEMS_SSH_KEY`).
- Her bilgisayar için ayrı SSH anahtarı kullanıyoruz; ev bilgisayarının anahtarı `~/.ssh/poegems_ed25519`. Sunucuda root'a git `safe.directory` hatası verir: `git -c safe.directory=/opt/poegems -C /opt/poegems ...` kullan.
- f-string içinde iç içe aynı tür tırnak kullanma (sunucu Python 3.10).

## Proje
- Klasör: `C:\Users\ahmet\Desktop\PoeGems`
- GitHub: https://github.com/efeozgur/poegem (`main`)
- Çalıştırma: `Baslat.bat` (`http://127.0.0.1:8765`). `server.py` ya da veri değişince yeniden başlat; yalnız `web/` değişince F5 yeter.
- `data/` git'te yok (yalnız `ai_translations.json` var), `tools/build_*.py` yeniden üretir. `deepseek.key` depoda yok.
- Ayrıntılı mimari için `CLAUDE.md`.

## Bugün (15 Aralık) yapılanlar, eskiden yeniye
- `tools/update_data.py`: oyun yaması / veri güncelleme betiği (12:55)
- Sözlük yenilendi: aranabilir liste, her terim için ayrı sayfa (13:06)
- Skill önizleme videoları, gem kartında oynat düğmesi (13:26)
- Pasif ağaç build'ini link ile paylaşma (13:37)
- Gem listesinde "Videolu" süzgeci, kutucuklarda ▶ (13:42)
- Build'e skill/support ekleme: Skiller sekmesi, v3 paylaşım kodu (13:50)
- "null" yazısı hatası düzeltildi (13:53)
- Path of Building 2 build kodunu "Kod yükle" ile içe aktarma (14:12)
- Site adı PoeGems -> Exilepedia (14:50)
- Uyumlu skill listesinde ve Skiller seçicisinde ▶ işareti (15:00, 15:05)
- Skill kartında support'lar önerilen sırada: ⭐ oyunun önerisi + benzer skill'lerde % önerilir (16:01)
- Akşam, yayın kontrolü sonrası: gem ikonları yerelden sunuluyor (`data/icons/game/`, 912 dosya, 4 MB; `build_icons.py` indirir), `/api/keywords` ETag/304 ile önbelleğe alındı, altbilgiye poe2db kaynağı eklendi. Hepsi sunucuya gönderildi, canlıda doğrulandı.
- Gemler sekmesine "Etkiye göre" hızlı arama düğmeleri (19 düğme, mevcut /api/find'ı kullanır).
- Yeni **/kurulum** sayfası (`web/kurulum.js`): ağaç olmadan skill + seviye + support seç, "⭐ Önerilenleri ekle" (oyunun önerdiği ilk 5), taban Spirit toplamı, ⚠ uyarılar, kendi kısa paylaşım kodu/linki (`/kurulum?k=`, noindex), her skill'de "Açıklama" paneli (oyunun kendi metinleri + TR; DPS hesabı yok). Canlıda.
- Kurulumda: aynı kategoriden (I/II/III) tek support, slot sayısı 1-5 (kapalı/boş slot kutuları), hedefe göre (ignite, dondurma…) "⭐ En iyileri ekle" (`goals.py`), paylaşım kodu v2. Skill/support düzenleyicisi ortak dosyada: `web/skilleditor.js`. Canlıda.
- **/build** (`web/build.js`): sınıf + seviye aralıklı adımlar, her adımda skill/support, gem seviyesi denetimi. Canlıda.
- **16 Aralık (canlıda: 84e9120, 86c38a3; Türkçe node metinleri, "neden" satırı, sadeleşmiş kartlar dahil):** `/build` içinde **"Yol çiz"**: skill'leri (rol: ana/yan/hasarsız) ve öncelik (hasar/dengeli/dayanıklı) seç, site pasif ağaç yolunu seviye adımlarına (10/20/30/50/70/90) bölüp önerir, ascendancy'yi skill'lere göre seçer, "Ağaçta göster" ile /agac'ta açar, "✕ dışla" ile istenmeyen node çıkarılıp yol yeniden çizilir. Kod: `web/planner.js` (skill profili + stat satırı kural tablosu + açgözlü puan/maliyet yol bulma, tarayıcıda 0,1 sn), `build.js`, `tree.js` (`Tree.pending`, `showPending()`), `skilleditor.js` (rol seçici, `pickSupports`). Bu bir TAHMİNDİR, DPS hesabı değil.
- PoB-MCP denemesi (yalnız yerelde, repoya girmedi): Path of Building'in hesap motoru (pob-mcp) ile aynı kombinasyon için optimum ağaç üretilip planlayıcının sonucuyla kıyaslandı (Shadow + Fire/Freezing/Concussive Trap, 112 puan, çıplak karakter): planlayıcı ana skill DPS'inde PoB optimumunun yaklaşık %67-97'sine ulaştı (Fire Trap 23.9/35, Freezing 26/29.7, Concussive 7/7.2; çıplak taban ~5). Tek skill'de %25 (26.6/105.8; PoB'un bulduğu skill hızı gibi eşik etkileri yakalanamıyor). "Düşman dondurulmuş" varsayımlı PoB sonuçları kırılgan (bir skill hızı node'u kalkınca DPS 954 -> 7), kıyas için güvenilmez. PoB ascendancy'yi hesaplayamadığı için ascendancy seçimi bizim metin eşleşmesinde. Ayrıntı: memory `build-katalogu-pob-mcp.md`.

- **16 Aralık (yerelde, commit edilecek):** /build adım kartlarında **"Eşya öner"** ("Ağaçta göster"in yanında): o adımın seviyesine göre öneri, "Ticarette ara" bağlantılarına adımın seviye aralığı `req_filters.lvl` olarak eklenir. Genel eşya paneli kaldırıldı; zırh türü/silah/yan el/lig ayarları plan bölümünde. **Silah ve yan el** eklendi (`data/items.json` 27 slot, `w_*` ve `o_*`); silah türü ana skill'in gem'inden otomatik. 36 yeni mod metni DeepSeek ile çevrildi. Tarayıcıda 28 kontrol geçti; mobilde kartlar taşıyordu, `.itemgrid` düzeltildi.
- **16 Aralık:** /build'in üstüne **"Temizle"** düğmesi (eski "Sıfırla"nın yerine): onay sorar, sonra build, adımlar, yol ve eşya önerileri tek seferde silinir; eşya ayarları (silah, lig…) ve /agac, /kurulum verisi korunur.
- **16 Aralık:** /build'e **Keystone önerisi** (`web/keystones.js`, `Planner.shortestPath`, `plan({force})`): skill'lerine uyan / çelişen / duruma bağlı keystone'lar, ağaçtaki ek puan maliyeti ve "Yola ekle" (build.keys). Kurallar elle yazıldı, PoB ile DOĞRULANMADI; yalnızca ölçülebilen durumlarda uygun/çelişir der. Yola ekleyince/"Yol çiz"de `drawPath` adım kartlarını yeniden kurar ama adım notları ve özel adım adları korunur (aynı bitiş seviyeli adımla eşleşir; eşleşmeyenin notu başka adıma `[Önceki adım Sv a-b]` ile taşınır, kaybolmaz). Adım içi skill düzenlemeleri de korunur (her adımda `auto` bayrağı: elle düzenlenen adım aynen kalır, "Plan skill'lerine dön" ile sıfırlanır; bayraksız eski kayıtlar planla karşılaştırılır). Yola eklenen keystone adım kartında "Yoldan çıkar" ve plan bölümünde çip olarak çıkarılabilir.
- **16 Aralık (yerelde, önizleme onayı bekliyor, canlıya alınmadı):** /build **6 ekranlı sihirbaz** oldu (Karakter · Skill'ler · Pasif ağaç · Keystone · Ekipman · Plan): numaralı gösterge, özet çipleri, görsel sınıf kartları, öncelik kartları, Plan'da zaman çizelgesi + tek adım kartı (alt sekmeler: Pasif ağaç | Eşyalar | Skill'ler | Notlar). Mantık ve kayıt biçimi aynı. Yeni testler harness40 (sihirbaz, 70 kontrol) ve harness41 (keystone, not/skill korunumu, eşya, 36 kontrol); mobil harness42 (8 ekran × 5 genişlik, taşma yok).
- **16 Aralık (yerelde, canlıya alınmadı):** Pasif ağaç panelinde Özet / Genel / Keystone-Notable satırları için **EN/TR anahtarı** (gem kartıyla ortak `poegems.lang`, Skiller sekmesinde gizli). Test harness43 (`POEGEMS_PUBLIC=1` ile, 24 satırın hepsi Türkçe, 204 farklı satırda çevrilemeyen 0).
- **16 Aralık (canlıda):** /build > Plan'a **Mücevher** alt sekmesi: normal mücevher modları (Ruby/Emerald/Sapphire/Diamond ve Time-Lost, her birinde en iyi 2 ön ek + 2 son ek, Ticarette ara taban adıyla), 13 unique mücevher listesi (Türkçe açıklama, ticarette ad+taban ile arama; skill'e göre yalnız Prism of Belief "Uygun") ve yolundaki mücevher soketi sayısı. Test harness44 (24 kontrol, PUBLIC modda). 177 yeni metin DeepSeek ile çevrildi. Not: mücevher modları PoB'dan, kural/puanlama tahmindir; unique'lerin gücü hesaplanmadı. Mücevher sekmesi hangi adımda kaç soket alındığını ve yolun en yakın soketinin kaç puan uzakta olduğunu gösterir; ÖLÇÜLDÜ: yol planlayıcı hiç soket almıyor (5 build'de 113 node'da 0), bu yüzden Mücevher sekmesine **"Yola ekle"** ve **mesafe seçici** (en fazla kaç ek puan uzaktaki soketler, 1-20, varsayılan 5) eklendi (`build.sockets`, `Planner.insertSocket`): soket yola bağlandığı en erken node'un hemen ardına girer (en yakınlar 1-5 puan). Test harness46 (27 kontrol) ve planlayıcı birim testi (60 soket, eski planlayıcıyla birebir aynılık).
- **16 Aralık (sürüm 1.13):** **Rehber** (`/rehber`, wiki tarzı, 9 sayfa + sürüm notları 1.0-1.13) eklendi: `guide/` klasörü, `guide.py`, `web/guide.js`, `tools/make_guide_shots.py` (15 görüntü), `tools/check_guide.py` (deploy'da çalışır). KURAL: her kullanıcıya görünen değişiklikte `guide/surumler.json` + ilgili sayfa güncellenir (CLAUDE.md'de ayrıntı). Testler: harness47 (rehber arayüzü, 37 kontrol), harness42 (mobil). Üst menü 7 sekme oldu: 480 px altında iki satır. 1.13.1: sürüm notları kaydırılabilir tablo; rehber kenar çubuğu `<nav>` yerine `<aside>` (global nav stili onu 56 px'e sıkıştırıyordu).

- **16 Aralık (sürüm 1.13.2, canlıda 5ca401a):** /build skill seçicisi sınıfın niteliğine (Str/Dex/Int) göre süzülür, "Tüm skilleri göster" ile 586'nın hepsi açılır (`SkillEditor` `attrs`, `CLASS_ATTRS` build.js'te). Gem'ler PoE2'de sınıfa bağlı değil ve veride sınıf alanı yok, bu yüzden yalnız nitelik süzgeci; sınıf nitelikleri ELLE yazıldı, doğrulanmadı. Test harness48 (Witch/Warrior/Monk/Ranger). Sonraki fikir: silah şartına göre süzme (elle tablo gerekir).
- **Evde devam için:** `git pull`, `python -I server.py`; deploy: `POEGEMS_DEPLOY=root@<ip> POEGEMS_SSH_KEY=~/.ssh/poegems python -I tools/update_data.py --deploy-only` (SSH anahtarı ve `deepseek.key` repoda yok, ev bilgisayarına ayrıca kopyalanmalı; `data/` git'te yok, `Baslat.bat` eksikleri üretir). Test harness'ları (harness40-48) repo dışında Temp klasöründeydi; evde yok. Her kullanıcıya görünen değişiklikte `guide/surumler.json` + ilgili guide sayfası + `check_guide.py` (CLAUDE.md). Twitch yayıncısına tanıtım mesajı yazıldı (yalnız metin, kodla ilgisi yok).

- **16 Aralık (konuşulanlar, yapılmadı):** Kullanıcı geri bildirimi için fikirler: kayıtsız kendi sunucumuzda uç (mesaj formu, 👍/👎, çeviri hatası bildir, anonim sayaç) önerildi; hesap sistemi (şifresiz e-posta girişi, build kütüphanesi) ve MediaWiki ŞİMDİLİK ertelendi (kullanıcı "sonra düşünelim" dedi; MediaWiki PHP+MySQL gerektirir, `/rehber` yeterli). Sıradaki olası işler: (1) kayıtsız geri bildirim ucu, (2) kayıtsız bulut build'i (kısa bağlantı), (3) www→apex ve poe.ozgurapp.com→exilepedia.com 301 (birkaç gün sorunsuz çalıştıktan sonra), (4) Search Console'da exilepedia.com mülkü, (5) silah şartına göre skill süzme. Twitch tanıtım mesajı taslağı yeni adresle (`https://exilepedia.com`) güncellenmeli.

## Daha önceki oturumdan (özet)
PoE temalı ana sayfa, sayfalı Gemler sekmesi, terim açıklamaları, ağaç bilgi kutusu ve Genel özet sekmesi, support uyumlu skill listesi, `relevance.py` uyarıları, kaldırılmış support'ların çıkarılması, Lineage gem'ler (kimden düşer, gereken seviye), ikonlar.

## Doğrulanmamış ya da açık noktalar
- Kullanıcı kurulum listesinde bazı gem resimlerinin gelmediğini söyledi; yerelde yeniden üretilemedi (1158 ikonun hepsi geliyor). Hangi gem'ler olduğu sorulacak.
- Mobil (16 Aralık düzeltildi): 6 sekmeli üst menü ve /build skill başlık satırı 320-480 px'te taşıyordu; dar ekran kuralları eklendi, 320/375/390/430/480 px'te /build, /gemler, /agac taşmıyor. /kurulum ve /sozluk 320 ve 375 px'te taşmıyor (ölçüldü); 390-480 px'te ve /kurulum'un içindeki bileşenler ayrıca gözle bakılmadı.
- Pasif puan (seviye->puan) ve ascendancy puanı (seviye->puan) tabloları YAKLAŞIK (`planner.js` QUEST, ASC_STEPS); oyundaki gerçek görev puanlarıyla karşılaştırılmadı.
- Planlayıcı kural tablosu (`lineScore`) yalnız Shadow/trap için PoB ile ölçüldü; Witch/Warrior/Ranger/Sorceress için yalnız gözle bakıldı (bazı koşullu ve warcry/channelling notable'ları fazla puan alabiliyor).
- **16 Aralık, CANLIDA (93652c8):** /build altında "Eşya önerisi": slot başına (kask, gövde, eldiven, bot, kemer, yüzük, kolye) skill'lere göre 3 prefix + 3 suffix mod, "Ticarette ara" bağlantısı (trade2, gerçek sitede doğrulandı), lig kutusu. Kod: tools/build_items.py, web/items.js, build.js. Silah yok. `data/items.json` sunucuya scp ile gönderildi (yeni veri için update_data --deploy-only ya da scp + poegems-guncelle). Lig kutusu varsayılanı 'Conquerors of Wraeclast': lig değişince güncelle. Canlıda 'Eşya öner' tarayıcıda denenmedi (yalnız HTTP 200).
- Kaldırılan support'ların oyunda gerçekten olmadığı veriden çıkarım; birkaç örnek oyunda kontrol edilmeli (Bleed I, Poison I, Armour Break).
- 18 Lineage gem için poe2db düşüren kaynağı belirtmiyor.
- Uyumluluk listesinde silah kısıtı hesaba katılmıyor.
- Terim eşleştirmesi ada göre; "Power", "Limit" gibi sözcüklerde ilgisiz açıklama çıkabilir.
- Ağaçta puan sınırı uygulanmıyor.
- PoB2 içe aktarma gerçek bir PoB2 dışa aktarımıyla denenmedi, kaynak koddaki kayıt biçimine göre yazıldı.
- Support yüzdesi DPS/verim değil, "benzer skill'lerde önerilme oranı".
- Sıfırdan klonlayıp çalıştırma denenmedi.

## Fikir listesi (henüz yapılmadı)
Mod arama, etkiye göre gem arama, unique eşya listesi.
