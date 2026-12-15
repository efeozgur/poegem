"""Bir skill için support uygunluğu: oyunun önerisi ve benzer skill'lerin önerileri.

Yüzde = hedef skill'e etiketçe en çok benzeyen K skill'in (yalnız oyunun önerisi olanlar, kendisi hariç),
o support'u uyumlu listesinde tutanları içinde oyunun onu önerenlerin ağırlıklı payı (ağırlık = benzerlik²).

Neden bu: oyunun kendi önerisi dışında elimizde güçlü bir sıralama sinyali yok. "Birini dışarıda bırak"
sınamasında (her skill sırayla gizlenip önerileri tahmin edildi) bu oran önerileri AUC 0,88 ile ayırdı
(rastgele 0,50) ve kalibre çıktı: yüzde %30-40 olan çiftlerin gerçekte %35'i, %50-60 olanların %56'sı,
%70-80 olanların %77'si oyunca önerilmiş (az örnekli uçlar için küçük bir yumuşatma var, aşağıda). DPS ya da verim ölçmez; yalnızca "oyun benzer durumlarda bunu
önerir mi" sorusunu cevaplar.
"""
NEIGHBORS = 50
# Az komşunun bir support'u uyumlu listesinde tutması payı uç değerlere (%0 / %100) iter; payı genel önerilme oranına
# doğru küçük bir ağırlıkla çekeriz. 0,5: en yüksek kutuların kalibrasyonunu düzeltti (%90-99 kutusu gerçekte %77 -> %95).
SMOOTHING = 0.5


def similarity(a, b):
    return len(a & b) / len(a | b) if a | b else 0.0


class Fit:
    def __init__(self, gems):
        skills = {i: g for i, g in gems.items() if not g['support']}
        self.tags = {i: frozenset(g['tags']) for i, g in skills.items()}
        self.compatible = {i: frozenset(g.get('supports') or []) for i, g in skills.items()}
        self.recommended = {i: frozenset(g.get('recommended') or []) for i, g in skills.items()}
        # Komşu olabilecekler: oyunun önerisi olan skill'ler.
        self.pool = sorted(i for i, r in self.recommended.items() if r)
        recommended = sum(len(self.recommended[i]) for i in self.pool)
        compatible = sum(len(self.compatible[i]) for i in self.pool)
        self.base = recommended / compatible if compatible else 0.0  # genel önerilme oranı (~%8)
        self.cache = {}

    @property
    def ready(self):
        """Öneri verisi yoksa (eski gems.json) yüzde üretilmez."""
        return bool(self.pool)

    def neighbors(self, skill_id):
        """En benzer skill'ler: [(benzerlik, kimlik)], benzerliği azalan, eşitlikte kimliğe göre (deterministik)."""
        tags = self.tags[skill_id]
        found = sorted(((similarity(tags, self.tags[j]), j) for j in self.pool if j != skill_id), key=lambda x: (-x[0], x[1]))
        return found[:NEIGHBORS]

    def percent(self, skill_id):
        """{support kimliği: tamsayı % 0-100} — skill'in uyumlu her support'u için. Sonuç önbelleğe alınır."""
        if skill_id not in self.cache:
            neighbors = self.neighbors(skill_id)
            result = {}
            for support in self.compatible[skill_id]:
                total = agree = 0.0
                for sim, other in neighbors:
                    if support in self.compatible[other]:
                        weight = sim * sim
                        total += weight
                        if support in self.recommended[other]:
                            agree += weight
                result[support] = round(100 * (agree + SMOOTHING * self.base) / (total + SMOOTHING))
            self.cache[skill_id] = result
        return self.cache[skill_id]
