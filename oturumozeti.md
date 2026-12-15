# Exilepedia (eski adı PoeGems) oturum özeti (güncelleme: 15 Aralık 2026)

## Nerede kaldık
Proje **yayında**: VDS kurulumu yapıldı (kullanıcı onayladı). Kod GitHub'da güncel, yarım kalan commit'siz iş yok.
Son iş: skill kartında support'ları önerilen sırada gösterme (`fit.py`, commit 6d82add).

Sunucu ayrıntıları bu dosyada yok. Bilinenler (CLAUDE.md'den): sunucuda `/opt/poegems`, nginx `/video/` yolunu doğrudan `/opt/poegems/data/videos/` klasöründen sunuyor, güncelleme komutu `poegems-guncelle`, dağıtım `tools/update_data.py --deploy-only` (`POEGEMS_DEPLOY=user@host`, isteğe bağlı `POEGEMS_SSH_KEY`). Sunucuda Python 3.10 var: f-string içinde iç içe aynı tür tırnak kullanma.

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

## Daha önceki oturumdan (özet)
PoE temalı ana sayfa, sayfalı Gemler sekmesi, terim açıklamaları, ağaç bilgi kutusu ve Genel özet sekmesi, support uyumlu skill listesi, `relevance.py` uyarıları, kaldırılmış support'ların çıkarılması, Lineage gem'ler (kimden düşer, gereken seviye), ikonlar.

## Doğrulanmamış ya da açık noktalar
- Kaldırılan support'ların oyunda gerçekten olmadığı veriden çıkarım; birkaç örnek oyunda kontrol edilmeli (Bleed I, Poison I, Armour Break).
- 18 Lineage gem için poe2db düşüren kaynağı belirtmiyor.
- Uyumluluk listesinde silah kısıtı hesaba katılmıyor.
- Terim eşleştirmesi ada göre; "Power", "Limit" gibi sözcüklerde ilgisiz açıklama çıkabilir.
- Ağaçta puan sınırı uygulanmıyor.
- PoB2 içe aktarma gerçek bir PoB2 dışa aktarımıyla denenmedi, kaynak koddaki kayıt biçimine göre yazıldı.
- Support yüzdesi DPS/verim değil, "benzer skill'lerde önerilme oranı".
- Sıfırdan klonlayıp çalıştırma denenmedi.

## Fikir listesi (henüz yapılmadı)
Gem kurulumu planlayıcı, mod arama, etkiye göre gem arama, unique eşya listesi.
