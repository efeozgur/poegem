---
baslik: Build Planner
ozet: A six-screen wizard: character, skills, passive tree path, keystones, gear and the level plan; item and jewel suggestions.
sira: 7
esdeger: build
---

## Overview

The **Build** page lets you plan a character from scratch, level by level. The page is a six-screen **wizard**; each screen has a single decision:

1. **Character**: class and ascendancy.
2. **Skills**: skills, their roles and supports.
3. **Passive tree**: choose a priority, **Draw path**.
4. **Keystones**: optional keystone suggestions.
5. **Gear**: optional item preferences.
6. **Plan**: your level steps: passive tree, items, jewels, skills and notes.

The numbered **step indicator** at the top shows which screen you are on; completed screens show a ✓ and you can jump to any of them by clicking. At the bottom there are **← Back** and **Next** buttons; Next stays disabled until a class is chosen on the Character screen and at least one skill on the Skills screen (the reason is written beside it). The **summary chips** under the indicator (class, ascendancy, skill count, path status) and the **Clear** button on the right stay on every screen.

> **Note:** Your build is kept in your browser automatically, and when you come back to the page it opens on the screen where you left off. You can share the Build Planner by [publishing it](/en/guide/sharing); the passive tree and the gem setup can also be shared by link and code ([Sharing and Importing](/en/guide/sharing)).

## Start from an existing character

Instead of building from scratch you can take a real player's character and work on it. The box on the Character screen:

1. **Search on poe.ninja** opens the list filtered by your class, ascendancy and main skill in a new tab.
2. On the page of a character you like, copy the **Import code for Path of Building**.
3. Paste the code into the box and press **Import**. Your own Path of Building 2 code works too.

Class, ascendancy, level, skills and supports, the passive tree and the items come in; items are shown on the Plan > **Items** tab with trade search links. Good to know:

- Exilepedia does not fetch anything from poe.ninja; you copy the code yourself. The code is opened in your browser.
- The code has no order for passives: the order across level steps is an **estimate**, the last step is the character itself.
- Passives specific to the second weapon set are left out.
- Mods that cannot be matched to the item search are counted on the card.
- Importing replaces your current build (you are asked first). Items are not included in published builds.

## 1. Character

![Character screen: class cards and ascendancy options](build-karakter.webp)

Pick the class you will play from the cards. For **Ascendancy**, "Automatic (by your skills)" can stay selected; "Draw path" will then pick the ascendancy that suits your skills best. You can also choose one by hand now. **Build name** is optional.

## 2. Skills

![Skills screen: skill boxes, role menu and support slots](build-skill.webp)

This is the same editor as in Gem Setup ([Gem Setup](/en/guide/setup)): add skills, set levels and slots, socket supports, choose a goal and fill the empty slots with **⭐ Add the best**. The list is filtered as you search for skills. If you chose a **weapon** on the Character screen, of the skills that need a weapon only those usable with that weapon appear; those that need no weapon (spells etc.) are filtered by your class's attribute (Str / Dex / Int). Skills of your chosen weapon come first in the list; for traps choose **Dagger & Trap**. Skills that cannot be cut as a gem (those that come from a weapon, item or ascendancy) are hidden. The **Show all skills** box opens them all; next to one that doesn't fit, the reason is written.

> Limit: In PoE2 skill gems are not class-bound. The attributes of the classes were written by hand and are not verified against the game data.

### Support combinations

**🎲 Combinations** on a skill shows four sets: **Balanced**, **Damage**, **Ailment** and **Utility**. Identical sets are shown once. **↻ Another** produces a new set with supports different from that kind, and **Use this** sockets the set in place of the supports currently socketed. Nothing changes unless you press.

Sets and **⭐ Add the best** push supports socketed on your other skills to the back; a Lineage support is never suggested for a second skill. They are based on the game's recommendations and words in its texts, not a DPS calculation.

You do not have to build around a single skill. Each skill also has a **role** here; the first skill you add becomes the **Main skill**, and the following ones become **Side skills** (you can change this from the menu):

- **Main skill**: counted at full weight in the passive tree and item suggestions.
- **Side skill**: counted at half weight.
- **No damage**: not taken into account in the tree path or the item suggestions (e.g. an aura or a movement skill).

