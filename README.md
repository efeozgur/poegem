# Exilepedia

Path of Exile 2 için Türkçe rehber: gem ve support'lar, skill videoları, pasif ağaç ve build planlama, sözlük.

- Skill ve support gem'ler, seviye değerleri, iki yönlü uyumluluk listesi
- Lineage gem'lerin kimden düştüğü ve gereken seviyesi
- Pasif ağaç: build planlama, stat toplamı, genel özet, kaydetme ve paylaşım kodu
- Oyun metinlerinin Türkçe çevirisi ve terim açıklamaları

## Çalıştırma

Python 3.11 ya da üstü yeterlidir; ek paket gerekmez.

Windows'ta `Baslat.bat` dosyasını çalıştır. İlk açılışta oyun verisi indirilir, sonra tarayıcıda `http://127.0.0.1:8765` açılır.

Sunucu şu an yalnız kendi bilgisayarında kullanım için yazılmıştır; bu haliyle internete açılmamalıdır.

## Çeviri

Hazır çeviriler `data/ai_translations.json` içindedir. Yeni metinleri çevirmek için proje klasörüne `deepseek.key` dosyası koyup (depoya girmez) `python -I tools/translate_all.py` çalıştır.

## Kaynaklar ve haklar

- Gem verisi: [PathOfBuilding-PoE2](https://github.com/PathOfBuildingCommunity/PathOfBuilding-PoE2), [repoe-fork](https://repoe-fork.github.io/poe2/)
- Pasif ağaç: [poe2-skilltree-export](https://github.com/grindinggear/poe2-skilltree-export)
- Lineage bilgileri ve eksik ikonlar: [poe2db](https://poe2db.tw/)

Oyun metinleri ve görselleri Grinding Gear Games'e aittir. Bu proje resmi değildir ve Grinding Gear Games ile bağlantısı yoktur.

DPS tahmini [Path of Building (PoE2)](https://github.com/PathOfBuildingCommunity/PathOfBuilding-PoE2) motoruyla hesaplanır (MIT lisansı; kod depoya alınmaz, `tools/build_pob.py` indirir).
