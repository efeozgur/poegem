---
baslik: Build Workshop
ozet: Bring your character, items, skills and passives together on one screen; see what the pieces do together and what is missing.
sira: 7
esdeger: atolye
---

## What is it for?

[Build Workshop](/en/build-workshop) is where you put your own build together. It does not show ready-made builds. After every choice it reads the game texts again and the panel on the right tells you what works, what is missing and what conflicts.

A half-finished build is analysed too. Even a weapon alone gets you suggestions.

On an empty build you choose where to start: your weapon, your skill, your play style, a unique item or an Ascendancy. Your class stays empty until you pick it.

## Reading the screen

| Part | What is there? |
| --- | --- |
| Left | Class, Ascendancy, level, attributes, Spirit, both weapon sets and worn items |
| Middle | Overview, Mechanics, Skills, Passive tree, Equipment and Rotation tabs |
| Right | Live analysis: the result of your last change first (affected skills, gains, losses, new risks), then what to solve first, then unknowns, strengths and opportunities |

With a rule such as Chaos Inoculation, the Overview collects the maximum Life lines that do nothing in a separate warning and does not count them as defence.

A card has two separate verdicts. **Mechanical compatibility** says whether the Keystone works together with your build. **What it adds to your build** says whether it really gives you anything. They are not the same: with a single Curse, room for one more is compatible but brings no benefit.

When you take a Keystone, the skills it turns off are not deleted; they are marked **Cannot be used right now** and their supports count as idle. Drop the Keystone and everything returns. The **Result of your last change** box on the right sums up what came, what went and which item priorities moved.

To see a skill's cost, enter its **Gem level** on the Skills tab. Without a level, neither the cost nor the number of uses is worked out; the "≈" sign marks an estimate.

Drag the line between panels to change their width, or close them with the arrows. On a phone the three panels become three tabs.

The **Beginner** view tells you the next step and shows less. The **Expert** view opens the original game text, the stages of damage conversion and what each link rests on. Switching views does not change your build.

## Closing the gaps

Next to every gap there is a **Find items**, **Find passives**, **Find supports** or **Find skills** button. The list shows real pieces that touch that gap, with their game text. **Try** shows what would change before you add one.

For Mana and Life we name how the source works: regeneration, Leech, on hit, on kill, flask, Recoup or conditional. Maps and a lone boss are judged separately. Mana gained on kill does nothing against a lone boss. Having a source does not mean the cost is covered; we do not calculate the amount.

## Picking items

- Tap a slot. Search by name or mod, filter uniques and base items.
- **Paste your item** adds an item you copied in game with Ctrl+C, with its own values.
- The "What changes if you equip it?" box shows what you gain, what you really lose, new risks, and higher and eased requirements before you equip it. Gaps you already had are listed under "Gaps that stay the same"; they do not count as a loss.
- Under the item, the line that makes it special is explained: what it does, what strengthens it, when it is weak.

### Does this item work in my build?

Before an item is suggested or compared, we check: its requirements, the weapon your skill needs, the lines that forbid something, your Keystones, your mechanic chains, resources such as Spirit, Mana and Life, and your defences. Damage comes last.

- **Compatible:** no line of it conflicts with your build.
- **Conditionally compatible:** it has a requirement such as level or attributes, or it removes one of your defences.
- **Partly incompatible:** your main skill works, but another skill, a chain or a defence is lost. For example, if you cannot Freeze there is no Shatter, and Herald of Ice does not trigger.
- **Incompatible:** your main skill cannot be used with this item, or deals no damage at all. Such an item is never suggested in any list and its damage is not compared.
- **Could not be verified:** the item has a restriction whose effect we cannot read for certain.

The base item's own lines count too. The Trarthan Cannon base, for example, carries "Cannot load or fire Ammunition": skills that load bolts, such as Glacial Bolt, cannot be used with any copy of that base, while Grenade skills can.

Items that do not fit are hidden from the list. Type the name or choose "Show the ones that do not fit" to see them with the reason. The trade link of a Rare search leaves out items carrying a line that turns off your main skill.

## Gear Advisor

The aim is not to hand you an item list but to show how to choose items. At the top of the **Gear** tab is a summary of every slot: which item to start with, your resistances, and how you could spread the missing ones over the slots. Your goal, defence style and resistance targets are set here.

Clicking a slot opens five tabs:

- **Pick an item:** every unique and base item.
- **Unique suggestions:** only uniques that really touch your build. Each one lists its pros and cons, why to take it instead of a Rare, and when to switch to a Rare. The list is split into groups: **Usable now** (you can equip it and it fits your main skill), **Usable later** (it fits, but your level or attributes are too low; what is missing is written as "Required level: 75/70" or "Missing Strength: 24"), **Incompatible** (it turns off your main skill or a mechanic you use; it also says which other mechanics it would work with). If one of your numbers is missing, the item waits under **Not certain**.
- **Rare item guide:** every mod that can appear on that item, in six classes: required, high priority, useful, situational, not needed, conflicting. Each line shows its reason, its tiers and the item level it needs. Add the ones you want to the **target item template**. Combinations that cannot exist on a real item give a warning.
- **Compare an item:** paste an item copied in game with Ctrl+C and see what you gain and lose against the current one. Lines we do not recognise are listed separately. A bad line that goes away counts as a gain, and a new one counts as a loss. Special mechanics you lose, changed requirements and anything that breaks in your build have their own headings.
- **Which item should you start with?** Problems that stop the build and unmet requirements come first, then empty slots, then items whose lines are wasted. Missing resistances go to empty slots first. A unique your build is based on is never suggested for replacement.
- **Which skill does a line work on?** Lines such as "Rain Skills" or "Melee Damage" are judged by the type the game data gives the skill. If a condition is not in our data, the result is marked as unverified.
- **Trade search:** a search on the official trade site built from the template. You can change the filters before searching, or copy them as a list. **Only items I can equip** adds your level, Strength, Dexterity and Intelligence as upper limits; you can turn each one off. An attribute you have not entered adds no filter. Attributes given by the item now in that slot are taken off, and the new item's own attributes do not count.

> The template and the comparison never change your build. An item changes only when you press **Equip** or **Swap to this**. You can **lock** an item you want to keep; the other slots are then judged around it.

Enter your resistances under **Life and resistances** in the left panel for firmer advice. A value you leave empty is not counted as zero; it stays "unknown".

### Items for your level

If the build you loaded is made for level 97 and you are level 20, you cannot wear those items. Enter your level in the **Your current level** box at the top of the **Gear** tab and press **Find items**. For each slot you get:

- **Similar uniques you can wear:** those not above your level that share the useful lines of the original item.
- **Lines to look for at this level:** the original item's lines at the best tier for your level. Untick what you do not want. When a line gives several resistances at once and cannot appear on a Rare item, the resistances are searched one by one.
- **Search on trade:** opens the official trade site for items that have at least half of the ticked lines and do not exceed your level. If nothing comes up, **Search wider** ignores the values and one line is enough.
- **Suitable bases**, lines that become available later and lines you can never find on a Rare item.

The same box is in the **Gear** tab of the Build Decoder. In the build viewer, the **Find items for my level** button takes you there. Check the attribute requirement before you equip; we do not know your attributes at that level.

## Skills and supports

You can add up to 9 skills; give each one a role (main damage, boss, defence…). Drag a support onto the card or tap it. The list shows the game text of every support; point at one with the mouse for all details. Under a socketed support you see its text and numbers, and pressing its name opens the gem card. If you try one that does not fit, the reason is given with the support's own text. Two supports of one category, and supports a character can use only once, are blocked too.

Every support gets two separate answers: **does it fit** and **does it do anything**. The second one looks at the final damage of the skill after your items convert it. If your Fire damage turns into Cold, for example, a Freeze support works.

### Skills for your level

If the main skill of the build unlocks at level 42 and you are level 20, this box tells you what to do. In the box at the bottom of the **Skills** tab enter **your current level** and **the weapon you hold now**, then press **Find skills**. If you choose no weapon, the build's weapon type is used and the screen says so.

- **You can use these now:** the unlocked skills and the supports you can already socket into them.
- **You cannot use these yet:** when each one unlocks and the most similar skills to use until then. You see why a skill is similar and what it lacks.
- **Not needed for now:** skills that only prepare something for a skill you cannot use yet.
- **When to switch:** at which level to move to which skill and which support to socket.

Weapon, off hand, level, attributes, Spirit and preconditions (a Charge, for example) are checked one by one for every skill: ✓ met, ✗ not met, ? unknown. A skill that fails a requirement is not suggested as a substitute. Enter your attributes and Spirit to clear the question marks. Options that need another weapon are kept apart.

> A suggestion means "most similar", not "most damage".

## The mechanic graph

Every box is a piece or a game event, every arrow is a link. Tap the dot in the middle of an arrow to open its reason, condition, the game text behind it and how sure we are. When the graph opens, every box fits on the screen. Zoom with the wheel, drag to move, or use **Full screen** (Esc closes it). The same links are also in the list below.

The border of a box tells its state: gold you have it, dashed blue only a suggestion, yellow conditional, red missing.