## 3. Passive tree

![Passive tree screen: priority cards and the Draw path button](build-agac.webp)

The **Priority** cards decide how much weight the passive tree path gives to defence: *Damage focused*, *Balanced* (recommended) or *Sturdy*. When you press **Draw path**, the site calculates a passive tree path for your skills and splits it into six level steps: **Lv 1-10, 11-20, 21-30, 31-50, 51-70, 71-90**. In each step, as many nodes are taken as the passive points you will have spent by that level (an approximate value from levels and quest rewards); ascendancy points are taken into account as well. Bonuses specific to a weapon (e.g. "with Quarterstaves") are taken only if one of your skills uses that weapon; traps and spells use no weapon. In the same way, bonuses that need minions do not count if you have no minion, and "spells that cost Life" bonuses do not count if your spells do not spend Life. If your main skill cannot critically hit (Controlled Destruction, Resolute Technique), critical bonuses are not taken. Skills that convert Physical damage to fire, cold or lightning also count for that type.

The result summary ("6 steps · 113 passive points · Infiltrator"), the ascendancy fit scores and the "Excluded" chips appear on this screen. If you don't want a node in a step, you exclude it with **✕** on the Plan screen; the path is redrawn without that node.

> **Limit:** The path is an **estimate**. Nodes are scored by skill tags and node texts; damage is not calculated. In our own measurement (Shadow with three trap skills) the planner's path reached roughly 67-97% of Path of Building's optimum; it does not promise the same result for every build.

Redrawing the path (or adding a keystone / socket) rebuilds the step cards, but **your notes, custom step names and the step skills you edited by hand are kept**; the note of a step that no longer matches is moved to another step and is not lost.

## 4. Keystones

![Keystones screen: suitable, depends and conflicting keystones, each with its cost](build-keystone.webp)

Keystones are powerful but **double-edged** nodes (they give something and shut something off). That is why the path planner does not take them on its own; you decide. The screen lists them in three groups according to your skills:

- **Suit your skills**: e.g. Avatar of Fire for a build that only deals fire damage.
- **Depends**: keystones we cannot judge from your skill data (such as those that depend on a defence strategy); their text and a short note are shown.
- **Careful: conflicts with your skills**: e.g. Resolute Technique when you have a crit goal (it shuts off crits).

Each row has the **extra passive point cost** ("33 extra passive points · covered at level 30"), **Add to path** and **Show on tree**. When you add it to the path, the path to the keystone enters the plan; that many points are taken from the budget and some of the plan's lowest-scoring nodes drop out. You undo an added keystone with **Remove from path** (on the step card or its chip).

> **Limit:** The rules are hand-written and not verified against Path of Building; "suits" or "conflicts" is only said in cases that can be measured. The "How is it calculated?" box explains the details.

## 5. Gear

![Gear screen: armour type, weapon, off-hand and league](build-ekipman.webp)

Here you choose under which conditions the item suggestions are searched:

- **Armour type**: Energy Shield (Int), Evasion (Dex) or Armour (Str). Some mods only roll on certain armour types.
- **Weapon**: default "By main skill": chosen from the weapon restriction on the skill's gem (a wand for spells). If your main skill is a trap (and you didn't choose a weapon on the character, or chose Dagger & Trap), the **Trap** weapon is searched for. If you like, you can pick one of 18 weapon types.
- **Off-hand**: automatic by weapon (bow: quiver, wand and sceptre: focus, one-handed weapons: shield, two-handed weapons and trap: none); or choose by hand.
- **League**: the league name on the trade site (e.g. `Conquerors of Wraeclast`). You need to update it in a new season.

This screen is optional; the settings are kept in your browser.

## 6. Plan

![Plan screen: level chips and the card of the selected step](build-plan.webp)

In the **timeline** at the top each level range is a chip. Selecting one opens the card of that step below it; you can change the level range and step name boxes, add a new step with **+ Step** and delete with **✕**. If ranges overlap or leave a gap, a warning appears under the timeline. The card has five sub-tabs:

### Passive tree

The larger nodes (notable, keystone, jewel socket) **newly taken** in that step compared with the previous step are listed with their descriptions and a reason such as "For your skills, it increases its damage". **✕** excludes that node and redraws the path. **Show on tree** opens all the nodes taken up to that step on the passive tree page.

