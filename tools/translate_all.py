"""Bütün gem metinlerini DeepSeek ile bir kez çevirip data/ai_translations.json'a yazar.

Anahtar: proje klasöründeki deepseek.key dosyası ya da DEEPSEEK_API_KEY ortam değişkeni.
  python -I tools/translate_all.py --sample 20   # önce örnek
  python -I tools/translate_all.py               # tümü (kaldığı yerden sürer)
"""
import json
import re
import os
import sys
import threading
import time
import urllib.error
import urllib.request
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))
import textkey  # noqa: E402

URL = 'https://api.deepseek.com/chat/completions'
MODEL = 'deepseek-flash'
OUT = ROOT / 'data' / 'ai_translations.json'
BATCH = 40

SYSTEM = """Sen Path of Exile 2 oyun metinlerini Türkçeye çeviren uzman bir çevirmensin.

Kurallar:
1. Oyun terimlerini İNGİLİZCE bırak (büyük harfle, aynen): {terms}. Skill adları, gem adları ve buna benzer özel oyun kavramları da İngilizce kalır. Gerekirse Türkçe ek kesme işaretiyle gelir: "Chain'ler", "Mana'nın".
2. Kalan cümle doğal, akıcı, oyuncunun anlayacağı Türkçe olsun. Kelimesi kelimesine çevirme; oyunda ne olduğunu doğru anlat.
3. "more/less" çarpandır: "%X daha fazla/az". "increased/reduced": "%X artırılmış/azaltılmış" anlamıyla çevir. İkisini karıştırma.
4. "Supported Skills" = "desteklenen Skill'ler". "you" = "sen" diliyle yaz.
5. {{0}}, {{1}} gibi yer tutucuları aynen koru; hiçbirini silme, ekleme, yerine sayı yazma. Türkçede yüzde işareti sayıdan önce gelir: "%{{0}}".
6. İstisna: genel sözcükler Türkçe olur, İngilizce bırakma: damage=hasar, duration=süre, buildup=birikim, radius=yarıçap, chance=şans, maximum=maksimum, enemy=düşman, weapon=silah, mace=topuz. Örnek: "Deals {{0}} to {{1}} Lightning Damage" -> "{{0}} ile {{1}} arasında Lightning hasarı verir"; "Stun buildup" -> "Stun birikimi". Element ve durum adları (Lightning, Stun, Chill) İngilizce kalır.
7. Girdide iki cümle noktalama olmadan art arda gelmişse çeviride aralarına nokta koy.
8. Açıklama ekleme, yorum yapma.

Yanıtı yalnızca şu biçimde json olarak ver: {{"items": {{"1": "çeviri", "2": "çeviri"}}}}
Girdideki her anahtar çıktıda olmalı."""

TAG_NOTE = ('Bunlar gem etiketleri. BU GİRDİLERDE terimleri İngilizce bırakma kuralı GEÇERSİZ: her etiketin oyunda ne '
            'anlama geldiğini Türkçe anlat (en fazla 8 kelime). Girdiyi aynen geri yazma. Örnek: "Trigger" -> '
            '"Koşul gerçekleşince kendiliğinden çalışır".')


KEYWORD_NOTE = 'Bunlar oyun içi terim açıklamaları. Satır sonlarını koru.'


class Fatal(Exception):
    pass


