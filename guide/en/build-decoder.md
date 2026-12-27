---
baslik: Build Decoder
ozet: Paste a Path of Building code; see why the build works, which item makes what possible and what breaks when a piece is removed.
sira: 7
esdeger: cozumleyici
---

## What is it for?

Path of Building calculates, the [Build Decoder](/en/build-decoder) explains. Paste the code of a build you like; the page shows its main chain, the job of every item and the pieces it cannot do without.

It produces no DPS, toughness score or price. Path of Building's own numbers are shown with their source when the code holds them.

## Importing a build

1. Copy the code in Path of Building 2 or choose the file.
2. Paste it in the box and press **Decode the build**.
3. If the code holds several stages, choose one from the list at the top. Each stage is read with its own gear, tree and skills. A code only holds the results of one stage; the others say "No calculated results are available for this stage".

You can also open a saved build or your own [Build Workshop](/en/build-workshop) link. The **Why does it work? Decode** button on the [Build page](/en/build) does the same.

We do not open pobb.in or poe.ninja links; copy the code from that page. Path of Exile 1 codes are not decoded. Anything missing from the code is not guessed, it is listed as missing.

## Reading the screen

- **Left:** character summary, items, skill groups and main damage candidates.
- **Middle:** the tabs. The **Beginner** view shows the tabs that help you learn, the first risks and the next step; the **Expert** view also opens Build DNA, Damage, Defence and Configuration.
- **Right:** the part you select on the left, in a list or in the graph. Why it matters, its dependencies, evidence, risks and alternatives always come in the same order. **Back to the summary** brings the short summary back.

Panels can be resized and closed. On a phone they become three tabs.

## Tabs

- **Overview:** the build in a few sentences, and common questions. Every sentence can open its proof.
- **Build DNA:** the identity of the build: play style, main damage, defence and resources.
- **Mechanics:** a graph of what depends on what. Click a box or the dot in the middle of an arrow to open its proof on the right; unrelated links fade. The buttons below filter links by type. Skills that run on their own inside a gem are drawn as "Triggered skill" in their own colour. In crowded builds support links open with their own button.
- **Gear:** the answer to "Why is this item here?" and what each line does.
- **Skills:** whether each support fits and whether it really works on your final damage. Its effect is written by class: direct damage, ailment, resource, defence or utility. "Does not fit" is only said when the game data holds an explicit rule; otherwise it says "uncertain".
- **Passive tree:** why a node may have been taken. The code does not hold the order, so we do not state one.
- **Damage** and **Defence:** which line belongs to which component; what refills your resources.
- **Configuration:** whether the assumptions switched on in Path of Building have a source in the build.
- **Rotation:** suggested use for maps and bosses. An arrow (↓) is drawn only when one step depends on another; "+" marks independent steps, "or" marks steps that replace each other.

## How is the main damage found?

No single sign decides. The skill selected in the code, the Full DPS mark, whether the skill deals damage itself, its supports and what your gear and passives invest in are read together. When the evidence is close, no single name is picked; the candidates are listed with their reasons.

Your own hits, your minions' hits and your totems' hits are kept apart. A skill inside a meta gem has its own row: you do not use it yourself.

## What if?

You can remove or change an item, skill, support, node or Ascendancy. The page lists direct and chain losses, lost number lines, what you gain (eased requirements included), lost immunities, broken skill links, new and higher requirements and what stays the same under separate headings with Before and After columns; headings with nothing in them are named in one line below. **Show the lost links in the graph** draws them in red. Switching a skill off and giving up the node or item that grants it are told apart: after the first you can switch it on again, after the second it is gone. When a meta gem goes, the skills inside it are counted as chain losses. It never makes up a new Life or DPS number. Trials run on a copy; the imported build does not change.

**Find alternatives** looks for other uniques that give the same mechanic and tells what is kept and what is lost. We have no price source, so we do not say which one is cheap.

## Comparing and sending to the workshop

**Compare** puts a second code, or another stage of the same code, side by side; you pick the stage of each side. It warns when the Configuration settings differ. It does not say which one is better.

**Send to the workshop** sends the whole build or a part of it to the [Build Workshop](/en/build-workshop). Your open build is kept. Before sending, the page lists what goes and what does not; afterwards it counts what really arrived. Jewels, flasks, charms, skills inside meta gems and Configuration go too. Path of Building's results do not.

## Trust marks

- **Stated in the game text:** the line behind it can be shown.
- **Inference backed by data:** it follows from reading several lines together.
- **Experimental, unverified:** it has to be tried in the game.
- **Missing data:** it is not in the code or in our data.