### Items

![Items tab: slot cards, mods and Search on trade links](build-esya.webp)

When you press **Suggest items**, for the step's level the best **3 prefix and 3 suffix** mods for your skills are shown for **weapon, off-hand, helmet, body armour, gloves, boots, belt, rings and amulet**. For each mod the range of the highest tier that can roll at that level is written (e.g. `[19-35]`) together with its description.

**Search on trade** in each slot opens the official trade site **in a new tab**: it looks for items with at least 3 of the mods suggested for that slot and a required level **within your step's level range** (e.g. Lv 31-50). The site does not make requests to the trade site itself; the link is just an address.

> **Tip:** Item level and required level do not always overlap; if you get few results, widen the level range on the trade site. Don't forget to cap your resistances (75): the suggestion does not guarantee this.

### Jewels

![Jewels tab: regular and Time-Lost jewel mods, socket suggestions](build-mucevher.webp)

Jewels are socketed into the **jewel sockets** on the passive tree (there are 60 sockets in the tree in total). The tab shows:

- **Steps in which sockets are taken:** chips like "Lv 1-10: – · Lv 51-70: +1"; they say how many new sockets are taken in which level step.
- **Socket suggestions:** with a menu (1-20, default 5) you choose within **at most how many extra passive points** of your path sockets will be listed. Each row shows the name of the notable next to it, the extra point cost and which step's node it connects to. **Add to path** adds the socket and the path to it to the plan (the step in which it is taken shows in the chips), **Remove from path** undoes it, and **Show on tree** opens the path on the tree. At most 8 sockets can be added.
- **Suggest jewels:** for Ruby (Strength), Emerald (Dexterity), Sapphire (Intelligence), Diamond (any type) and **Time-Lost** jewels with a radius, the best **2 prefixes + 2 suffixes** for your skills (a rare jewel rolls at most 4 mods) and a **Search on trade** link. Jewels have no required level, so the search has no level range.
- **Unique jewels:** 13 unique jewels are listed with descriptions. The **Suitable** mark only appears where we can measure directly: **Prism of Belief** chosen with your main skill's name (+1 to +3 skill levels). The strength of the others is not calculated.

> **Limit:** The path planner does not take sockets, so a drawn path has no sockets; you add them yourself. The quality of the nodes around a socket or its radius is not scored; the suggestion is based on **cost** (extra points) only.

### Skills

A separate skill and support editor for that step. When you draw the path, the plan's skills are copied into every step with the gem level clipped to that step's level. If you change something in this tab, the step becomes **"edited by hand"**: even if you redraw the path, this step's skills are kept (but it does not pick up skills you add to the plan later). **Back to plan skills** refills the step with the plan's skills; **Copy the previous step's skills** brings in the previous step's skills.

### Notes

A free note field for that step ("what you take and why, when you move on").

### DPS estimate

The **DPS estimate** below the step card calculates the character at that step's level with the [Path of Building](https://github.com/PathOfBuildingCommunity/PathOfBuilding-PoE2) engine: the passive path, your skills, supports and an **item assumption**. The item assumption: every mod the site recommends at that level is on your weapon, armour and jewellery, with mid values; no jewels. If your real items are weaker the number will be lower too.

- Skills are shown **separately**, not summed. For some skills such as traps PoB gives no per-second value; **average damage per hit** is written instead.
- The **Enemy is frozen and ignited** box turns on bonuses that depend on those states.
- PoB does not calculate every effect (e.g. some ascendancy nodes) and the number has not been verified in game: use it to compare builds with each other.
- If the button does not appear, the calculation engine is switched off at the moment.

### Publish and share

**Publish and get a link** at the very bottom of the Plan screen turns your build into a short link anyone can open. Details: [Sharing and Importing](/en/guide/sharing).

## Clear

The **Clear** button at the top right asks for confirmation; if you confirm, the class, ascendancy, skills, steps, passive tree path, keystone and socket choices and the open item suggestions are all deleted at once and the wizard returns to the first screen. **It cannot be undone.** Your gear settings (weapon, league…) and your own tree on the passive tree page are not deleted.

> **Tip:** If you forget what to do on which screen, you can click the numbers in the indicator to go back to the start; no screen locks you in.