def collect():
    """(etiketler, cümle kalıpları) — benzersiz ve sıralı."""
    gems = json.loads((ROOT / 'data' / 'gems.json').read_text(encoding='utf-8'))
    tags, texts = {}, {}
    for g in gems:
        tags.update(dict.fromkeys(g['tags']))
        for e in g['effects']:
            lines = [e['description']] if e['description'] else []
            for s in e['sets']:
                lines += [x for rows in s['lines'].values() for x in rows]
            lines += e['quality']
            texts.update(dict.fromkeys(textkey.split(x)[0] for x in lines))
    tree_file = ROOT / 'data' / 'tree.json'
    if tree_file.exists():
        tree = json.loads(tree_file.read_text(encoding='utf-8'))
        groups = [tree['nodes'].values(), tree['attributes']]
        groups += [c['overrides'].values() for c in tree['classes']]
        groups += [a['overrides'].values() for c in tree['classes'] for a in c['asc']]
        for node in (n for group in groups for n in group):
            lines = list(node.get('s', []))
            lines += [x for v in node.get('variants', []) for x in v['s']]
            texts.update(dict.fromkeys(textkey.split(x)[0] for x in lines))
    items_file = ROOT / 'data' / 'items.json'
    if items_file.exists():   # eşya modları: "(29-34)%" aralıkları tek sayıya inip yer tutucu olur (items.js aralığın ortasını gönderir)
        items = json.loads(items_file.read_text(encoding='utf-8'))
        for slot in items['slots'].values():
            for mod in slot['mods']:
                for tier in mod['tiers']:
                    for line in tier.get('more', []):         # iki satırlı modun kalan satırları
                        texts[textkey.split(re.sub(r'\(\d+(?:\.\d+)?-\d+(?:\.\d+)?\)', '1', line))[0]] = None
                    texts[textkey.split(re.sub(r'\(\d+(?:\.\d+)?-\d+(?:\.\d+)?\)', '1', tier['text']))[0]] = None
        for rows in items.get('corrupt', {}).values():        # Vaal Orb satırları
            for line in (x for row in rows for x in row['lines']):
                texts[textkey.split(re.sub(r'\(\d+(?:\.\d+)?-\d+(?:\.\d+)?\)', '1', line))[0]] = None
        for unique in items.get('uniques', []):   # unique mücevher açıklamaları (aralıklar tek sayıya iner, web aynı yolu kullanır)
            for line in unique['lines']:
                texts[textkey.split(re.sub(r'\(\d+(?:\.\d+)?-\d+(?:\.\d+)?\)', '1', line))[0]] = None
    catalog = ROOT / 'data' / 'catalog.json'
    if catalog.exists():      # Eşyalar sayfası: unique ve taban eşya mod satırları
        for item in (x for rows in json.loads(catalog.read_text(encoding='utf-8')).values() for x in rows):
            texts.update(dict.fromkeys(textkey.split(x)[0] for x in item['lines']))
    craft = ROOT / 'data' / 'craft.json'
    if craft.exists():        # Craft rehberi: eşya açıklamaları ve verdikleri mod'lar
        data = json.loads(craft.read_text(encoding='utf-8'))
        lines = [x for i in data['items'] for x in i['text'] + [y for d in i['details'] for y in d['lines']]]
        lines += [x for m in data['desecrated'] for x in m['lines']]
        texts.update(dict.fromkeys(textkey.split(x)[0] for x in lines))
    return list(tags), list(texts)


def collect_keywords():
    """Terim açıklaması kalıpları."""
    try:
        keywords = json.loads((ROOT / 'data' / 'keywords.json').read_text(encoding='utf-8'))
    except (OSError, ValueError):
        return []
    return list(dict.fromkeys(textkey.split(k['text'])[0] for k in keywords))


def read_key():
    key = os.environ.get('DEEPSEEK_API_KEY', '')
    path = ROOT / 'deepseek.key'
    if not key and path.exists():
        key = path.read_text(encoding='utf-8-sig')
    if not key.strip():
        sys.exit(f'Anahtar yok. DeepSeek anahtarını şu dosyaya yapıştır: {path}')
    return key.strip()


def system_prompt():
    names = [row[1] for row in json.loads((ROOT / 'web' / 'terimler.json').read_text(encoding='utf-8'))]
    return SYSTEM.format(terms=', '.join(dict.fromkeys(['Skill', 'Gem', 'Hit', *names])))


