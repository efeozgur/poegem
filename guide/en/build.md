---
baslik: Build Viewer
ozet: Look through a ready-made build with a Path of Building 2 code: skills, items, passive tree and DPS on one page.
sira: 7
esdeger: build
---

## What is it for?

The **Build** page ([open](/en/build)) is for looking through a ready-made build: paste a Path of Building 2 code and the character opens on one page.

![Build viewer: summary and skill cards](build-ozet.webp)

## Where do I find a code?

1. Under **Looking for a build?** on the code screen, choose from pictures: first a class (and ascendancy), then in the tabs **Skills** (main or Spirit skill, support linked to the skill), **Passives** (passive, anoint, skill trait), **Items** (gear, weapon, weapon configuration, Squire, a specific base and mod) and **Limits** (level, Life, ES, EHP, DPS). Your choices collect at the bottom as tags; the **Search on poe.ninja** button turns them into poe.ninja's own address parameters and opens the list in a new tab. Exilepedia does not fetch data from poe.ninja. Filters are remembered in this browser and **Clear** resets them. poe.ninja ignores the maximum Life/ES/EHP and DPS limits if it does not accept them.
2. On the page of a character you like, copy the **Import code for Path of Building**.
3. Paste the code into the box; the build opens by itself. Your own Path of Building 2 code works too.

The **code itself** is needed, not a link. Exilepedia does not fetch data from poe.ninja. Path of Exile 1 codes are rejected.

## What is on the page?

- **Equip order:** below the gear, items are listed by required level; click one to open its card.
- **Author's note:** if the code carries PoB notes, they sit in a box you can open under the stage buttons.
- **Summary:** ascendancy, level, DPS of the main skill, Life, Energy Shield and passive points.
- **Character stats (next to the gear):** the main skill's DPS, speed and crit chance; Strength, Dexterity, Intelligence, movement speed, Life, Energy Shield, Runic Ward, Mana, Spirit, Armour, Evasion, block chance, resistances, EHP and max hit taken. Path of Building calculates them; if the PoB engine is unavailable the section is hidden.
- **Skills:** each skill's level in the code, its supports and DPS; the attributes needed are written above. Hover a gem or support for an info window; click to open its card.
- **Gear:** click an item to see its mods and a **Search on trade** link. Unique items are searched by name; for the others, items with half of the matched mods are enough. The number of mods that could not be added is shown. The league name is changed on the code screen. For an adjustable search see **Search for a similar item** below.
- **Passive tree:** a small tree map on the left (taken nodes in gold, ascendancy bottom left) and the keystone and notable list on the right. Nodes are drawn with their real icons. Drag the map, zoom with the **mouse wheel** (or **+ / −**), use **Show whole tree** to see all of it, **⛶** for a full-screen view (Esc to leave), and the button with the ascendancy's name to show or hide the ascendancy window; clicking a row marks the node on the map. The **search box** at the top left of the map works like the [passive tree search](/en/guide/tree). **Show on tree** opens the nodes on the [passive tree](/en/guide/tree) page (it asks first, because your current tree changes).
- **Ascendancy view:** click the Ascendancy window in the corner; it fills the map area and shows the node names. Nodes with a gold ring are taken, faded ones are not. **← Main tree** goes back.
- **Ascendancy choices:** nodes that ask you to "Select One" in game have their options listed below the map, in the same order as in game. The green **✓ Pick this** is what the build picked. If the build does not say, it tells you so; for older saves, loading the build code again is enough.

![Gear section](build-ekipman.webp)

![Passive tree map and list](build-pasif.webp)

## Moving around the page

The **section rail** on the right edge jumps to Summary, Skills, Gear and Passive tree (a bottom bar on phones). While you scroll, DPS, Life and Energy Shield stay under the top menu.

## Stages

The page shows only what is in the code: skills, supports, items and the passive tree are as the author set them. Exilepedia does **not** suggest stand-in supports, a taking order or estimates by level.

Some guide codes carry several **stages**. Then stage buttons appear at the top and the whole page (including DPS) shows the chosen stage; the last stage you looked at is remembered per build. Codes without stages (such as poe.ninja codes) hold only one moment of a character: what was used in between is not in them.

## Gem rules

A skill takes one support per category. Lineage and Spirit-reserving supports (e.g. Clarity) go on one skill per character. The same skill gem is added once (except Spectre and Companion), at most 9 skill gems by hand. The last two rules come from community guides.

## Search for a similar item

On items other than jewels, flasks and charms, the **⚙ Find similar** button opens a panel:

- Which of the item's stats to search (tick the box) and optionally a minimum value.
- How many of the ticked ones must match.
- **+ Add a stat**: stats that can roll on this item type, plus **total resistance, Life, Mana and Energy Shield**. Every result has the stats you add.
- **Max price:** listings up to this price. Pick the currency in the list next to it (**Exalted Orb** is selected at first); with **Any** the number counts as the Exalted equivalent. Picking a currency shows only items sold for it.
- **On a unique item** the panel looks for a **non-unique** one with its ordinary stats; effects only the unique has cannot be searched.
- **Required level at most:** only items usable at the level in the box are shown; untick it for no level limit. The box starts at the top of the stage name's level range if there is one, otherwise at the character level in the code.

**Search on trade** opens it on the trade site. Implicit and rune mods are not searched; the cheapest item comes first.

## How is DPS calculated?

The Path of Building calculation engine runs with the items, tree, jewels and settings inside the code. For this the code is sent to our server and is **not stored**. PoB does not calculate every effect; the number also depends on the settings in the program that made the code.

## Limits

> The code has no order for passives: the tree map and list show all nodes. Passives specific to the second weapon set are not shown.

The last build you opened is saved in your browser. Use **Open another build** to paste a new one.

## Saving builds

**Save** in the top bar stores the build under a name (up to 30). Open your saves with the **My builds** button in the top bar (they are also listed on the code screen): **Open**, **Rename**, **Delete**. Saves live only in this browser: they are not sent to the server, do not show on other devices and are lost if you clear browser data.