The symbol on an arrow tells the kind of link: produces, consumes, boosts, converts, triggers, requires, support link, conditional or incompatible. The buttons below the graph filter by kind. Selecting a box fades the unrelated links.

## Passive tree

Tap a mechanic above the map (such as Maximum Mana); nodes that touch it get a green ring. Distance is measured from your class start and the nodes you have taken. Suggestions come in four groups: helps right away, needs another mechanic, another build direction, and not for this build. The order depends on the useful lines and the points you would spend.

**Take** takes the shortest path; dropping a node also drops the ones that hung only from it.

### Taking a path or many passives at once

You can copy the tree of an existing character without clicking every passive:

| What you do | What happens |
| --- | --- |
| Shift + hover | The shortest path to the target shows in light blue, with its cost, your points left, the summed lines and the estimated change of the hit. Nothing is taken. |
| Shift + click | Takes that whole path |
| Shift + drag | Puts the passives in the area into a temporary selection (purple) |
| Ctrl + click | Adds one passive to the selection or removes it (⌘ on a Mac) |
| Drag | Pans the map |

- **The temporary selection is not part of your build.** Below the map you compare what you selected; the extra passives needed to connect it and their points are listed apart. **Apply selection** takes them all together.
- **Drop** shows its effect first: passives that lose their connection (red), points you get back, lines you lose, mechanics that break and the change in damage. Nothing goes until you confirm.
- Taking many and removing many are each one **Undo** step.
- **Points:** fill in "Passive points" on the left to see what is left; a path over that budget is not applied. If you leave it empty, what is left stays "unknown". Ascendancy points are counted apart.
- **Ascendancy view:** click the Ascendancy window in the corner; it fills the map area and shows the node names. Nodes with a gold ring are taken, faded ones are not. **← Main tree** goes back.
- **Ascendancy choices:** nodes that ask you to "Select One" in game have their options listed below the map, in the same order as in game. The green **✓ Pick this** is what the build picked. If the build does not say, it tells you so; for older saves, loading the build code again is enough.
- **Weapon sets:** passives from a code that belong to one set are counted apart. Passives you add are shared, so their path never goes through passives bound to one set.
- **The damage estimate** is the average of one hit, not DPS. Conditional lines are not in the number.
- On a phone, press **Multi-select mode** or **Path mode** and tap passives.

## Keystone Advisor

In the Passive tree tab, switch to **Keystone Advisor**. A Keystone is a large passive that changes one of the rules of your build: it gives something and asks a price. Each card shows what you gain, the price, any missing condition and how many extra points it needs.

- **Directly compatible:** its important conditions are met and it keeps the core mechanics of your build.
- **Conditional:** could be useful, but a condition is missing or unverified, or its effect is generic.
- **Another direction:** you would have to rebuild around it; it is not a simple upgrade.
- **Conflicting:** it stops something your build relies on.
- **Not enough data:** the information needed to decide is not in your build. The card says what is missing.

Using a mechanic is not enough by itself. Wearing armour with Energy Shield, for example, does not make Chaos Inoculation a fit: until you enter the amount, the Keystone stays **Conditional**. Enter your Life, Energy Shield and Mana in the left panel for a firmer answer.

The details sort the conditions under five headings: **Required** (what the text asks for), **Suggested investment** (the resource you need enough of), **Possible supporting mechanic** (none is required), **Alternative solution** and **Forbidden mechanic**.

**Try in my build** shows, before you add anything, what you gain, what stops, which skills and supports turn off, which links break as a result, which item lines and passives do nothing, and which problems you have to solve; your build stays the same. **Add to plan** marks the Keystone: it is saved and shared, but counts for nothing until you really take the passive. **Show in the passive tree** marks the way on the map; next to the shortest way you also get one that passes more useful passives for a few extra points, if there is one.

**Create a build around this Keystone** answers ten questions (mechanic, skills, weapons, uniques, Rare mods, Ascendancies, notables, resources, defence, obstacles) and opens a separate build with your picks. Your open build is not touched.

> Once you take a Keystone, the mod priorities in the Gear Advisor change too. Items you locked are left alone; you are only told about a conflict. No DPS or toughness numbers are calculated.

## Damage Advisor

The **Damage** tab answers "why is my damage low?". It has seven topics:

