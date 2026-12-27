---
baslik: Explore
ozet: Start from your weapon, a unique, a skill, a play style, an Ascendancy or a mechanic and reach a build idea step by step.
sira: 7
esdeger: mekanik
---

## What is it for?

[Explore](/en/mechanics) answers "I have this, what can I play with it?". It reads the game text of items, skills, supports and passives, finds which ones **produce** an event and which ones **use** it, and links them.

A shared tag alone is not a link: two pieces both being Cold, or both exploding, does not mean they work together.

## The workspace

[Explore](/en/mechanics) has three parts. It does not hand you a finished build; it shows **why** pieces work together.

- **Filters on the left:** class, Ascendancy, weapon type, weapon set 2, unique, active skill, damage type, play style, trigger, defence, resource, maps or bosses. Combine any of them; none is required. Your choices appear as tags in the middle; click one to remove it.
- **Search and results in the middle:** write what you want in a sentence, such as "Enemies I freeze should explode". The page says what it understood and which words it did not know.
- **Mechanic inspector on the right:** every item, skill, passive or event you click opens here: game text, events it creates and uses, conditions, requirements, synergies, conflicts and limits.

Your choices live in the address: they survive a refresh, the link can be shared and the back button works.

## Four views

- **Mechanic ideas:** with nothing chosen, you see sections by play style. Each row is a mechanic chain. Open it to see how it starts, what it triggers, the pieces needed, alternatives, how it scales, defence, map and boss limits and its **missing links**. It also says which of your choices it does not cover.
- **Mechanic graph:** with an idea open, only its main chain is drawn first and a missing link has a red border; **Load the side links too** brings the rest. Arrows follow the order of events. Click a box to inspect it, click an arrow to see the game text behind it. Only the links of the piece you pick are loaded.
- **Related pieces:** pieces that fit your choice, with the reason. The ones that do not fit are hidden; you can open them with their reasons. **By your weapon** shows the skills you can use with the chosen weapon, the weapon's own mechanic and the skill it grants.
- **Compare:** puts two pieces or mechanics side by side.

## Does an idea really work?

A matching event name is not enough; every mandatory condition in the text is checked. For example Herald of Ice wants a Shatter from a non-Herald **Attack Hit**. Ice Nova freezes, but it is a Spell: the pair shows as "a mechanism is missing", with the missing link and the skills that could provide it.

- **Backed by game text:** by the text, every mandatory condition is met. It does not mean it was tested in game.
- **Works conditionally:** depends on a condition, on chance or on a buildup (such as Freeze Buildup).
- **A mechanism is missing:** a mandatory link is absent; these pieces do not work on their own.
- **Supporting link:** does not start the mechanic, only makes it stronger.
- **Unverified hypothesis:** the text is not enough.
- **Conflict:** they do not work together; never shown among the ideas.

Ideas, graph, comparison, exploration list and the [Build Workshop](/en/guide/build-workshop) all use the same verdict.

## Independent effects, direction and resources

- **Independent effects:** when a piece has several effects, each one needs only its own condition. Concussive Trap explodes with Freeze and also with Ignite; if you have Freeze, Ignite is marked "Optional", not missing. With neither of them it says one is needed.
- **Direction of a line:** a matching name is not enough. A line with "reduced", "cannot" or "instead of" does not strengthen the mechanic: it lowers it, stops it or turns it into something else. The Three Dragons turns the Freeze of Cold Hits into Ignite, so it shows as a conflict with a skill that freezes through Cold. If Freeze comes from another source, that one may still work.
- **Filling, unlocking, triggering:** a skill that needs Glory does not run by itself. Freeze or Chill **fills** its Glory, at the threshold the skill **becomes usable**, you use it and the Glory is spent. Each skill fills its own Glory separately.
- **Defence and price:** this section of the inspector separates maximum Life, regeneration, Leech, recovery and conversion. A line that sacrifices or spends Life is not a defence; it is listed as a price. Protection against one ailment names only that ailment.

## Weapon fit and damage type fit

A skill that deals Physical or Fire can still be used in a Cold build. The **By your weapon** screen separates skills: directly compatible, compatible thanks to your chosen item, compatible with a conversion or added damage piece, and not usable with this weapon. When damage is converted, only modifiers to the new type apply to the converted part, and suggestions follow that.

## Walking Simulator

Effects that run by themselves are grouped by how they work: while moving, at intervals, in your Presence, when hit, when an enemy dies, needing a Corpse, needing a set-up, and support only. Each answers the same six questions: do you have to use a skill, what kills the first enemy, does it need a Corpse or a resource, is it continuous, does it work on a lone boss. If the game text does not say, it reads "unknown".