def ask(key, system, items, note=''):
    """items: {'1': metin} -> {'1': çeviri}"""
    body = json.dumps({
        'model': MODEL,
        'messages': [
            {'role': 'system', 'content': system},
            {'role': 'user', 'content': note + '\njson girdi:\n' + json.dumps({'items': items}, ensure_ascii=False)},
        ],
        'response_format': {'type': 'json_object'},
        'thinking': {'type': 'disabled'},
        'temperature': 0.2,
        'max_tokens': 16000,
    }).encode('utf-8')
    request = urllib.request.Request(URL, body, {'Content-Type': 'application/json', 'Authorization': 'Bearer ' + key})
    for attempt in range(4):
        try:
            with urllib.request.urlopen(request, timeout=180) as r:
                content = json.load(r)['choices'][0]['message']['content']
            return json.loads(content).get('items', {})
        except urllib.error.HTTPError as e:
            if e.code in (401, 402, 403):
                reason = {401: 'anahtar geçersiz', 402: 'bakiye yetersiz', 403: 'erişim reddedildi'}[e.code]
                raise Fatal(f'DeepSeek: {reason} (HTTP {e.code})')
            if e.code != 429 and e.code < 500:
                raise Fatal(f'DeepSeek HTTP {e.code}: {e.read()[:300].decode("utf-8", "replace")}')
        except (OSError, ValueError, KeyError):
            pass  # bağlantı kopması ya da yarım yanıt: yeniden dene
        time.sleep(3 * 2 ** attempt)
    return {}


def translate(texts, done, call, note='', save=lambda: None, batch_size=BATCH):
    """Eksikleri partiler halinde çevirir; denetimden geçmeyenleri döndürür."""
    lock = threading.Lock()

    def run(batch):
        result = call({str(i): x for i, x in enumerate(batch, 1)}, note)
        good = {x: result[str(i)] for i, x in enumerate(batch, 1)
                if isinstance(result.get(str(i)), str) and textkey.valid(x, result[str(i)])}
        with lock:
            done.update(good)
            save()
            print(f'  {len(done)} çeviri hazır', flush=True)

    for size in (batch_size, min(batch_size, 5), 1):  # takılanlar giderek küçülen partilerle yeniden istenir
        todo = [x for x in texts if x not in done]
        if not todo:
            break
        with ThreadPoolExecutor(4) as pool:
            list(pool.map(run, [todo[i:i + size] for i in range(0, len(todo), size)]))
    return [x for x in texts if x not in done]


def sample(tags, texts, count):
    gems = json.loads((ROOT / 'data' / 'gems.json').read_text(encoding='utf-8'))
    picked = {}
    for name in ('Arc', 'Ice Nova', 'Abiding Hex', 'Leap Slam', 'Herald of Ash', 'Ambrosia I'):
        for g in (x for x in gems if x['name'] == name):
            e = g['effects'][0]
            lines = [e['description']] + [s['lines'][str(e['levels'][0])] for s in e['sets']][0][:3]
            picked.update(dict.fromkeys(textkey.split(x)[0] for x in lines if x))
    return list(picked)[:count]


def main():
    key, system = read_key(), system_prompt()
    tags, texts = collect()
    keywords = collect_keywords()
    try:
        done = json.loads(OUT.read_text(encoding='utf-8'))
    except (OSError, ValueError):
        done = {}

    def save():
        temp = OUT.with_suffix('.tmp')
        temp.write_text(json.dumps(done, ensure_ascii=False, indent=0), encoding='utf-8')
        temp.replace(OUT)

    def call(items, note):
        return ask(key, system, items, note)

    try:
        if '--sample' in sys.argv:
            chosen = sample(tags, texts, int(sys.argv[sys.argv.index('--sample') + 1]))
            translate(chosen, done, call, save=save)
            for x in chosen:
                print(f'\nEN: {x}\nTR: {done.get(x, "(çevrilemedi)")}')
            return
        total = texts + tags + keywords
        print(f'{len(texts)} cümle, {len(tags)} etiket, {len(keywords)} terim açıklaması; '
              f'{sum(x in done for x in total)} zaten hazır.')
        failed = translate(tags, done, call, TAG_NOTE, save) + translate(texts, done, call, save=save)
        # Açıklamalar uzun olduğundan küçük partilerle istenir.
        failed += translate(keywords, done, call, KEYWORD_NOTE, save, 8)
    except Fatal as e:
        sys.exit(str(e))
    print(f'\nBitti: {sum(x in done for x in total)} çeviri, {len(failed)} atlandı.')
    for x in failed[:10]:
        print('  atlandı:', x[:100])


if __name__ == '__main__':
    main()