- **Where does my damage come from?** The hit of the projectile, its explosion and the Poison it leaves are separate cards. An increase can affect one and not another. If a part only happens when you play it right, the card says **How to land it**; for Snipe: freeze first, hold the key, release at the right moment.
- **What limits my damage?** A weak weapon base, a gem level you have not entered, nothing against boss resistance and similar reasons.
- **My mechanic chains:** which skill creates which state, who uses it and where the damage comes out. A broken link is named.
- **My current damage multipliers:** which layer each line goes into. Increased lines add up; each More multiplies on its own.
- **Damage chances I am not using** and **Priority upgrades:** only options that affect the real parts of your build, with their condition, cost and whether they help on bosses or in maps. For passives you see what the target itself adds, what the path adds and the total points; if the start of the path is more efficient, stopping there is suggested.
- **Simulation and comparison:** try a support, weapon, gem level, Rare mod, skill, passive or Keystone. Nothing is saved until you press **Apply to the build**, and **Undo** works afterwards.

The numbers are **the average of one hit, not DPS**. Enemy resistance and armour, hits per second and how long conditions stay active are not included. Without a gem level there is no number. Minion damage cannot be calculated either; the card says why. If a number rests on an assumption, it is marked as an **Estimate**.

**Where does the level come from?** A skill triggered by a support (such as the Ice Fragments of Splintering Ice) copies the level of the gem it is socketed in. A skill granted by an item uses the level in the item's line, and one granted by a passive uses your character level.

**Skills you cannot use** stay in your build but deal no damage, make no chains and do not affect suggestions. If the weapon, level, attributes or Spirit are not enough, the reason is written under **Where does my damage come from?**. With **Turn off** in the Skills tab you can also switch a skill off without deleting it.

### Maps, Rare enemies and bosses

At the top of the Damage tab you pick the fight: **Map clearing**, **Rare enemy** or **Boss damage**. The same buttons in the live analysis bring you here. For a Rare enemy or a boss, everything is worked out for a single target:

- **What limits your damage:** what to do first, then the reasons your damage is low on one target. Each multiplier and the enemy's defences are listed separately.
- **Skill combinations:** a skill is suggested only if its text uses a state your build creates, or if it helps your main skill. Its conditions and the order to use it on a boss are next to it.
- **Supports:** how the supports you use, and those you could use, affect one target. What is good in maps can be bad on a boss.
- **Map or boss?** What lines such as On Kill, Pierce and additional projectiles do against one enemy.
- **Fight conditions:** states such as a Frozen enemy, your number of Charges or enemies already Pierced. Only states your build asks about appear, and all start off. A condition you turn on is calculated as if it held all the time, and the result becomes **Conditional**.
- **Your damage by situation:** the boss close or further away, alone or with one enemy in front. These results are not added together.
- **Item** and **Passive points:** lines to look for in each slot, and routes that fit your points.
- **Simulation:** **Try in the simulation** under a suggestion works the change out on a copy of your build. The damage parts, conditions and order of use of a skill you add are shown separately.

Every result says how reliable it is: **Verified calculation**, **Estimate with assumptions**, **Conditional**, **Cannot be calculated** or **Incompatible**.

**Repeat is not a multiplier.** Each Repeat makes the use 5% longer and not every Repeat has to land, so the lowest and the highest value are given together.

The **assumed enemy** is an assumption; we do not know the real values of each boss. You can change its level, resistances and armour.

**The number of projectiles does not multiply boss damage.** Only one projectile of a volley can hit each target. An Ice Shot with three arrows does not hit a boss three times as hard.

"Per second if you never stop hitting" assumes you never stop. Channelled, pulsing and minion skills get no such number; the missing information is named. Conditional lines are not part of the number.

> The Expert view opens the steps of the calculation, the rules used and their sources.


### Do you need the resource?

Not every skill that mentions Frenzy Charges needs them. The site reads the whole sentence:

- **Required:** without the resource you cannot use the skill. You get a warning when nothing in your build makes it.
- **Optional:** the skill spends it for an extra effect when you have it, and works without it.
- **Skips the cooldown:** the skill works on its normal cooldown; spending the resource lets you use it again without waiting. Example: Ice-Tipped Arrows and Frenzy Charges.
- **Damage condition:** it only deals more damage to enemies in that state.
- **Unverified:** the text does not say whether it is required.

The interval of the skill that gives the resource and extra Charge chances such as Charge Profusion II are listed under the note. How much more often you can use it changes with how you play, so we give no exact frequency or damage gain.

## Saving and sharing

Your build is saved by itself, but **only in this browser** (30 builds at most). It is gone if you clear browser data or switch devices. **Share** puts the build inside the link; nothing is saved on the server. **Compare** shows two of your builds side by side.

## What it does not tell you

- It does not calculate DPS or a power score. "Compatible" means no conflict or gap was found; it does not mean the build is strong.
- Links are drawn from the game text by rules and were not tested one by one in game. What we are not sure of is marked **Experimental** or **Unverified**.
- It does not guess attributes or Spirit you did not enter; it says "unknown".
