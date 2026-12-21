const test = require('node:test');
const assert = require('node:assert');
const { termsOf, search } = require('../web/treesearch.js');

const SYN = { can: ['life'], kritik: ['critical'], 'yakin dovus': ['melee'] };
const rows = [
  { id: '1', name: 'Heart Tissue', kind: 'notable', lines: [['8% increased maximum Life', '']] },
  { id: '2', name: 'Critical Damage', kind: 'small', lines: [['10% increased Critical Damage Bonus', '%10 artırılmış Critical Hasar Bonusu']] },
  { id: '3', name: 'Resolute Technique', kind: 'keystone', lines: [['Your Damage cannot be Critical', 'Hasarın Critical olamaz']] },
  { id: '4', name: 'Brute', kind: 'small', lines: [['10% increased Melee Damage', '']] },
];
const ids = q => search(rows, q, SYN).map(r => r.id);

test('tek harf aranmaz', () => assert.deepStrictEqual(ids('c'), []));
test('Türkçe kök oyun terimini bulur; "cannot" can sayılmaz', () => assert.deepStrictEqual(ids('can'), ['1']));
test('ad eşleşmesi önce, sonra keystone', () => assert.deepStrictEqual(ids('critical'), ['2', '3']));
test('Türkçe satırda aksansız arama', () => assert.deepStrictEqual(ids('artirilmis'), ['2']));
test('iki sözcüklü kök', () => assert.deepStrictEqual(ids('yakın dövüş'), ['4']));
test('her sözcük eşleşmeli', () => assert.deepStrictEqual(ids('kritik hasar'), ['3', '2']));
test('gösterilen satır ve vurgu aralığı', () => {
  const [hit] = search(rows, 'kritik', SYN);
  assert.strictEqual(hit.line.slice(...hit.marks[0]), 'Critical');
});
test('boş sorgu sözcüksüz', () => assert.deepStrictEqual(termsOf('  ', SYN), []));
