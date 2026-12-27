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

## Gear Advisor

The aim is not to hand you an item list but to show how to choose items. At the top of the **Gear** tab is a summary of every slot: which item to start with, your resistances, and how you could spread the missing ones over the slots. Your goal, defence style and resistance targets are set here.

Clicking a slot opens five tabs:

- **Pick an item:** every unique and base item.
- **Unique suggestions:** only uniques that really touch your build. Each one lists its pros and cons, why to take it instead of a Rare, and when to switch to a Rare.
- **Rare item guide:** every mod that can appear on that item, in six classes: required, high priority, useful, situational, not needed, conflicting. Each line shows its reason, its tiers and the item level it needs. Add the ones you want to the **target item template**. Combinations that cannot exist on a real item give a warning.
- **Compare an item:** paste an item copied in game with Ctrl+C and see what you gain and lose against the current one. Lines we do not recognise are listed separately. A bad line that goes away counts as a gain, and a new one counts as a loss. Special mechanics you lose, changed requirements and anything that breaks in your build have their own headings.
- **Which item should you start with?** Problems that stop the build and unmet requirements come first, then empty slots, then items whose lines are wasted. Missing resistances go to empty slots first. A unique your build is based on is never suggested for replacement.
- **Which skill does a line work on?** Lines such as "Rain Skills" or "Melee Damage" are judged by the type the game data gives the skill. If a condition is not in our data, the result is marked as unverified.
- **Trade search:** a search on the official trade site built from the template. You can change the filters before searching, or copy them as a list.

> The template and the comparison never change your build. An item changes only when you press **Equip** or **Swap to this**. You can **lock** an item you want to keep; the other slots are then judged around it.

Enter your resistances under **Life and resistances** in the left panel for firmer advice. A value you leave empty is not counted as zero; it stays "unknown".

## Skills and supports

You can add up to 9 skills; give each one a role (main damage, boss, defence…). Drag a support onto the card or tap it. If you try one that does not fit, the reason is given with the support's own text. Two supports of one category, and supports a character can use only once, are blocked too.

Every support gets two separate answers: **does it fit** and **does it do anything**. The second one looks at the final damage of the skill after your items convert it. If your Fire damage turns into Cold, for example, a Freeze support works.

## The mechanic graph

Every box is a piece or a game event, every arrow is a link. Tap the dot in the middle of an arrow to open its reason, condition, the game text behind it and how sure we are. When the graph opens, every box fits on the screen. Zoom with the wheel, drag to move, or use **Full screen** (Esc closes it). The same links are also in the list below.

The border of a box tells its state: gold you have it, dashed blue only a suggestion, yellow conditional, red missing.

The symbol on an arrow tells the kind of link: produces, consumes, boosts, converts, triggers, requires, support link, conditional or incompatible. The buttons below the graph filter by kind. Selecting a box fades the unrelated links.

## Passive tree

Tap a mechanic above the map (such as Maximum Mana); nodes that touch it get a green ring. Distance is measured from your class start and the nodes you have taken. Suggestions come in four groups: helps right away, needs another mechanic, another build direction, and not for this build. The order depends on the useful lines and the points you would spend.

**Take** takes the shortest path; dropping a node also drops the ones that hung only from it.

## Saving and sharing

Your build is saved by itself, but **only in this browser** (30 builds at most). It is gone if you clear browser data or switch devices. **Share** puts the build inside the link; nothing is saved on the server. **Compare** shows two of your builds side by side.

## What it does not tell you

- It does not calculate DPS or a power score. "Compatible" means no conflict or gap was found; it does not mean the build is strong.
- Links are drawn from the game text by rules and were not tested one by one in game. What we are not sure of is marked **Experimental** or **Unverified**.
- It does not guess attributes or Spirit you did not enter; it says "unknown".
