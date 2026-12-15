# Exilepedia (eski adı PoeGems) oturum özeti (güncelleme: 15 Aralık 2026)

## Nerede kaldık
Proje **yayında**: VDS kurulumu yapıldı (kullanıcı onayladı). Kod GitHub'da güncel, yarım kalan commit'siz iş yok.
Son iş: skill kartında support'ları önerilen sırada gösterme (`fit.py`, commit 6d82add).

## Sunucu (15 Aralık akşamı salt-okunur kontrol edildi, hepsi sağlam)
- Adres: https://poe.ozgurapp.com (HTTP 200). IP, kullanıcı ve anahtar yolu bilerek yazılmadı (depo herkese açık).
- Ubuntu 22.04, Python 3.10. Sunucu **paylaşımlı**: nginx'te ozgurapp.com altında ve başka alan adlarında birçok site var, bunlara dokunma.
- Uygulama `/opt/poegems` altında, `poegems` kullanıcısıyla `poegems.service` (systemd) olarak çalışıyor. Ortam: `POEGEMS_HOSTS=poe.ozgurapp.com`, `POEGEMS_PUBLIC=1`. `python3 -I server.py --no-browser` ile başlıyor, nginx ters vekil + Certbot HTTPS.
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

## Daha önceki oturumdan (özet)
PoE temalı ana sayfa, sayfalı Gemler sekmesi, terim açıklamaları, ağaç bilgi kutusu ve Genel özet sekmesi, support uyumlu skill listesi, `relevance.py` uyarıları, kaldırılmış support'ların çıkarılması, Lineage gem'ler (kimden düşer, gereken seviye), ikonlar.

## Doğrulanmamış ya da açık noktalar
- Kullanıcı kurulum listesinde bazı gem resimlerinin gelmediğini söyledi; yerelde yeniden üretilemedi (1158 ikonun hepsi geliyor). Hangi gem'ler olduğu sorulacak.
- /kurulum mobil görünümü test edilmedi.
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
