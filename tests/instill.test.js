/* Instilling çekirdeği (web/instill.js) birim testleri. Çalıştırma: node --test tests/ */
const test = require('node:test');
const assert = require('node:assert/strict');
const fs = require('node:fs');
const path = require('node:path');
const { plan, ireEquivalent, effectivePrices, cost, permutations, key, tierOf, TIERED } = require('../web/instill.js');

test('kademeler 1-10 sıralı, Potent kademesiz', () => {
  assert.equal(TIERED.length, 10);
  assert.equal(tierOf('ire'), 1);
  assert.equal(tierOf('isolation'), 10);
  assert.equal(tierOf('contempt'), 0);
});

test('sıra önemlidir: [A,B,C] ile [B,A,C] farklı anahtar', () => {
  assert.notEqual(key(['ire', 'greed', 'greed']), key(['greed', 'ire', 'greed']));
  assert.equal(permutations(['ire', 'greed', 'greed']).length, 3);   // tekrarlı duygu: 3 ayrı sıra
  assert.equal(permutations(['ire', 'guilt', 'greed']).length, 6);
  assert.equal(permutations(['ire', 'ire', 'ire']).length, 1);
});

test('bench kapalı: yalnız doğrudan stok sayılır', () => {
  assert.equal(plan({ greed: 6, ire: 1 }, ['paranoia', 'paranoia', 'ire'], false).ok, false);
  const r = plan({ paranoia: 2, ire: 1 }, ['paranoia', 'paranoia', 'ire'], false);
  assert.equal(r.ok, true);
  assert.deepEqual(r.steps, []);
});

test('bench: 6 Greed + 1 Ire -> Paranoia, Paranoia, Ire üretilir', () => {
  const r = plan({ greed: 6, ire: 1 }, ['paranoia', 'paranoia', 'ire'], true);
  assert.equal(r.ok, true);
  assert.deepEqual(r.steps, [{ from: 'greed', to: 'paranoia', make: 2, spend: 6 }]);
});

test('bench: 6 Greed ama 0 Ire -> aynı tarif üretilemez (Ire eksik, çift sayım yok)', () => {
  const r = plan({ greed: 6 }, ['paranoia', 'paranoia', 'ire'], true);
  assert.equal(r.ok, false);
  assert.deepEqual(r.lack, { ire: 1 });
});

test('çift sayım yok: Ire hem tarif için hem Greed üretimi için gerekiyorsa tek sayılır', () => {
  // 9 Ire: bir Greed (9 Ire) üretir, geriye Ire kalmaz; [greed, ire, ire] için 11 Ire gerekir.
  assert.equal(plan({ ire: 9 }, ['greed', 'ire', 'ire'], true).ok, false);
  assert.equal(plan({ ire: 11 }, ['greed', 'ire', 'ire'], true).ok, true);
});

test('çok kademeli: 9 Ire -> 1 Greed, 8 Ire yetmez', () => {
  const r = plan({ ire: 9 }, ['greed'], true);
  assert.equal(r.ok, true);
  assert.deepEqual(r.steps, [{ from: 'ire', to: 'guilt', make: 3, spend: 9 }, { from: 'guilt', to: 'greed', make: 1, spend: 3 }]);   // düşük kademeden yükseğe
  assert.equal(plan({ ire: 8 }, ['greed'], true).ok, false);
});

test('eldeki üst kademe, alt kademeyi gereksiz yakmaz', () => {
  const r = plan({ paranoia: 2, greed: 6 }, ['paranoia', 'paranoia', 'ire'], true);
  assert.equal(r.ok, false);                       // Ire yok
  const r2 = plan({ paranoia: 2, greed: 6, ire: 1 }, ['paranoia', 'paranoia', 'ire'], true);
  assert.equal(r2.ok, true);
  assert.deepEqual(r2.steps, []);                  // Paranoia zaten elde, Greed harcanmaz
  assert.equal(r2.use.greed, undefined);
});

test('Potent duygular yükseltilemez: bench açıkken de stok yetmeli', () => {
  const recipe = ['melancholy', 'fear', 'despair'];
  const r = plan({ fear: 1, despair: 1 }, recipe, true);
  assert.equal(r.ok, false);
  assert.deepEqual(r.lack, { melancholy: 1 });
  assert.equal(plan({ melancholy: 1, fear: 1, despair: 1 }, recipe, true).ok, true);
  // çok Ire/Greed olsa da Potent üretilmez
  assert.equal(plan({ ire: 100000 }, ['melancholy', 'ire', 'ire'], true).ok, false);
});

