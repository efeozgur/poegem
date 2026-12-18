// poe.ninja bağlantı üretici (web/ninja.js). Çalıştır: node --test tests/ninja.test.js
const test = require('node:test');
const assert = require('node:assert');
const Ninja = require('../web/ninja.js');
const params = u => Object.fromEntries(new URL(u).searchParams);

test('kullanıcının örnek bağlantısı', () => {
  const u = Ninja.url({ league: 'Conquerors of Wraeclast', anointed: ['Honed Blade'], passives: ['Point Blank'], traits: ['Physical'], skills: ['Freezing Mark'] });
  assert.ok(u.startsWith('https://poe.ninja/poe2/builds/conquerorsofwraeclast?'));
  assert.deepEqual(params(u), { anointed: 'Honed Blade', keypassives: 'Point Blank', traits: 'Physical', skills: 'Freezing Mark' });
});
test('çok değer virgülle, boşluk + ile', () => {
  const u = Ninja.url({ league: 'x', skills: ['Freezing Mark', 'Herald of Ice'] });
  assert.ok(u.includes('skills=Freezing+Mark%2CHerald+of+Ice'));
});
test('linkedgems anahtarında %20, yalnız seçili skill için', () => {
  const u = Ninja.url({ league: 'x', skills: ['Herald of Ice'], linked: { 'Herald of Ice': ['Elemental Armament II'], 'Başka': ['Gem'] } });
  assert.ok(u.includes('linkedgems-Herald%20of%20Ice=Elemental+Armament+II'));
  assert.ok(!u.includes('Ba%C5%9Fka'));
});
test('slot bazlı taban ve mod, # ve % kodlanır', () => {
  const u = Ninja.url({ league: 'x', baseSlot: 'Weapon', bases: ['Warmonger Bow'], mods: ['#% increased Physical Damage'] });
  assert.ok(u.includes('itembasetypes-Weapon=Warmonger+Bow'));
  assert.ok(u.includes('itemmods-Weapon=%23%25+increased+Physical+Damage'));
});
test('weaponmode ve squireitems', () => {
  const u = Ninja.url({ league: 'x', weaponmode: 'Bow / Quiver', squire: ['Rare Boots'] });
  assert.ok(u.includes('weaponmode=Bow+%2F+Quiver') && u.includes('squireitems=Rare+Boots'));
});
test('aralıklar: boş atlanır, 0 yazılır', () => {
  const p = params(Ninja.url({ league: 'x', levelMin: '90', lifeMin: '', esMin: 0, ehpMin: '1000' }));
  assert.deepEqual(p, { 'min-level': '90', 'min-energyshield': '0', 'min-ehp': '1000' });
});
test('lig kodları', () => {
  assert.equal(Ninja.league('Conquerors of Wraeclast'), 'conquerorsofwraeclast');
  assert.equal(Ninja.league('HC Conquerors of Wraeclast'), 'conquerorsofwraeclasthc');
  assert.equal(Ninja.league('SSF Conquerors of Wraeclast'), 'conquerorsofwraeclastssf');
  assert.equal(Ninja.league(''), 'standard');
});
test('filtre yoksa yalın adres; sayaç', () => {
  assert.equal(Ninja.url({ league: 'Standard' }), 'https://poe.ninja/poe2/builds/standard');
  assert.equal(Ninja.count({ cls: 'Witch', skills: ['A', 'B'], levelMin: '90' }), 4);
});