## Exploration list and Workshop

Press **+ List** on pieces you like. The list at the bottom works out shared mechanics, missing links and conflicts; you can swap a piece for another one that does the same job. **Send to the workshop** first shows what will be sent, what cannot be sent and any conflicts. You can create a new build or fill only the empty places of your open build; filled places are never touched.

## What a link rests on

- **Game text:** a line of the game says so.
- **Derived by rule:** it follows from the game rules, no line states it outright.
- **Indirect support:** does not start the mechanic, only strengthens it.
- **Unverified:** try it in game.
- **Conflict:** they do not work together.

## Guided mode

To go step by step, press **Guided mode** at the top right. The sections below describe that screen.

## Start from a mechanic

Pick a mechanic (Freeze, Glory, Mana...). The page answers in order: how it works, which skills and supports, which items, which passives and Ascendancy nodes, what prevents it, which mechanics it combines with and which build ideas come out of it. The lists hold only pieces whose text says it explicitly; the game line is under each one. **Send to the workshop** adds the piece to your open build.

## Start from your weapon

1. **Weapon:** pick its type, then a unique or an ordinary weapon. You can also press Ctrl+C on an item in game and paste its text.
2. **Direction:** first the lines that make the weapon special (scaling, conversion, the skill it grants), then the play styles it can lead to. In the slots at the top you can choose Weapon set 1, Weapon set 2 and your other items; each set says whether it can be worn together.
3. **Main skill:** skills that fit the direction, with reasons and what sets them apart from the others. Spells that do not use your weapon's damage are marked. The order is not by power.
4. **Build:** how it plays, what is missing, what to watch out for, the damage type you really deal, support suggestions, what to use with it, fitting Ascendancies and passives.

Click a step at the top to go back. **Send to the Skill planner** adds the main skill with its supports to the [Skill planner](/en/setup); **Save to Workshop** puts the idea in your [Workshop](/en/workshop) favourites. Your class, Ascendancy and Spirit are shared with the Workshop and the Skill planner.

## Gameplay loop and missing pieces

- **How does it play?** shows the order: main attack, the state it creates, the resource that fills, the big hit. For example Starborn Onslaught needs 20 Glory; Freeze and Chill fill it, and your Cold attack causes those. If nothing fills the resource, the page says the loop is not complete.
- Dealing Cold is not the same as freezing reliably. Under each state the loop says whether the skill's text raises it; filling Glory is never treated as guaranteed.
- **Does your weapon's power work with this skill?** lists the weapon's special lines one by one: works, does not work, or test in game.
- **Why does this chain work?** opens the reason, condition and game text of every link.
- **Is this build complete?** checks damage, defence, Life and Mana recovery, Spirit, attributes, movement and more. What our data lacks stays "Unknown" and is never counted as done.

## Damage conversion

A skill may be tagged Fire, but if your gear turns it into Cold, increases to Fire damage do nothing. The "Which damage do you really deal?" box shows this step by step. Shares are shown only when the numbers of the weapon are known. It also says how ailments happen: Freeze builds up, Ignite is a chance, Bleeding and Poison need their own source.

## Idea cards

- The other starting points give ready idea cards. **Details** opens the game lines a card rests on, its warnings and what you can use instead.
- **Show the mechanic graph** shows the order of events from top to bottom; click an underlined arrow to see its proof.
- The badge under a card is the class of the link: direct, indirect, conditional, supporting, unverified... A chain is only as reliable as its weakest link; with an unverified link the card is called **Experimental**.
- Explosions are split by kind: the skill's own explosion, a dying enemy's explosion, corpse explosion, chain explosion. Those that make the chain, those that can, and those that only help are in separate sections. Each says whether it works on a boss.
- **Mechanic breakdown** on the page of a piece opens its text effect by effect: what starts it, what it creates, what it needs, its limit.
- If you enter your character (optional, kept only in your browser), things you cannot reach are marked.

## What the warnings mean

- **Blocking problem:** they do not go together (same slot, different Ascendancy...).
- **Works under a condition:** something extra is needed (second weapon set, a passive to unlock...).
- **Uncertain link:** the text is not enough, try it in game.
- **Sustain risk:** it works, but costs Life, Mana or Spirit.
- **Info:** good to know.

## Limits

Links come from text rules and **none of them is verified in game**. No power or DPS is calculated. No visible conflict does not prove that a combination works.
