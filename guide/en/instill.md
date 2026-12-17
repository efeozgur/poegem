---
baslik: Instilling Calculator
ozet: Liquid Emotion recipes for instilling notables on amulets, what you can craft with your stock, bench steps and cost.
sira: 7
esdeger: instill
---

## What is instilling?

In Path of Exile 2, instilling a **notable** from the passive tree onto an amulet takes **exactly 3 Liquid Emotions**, and **order matters**: `Ire → Greed → Greed` and `Greed → Ire → Greed` give different notables. The **Instilling** page ([open](/en/instill)) lists all the recipes and calculates with your stock.

## Emotion tiers

There are 10 tiers from low to high: **Ire** (1), Guilt, Greed, Paranoia, Envy, Disgust, Despair, Fear, Suffering, **Isolation** (10). At the forgemaster's bench (the **bench**), **3 identical emotions become 1 emotion of the next tier**. So tier *t* is worth **3^(t-1) Ire**; one Isolation is 19,683 Ire equivalents.

**Potent** emotions (Melancholy, Ferocity, Contempt) are outside this chain: they cannot be upgraded or made at the bench. They only appear in the recipes of notables that are not on the tree and are **obtained only by instilling**. **Ancient** emotions only work on Time-Lost jewels, not on amulets; that is why they are not in the recipes.

## Using the page

- **Your stock:** in the grid at the top every emotion has its icon, its in-game name and a **− / amount / +** box; write how many of each emotion you have. With **Use the bench** on, missing emotions are covered by upgrading lower tiers 3:1. **Hover over an icon** (tap it on a phone) and an info window opens: its name, tier, Ire equivalent, what it turns into at the bench, how many recipes it appears in and your stock.
- **Recipe cards:** the notable's name and effects are on the left, and the recipe's **3 emotions in order (icons numbered 1, 2, 3)** are on the right; hovering over the icons opens the same info window. If you entered stock, the card shows a **Craftable**, **Craftable with the bench** (the expandable **Bench steps** list from the bottom up, e.g. *6× Greed → 2× Paranoia*) or **Missing: …** badge.
- **Ire equivalent:** the raw cost of the recipe in terms of the bench. Potent emotions are counted separately.
- **Search and filters:** type a notable name or an effect. There are **Craftable only**, **Show instill-only notables**, **Hide Potent recipes** and sorting (name, Ire equivalent, market cost). The effect lines follow the language chosen with TR | EN at the top.
- **Slot simulator:** pick an emotion in each of three slots in order and see which notable comes out. Below it, the **other orders** of the same three emotions and the notables they give are listed.
- **Prices (optional):** enter a market price per emotion and a unit name. The calculator finds the cheapest way to obtain each emotion (*for tier t: the smaller of the market price and 3 × the cheapest price of the tier below*) and shows the recipes for which upgrading lower tiers is cheaper as **savings**. Prices are stored only in your browser; the site has no ready-made prices.

## Careful

> - **Corrupted, Mirrored and Sanctified** amulets cannot be instilled.
> - Instilling a notable you have **already taken** on the tree gives no extra effect.
> - An existing instill **cannot be removed**, only overwritten with a new recipe.
> - Class starting notables are not in the recipes.
> - In 1.0 emotions are not applied to Waystones (that was a 0.5.4 mechanic).

## Data and limits

The recipes come from Grinding Gear Games' official passive tree data (`poe2-skilltree-export`): **959 recipes**, 18 of which are obtained only by instilling (17 notables and **Zarokh's Gift**, a Sinister jewel socket). The bench (3:1), Potent and Ancient rules are not in the data; they rely on game guides, so verify in game if they change. The craftability calculation spends each emotion in a single place (the same stock is never counted twice).