test('Isolation (kademe 10) = 3^9 Ire', () => {
  assert.equal(ireEquivalent(['isolation']).ire, 19683);
  assert.equal(plan({ ire: 19683 }, ['isolation'], true).ok, true);
  assert.equal(plan({ ire: 19682 }, ['isolation'], true).ok, false);
  assert.deepEqual(ireEquivalent(['contempt', 'ire', 'guilt']), { ire: 4, potent: 1 });
});

test('arbitraj: etkin fiyat = min(piyasa, 3 x bir alt kademenin etkin fiyatı)', () => {
  const eff = effectivePrices({ ire: 1, guilt: 10, greed: 5 });
  assert.equal(eff.ire, 1);
  assert.equal(eff.guilt, 3);       // 10 yerine 3 Ire
  assert.equal(eff.greed, 5);       // 3 x 3 = 9 > 5
  assert.equal(eff.paranoia, 15);   // fiyatı yok: 3 x 5 ile edinilir
  assert.equal(effectivePrices({ greed: 5 }).ire, null);
  assert.equal(effectivePrices({ greed: 5 }).guilt, null);
  assert.equal(effectivePrices({ melancholy: 7 }).melancholy, 7);
});

test('maliyet: doğrudan, bench ile ve tasarruf', () => {
  const prices = { ire: 1, guilt: 10, greed: 5 };
  const c = cost(['guilt', 'greed', 'ire'], prices);
  assert.equal(c.direct, 16);
  assert.equal(c.best, 9);
  assert.equal(c.saving, 7);
  assert.deepEqual(c.viaBench, [true, false, false]);
  assert.equal(cost(['guilt', 'envy', 'ire'], prices).direct, null);      // Envy fiyatı yok
  assert.equal(cost(['melancholy', 'ire', 'ire'], { ire: 1 }).best, null); // Potent fiyatı yok
});

test('veri: 3 duygulu, bilinen kimlikler, tarifler benzersiz', { skip: !fs.existsSync(path.join(__dirname, '../data/anoints.json')) }, () => {
  const d = JSON.parse(fs.readFileSync(path.join(__dirname, '../data/anoints.json'), 'utf8'));
  const known = new Set(d.emotions.map(e => e.id));
  const seen = new Set();
  for (const n of d.notables) {
    assert.equal(n.recipe.length, 3, n.name);
    n.recipe.forEach(e => assert.ok(known.has(e), `${n.name}: ${e}`));
    assert.equal(n.requiresPotent, n.recipe.some(e => tierOf(e) === 0), n.name);
    assert.ok(!seen.has(key(n.recipe)), `aynı tarif: ${n.name}`);
    seen.add(key(n.recipe));
  }
  assert.ok(d.notables.filter(n => n.instillOnly).every(n => n.requiresPotent));
});

// Bağımsız doğrulama: küçük stoklarda her bench işlemini deneyen kaba-kuvvet aramasıyla plan() aynı sonucu vermeli.
test('plan() kaba-kuvvet aramasıyla uyumlu (rastgele stok ve tarifler)', () => {
  const tiers = TIERED.slice(0, 4);                       // ire, guilt, greed, paranoia
  const reachable = (stock, need, memo = new Map()) => {
    const k = stock.join(',');
    if (memo.has(k)) return memo.get(k);
    memo.set(k, false);
    let ok = need.every((n, i) => stock[i] >= n);
    for (let i = 0; i < 3 && !ok; i++) {                  // bir bench işlemi: 3x kademe i -> 1x kademe i+1
      if (stock[i] >= 3) { const s = stock.slice(); s[i] -= 3; s[i + 1] += 1; ok = reachable(s, need, memo); }
    }
    memo.set(k, ok);
    return ok;
  };
  let seed = 12345;
  const rnd = n => { seed = (seed * 1103515245 + 12345) % 2147483648; return seed % n; };
  for (let i = 0; i < 400; i++) {
    const stock = tiers.map(() => rnd(14)), recipe = [tiers[rnd(4)], tiers[rnd(4)], tiers[rnd(4)]];
    const need = tiers.map(t => recipe.filter(r => r === t).length);
    const expected = reachable(stock, need);
    const got = plan(Object.fromEntries(tiers.map((t, j) => [t, stock[j]])), recipe, true).ok;
    assert.equal(got, expected, `stok ${stock} tarif ${recipe}`);
  }
});
