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

- **How this build works:** the kind and damage of the main attack, how the skills feed each other (e.g. one grants Frenzy Charges, another spends them), support skills, defence, keystones, uniques and the author's note if there is one. It is derived from game data by rules; no AI is used and no judgement about strength or DPS is made.
- **Summary:** ascendancy, level, DPS of the main skill, Life, Energy Shield and passive points.
- **Skills:** the supports and DPS of each skill. Hover a gem or support for an info window (at the gem level used in the build); click to open its card.
- **Gear:** click an item to see its mods and a **Search on trade** link. Unique items are searched by name; for the others, items with half of the matched mods are enough. The number of mods that could not be added is shown. The league name is changed on the code screen. For an adjustable search see **Search for a similar item** below.
- **Passive tree:** a small tree map on the left (taken nodes in gold, ascendancy bottom left) and the keystone and notable list on the right. Nodes are drawn with their real icons. Drag the map, zoom with the **mouse wheel** (or **+ / −**), use **Whole tree** to see all of it, **⛶** for a full-screen view (Esc to leave), and the button with the ascendancy's name to show or hide the ascendancy window; clicking a row marks the node on the map. The **search box** at the top left of the map works like the [passive tree search](/en/guide/tree). A view you have zoomed or dragged stays put when the level changes. **Show on tree** opens the nodes on the [passive tree](/en/guide/tree) page (it asks first, because your current tree changes).

![Gear section](build-ekipman.webp)

![Passive tree map and list](build-pasif.webp)

## Moving around the page

The **section rail** on the right edge jumps to Summary, Skills, Gear and Passive tree (a bottom bar on phones). While you scroll, DPS, Life, Energy Shield and the level control stay under the top menu.

## Gear by level

The **Level** slider at the top drives the skills, the gear and the passive tree together. Skill cards show the highest gem level possible at that level; a skill you cannot get yet is dimmed with its approximate unlock level (estimated from its tier). The card shows only the supports you can use at that level. Levels are those from which the Uncut Support Gem of that tier drops (I: 1, II: 16, III: 33, IV: 45, V: 55; Lineage ones at their drop level). If the higher version is not available yet, the lower one is shown with **↓**; if there is no version at all, a compatible stand-in from the game's recommendations is added with a **suggested** badge (not a power calculation). The final build's supports are listed with their levels at the bottom of the card.

Change the level with the slider or the **− / +** buttons. Enter the passive points you got from bosses and quest rewards in the **Passive points from bosses** box and the tree shows that many more nodes. Level and points are remembered per build. Below the final level a skill has 2 support sockets; further ones are dimmed under the **Jeweller's Orb** they need. Only supports matching your class's attribute are shown, with the attribute required.

## Gem rules

A skill takes one support per category. Lineage and Spirit-reserving supports (e.g. Clarity) go on one skill per character. The same skill gem is added once (except Spectre and Companion), at most 9 skill gems by hand. The last two rules come from community guides.

## Search for a similar item

On items other than jewels, flasks and charms, the **⚙ Search a similar one for Lv ..** button opens a panel:

- Which of the item's stats to search (tick the box) and optionally a minimum value.
- How many of the ticked ones must match.
- **+ Add a stat**: stats that can roll on this item type, plus **total resistance, Life, Mana and Energy Shield**. Every result has the stats you add.
- **Max price:** listings up to this price. Pick the currency in the list next to it (**Exalted Orb** is selected at first); with **Any** the number counts as the Exalted equivalent. Picking a currency shows only items sold for it.
- **On a unique item** the panel looks for a **non-unique** one with its ordinary stats; effects only the unique has cannot be searched.
- Whether to show only items usable at that level.

**Search on trade** opens it on the trade site. Implicit and rune mods are not searched; the cheapest item comes first.

A PoB code holds only one moment of a character: the items used in between are not in it. Some codes made by guide authors carry several **stages**; then stage buttons appear at the top and the whole page (including DPS) shows the chosen stage. poe.ninja codes have a single stage.

When stage names carry a level range (such as "Level 1–10"), the **Level** slider picks the stage too: while dragging only the number changes, and the stage opens when you let go. A stage button sets the level to the top of its range. Staged builds show the author's skills and supports as they are, with no suggestions; a support that may not be available yet at that level is marked **~Lv**.

## How is DPS calculated?

The Path of Building calculation engine runs with the items, tree, jewels and settings inside the code. For this the code is sent to our server and is **not stored**. PoB does not calculate every effect; the number also depends on the settings in the program that made the code.

## Limits

> The code has no order for passives: the node order of the **Level** slider is only an estimate. Passives specific to the second weapon set are not shown.

The last build you opened is saved in your browser. Use **Open another build** to paste a new one.

## Saving builds

**Save** in the top bar stores the build under a name (up to 30). Open your saves with the **My builds** button in the top bar (they are also listed on the code screen): **Open**, **Rename**, **Delete**. Saves live only in this browser: they are not sent to the server, do not show on other devices and are lost if you clear browser data.
