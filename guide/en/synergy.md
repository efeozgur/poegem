---
baslik: Skill Synergy
ozet: Which skill or support freezes, ignites or grants charges and which one uses it; gem search and gems that complement each other.
sira: 6
esdeger: sinerji
---

## What is it for?

Some skills **create** a state (freeze, ignite, shock, grant charges) and some **consume** that state or get stronger in it. Example: **Freezing Trap** freezes, and **Concussive Trap** consumes the freeze and makes an ice explosion.

## The Synergy page

The **Synergy** page ([open](/en/synergy)) opens with a question: what do you want to do? Three cards take you to the right tab: **find a gem's partners**, **check your combo**, **see the big picture**. The fourth tab, **Tag table**, is for advanced use. Under every tab a one-line "What am I looking at?" note explains it. The **ℹ** button in the header opens the **How to read this page?** panel at the bottom (it always starts closed). Your selection is kept in the address bar; use **Copy link** to send it to someone.

### Overview

For every state, bars and a "14 create · 9 use" text show how many gems **create** it (gold; the faded part is by damage type only) and how many **use** it (blue). Gaps get a red **no creator / no user** badge (e.g. no gem text uses Poison). Click a row to see the gems; click a gem to see its web.

![Synergy map](sinerji-harita.webp)

### Gem partners

Pick a skill or support on the left (search by name, effect or tag; the **Skill / Support** buttons and the state list narrow it). With nothing picked you get big example cards and a **Random gem** button. Once picked, a summary such as "32 gems prepare this · 5 gems benefit from this" sits on top of the graph: **what sets it up on the left**, your gem in the middle and **what benefits from it on the right**; the round nodes are states.

- Hover a gem to highlight its path; **click** it to read why the two are linked, in one sentence with the lines from the game.
- **Put … in the centre** in that box opens that gem's web; **← Back** at the top returns. **+N more** opens the **Show the full list** section underneath (it starts closed).
- A red dashed line is a state the support **blocks**, a faint line comes from damage type only.
- Between a skill and a support only **compatible** ones are listed.
- On a phone the graph is stacked from top to bottom.

![Gem web](sinerji-ag.webp)

### Combo check

A 1-2-3 step strip (add skills, socket supports, read the result) guides you; with an empty combo you can start from the **Quick start** cards. Add up to 6 skills from the left; supports are socketed into a compatible skill (5 slots each). On the right you get:

- A one-sentence result such as "2 of 3 needs are met", with a bar and the names of the missing states.
- A graph of the links and a list of needs (✓ met, ◐ by damage type only, ✗ nothing creates it, ○ does not come from gems).
- Warnings for things your supports block.
- **Gems that could complete the combo**; click one to add it.

The combo is saved in your browser.

### Tag table (advanced)

Formerly the heatmap. States in rows, tags in columns (Fire, Cold, Minion…). The number in a cell is how many gems with that tag create or use the state; click it to list them.

## With your own skills

On the [Skill Planner](/en/guide/setup) page, a **How your skills work together** box appears under the skill list:

- The links between the skills you chose, with the game's own line.
- A warning if none of them creates a state that one of your skills wants.
- **Skills that could complete it**; add them with **+**.

The **Works well together** section on a gem card shows the same information for a single gem; it appears on both skill and support cards.

## Limits

> The links are extracted automatically from the game's skill texts. It is not a DPS calculation or a "best combo" ranking; there may be missing or wrong links. Things like charges can also come from the passive tree and items. A link marked "weak" means the state can only arise thanks to the damage type.
