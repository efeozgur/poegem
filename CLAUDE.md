# CLAUDE.md

This file provides guidance to Claude Code (claude.ai/code) when working with code in this repository.

## Project

PoeGems: a local, Turkish-language Path of Exile 2 gem / support / passive-tree guide. Pure Python 3.11+ standard library on the backend (no packages, no tests, no linter) and a vanilla JS frontend with no build step. Code comments, UI text and docs are in Turkish; match that.

## Commands

Run scripts with `python -I` (isolated mode, as the project does) from the repo root.

- Start everything (Windows): `Baslat.bat` — builds any missing `data/*.json` then runs the server.
- Server only: `python -I server.py` (serves `http://127.0.0.1:8765`; `--no-browser` skips opening a tab).
- Data build scripts (all write into git-ignored `data/`): `tools/build_data.py` (gems.json), `build_tree.py` (tree.json + tree images), `build_keywords.py`, `build_lineage.py`, `build_icons.py`.
- Game patch / data refresh: `python -I tools/update_data.py --check` (are the pinned PoB and tree commits current?), then `python -I tools/update_data.py --pob <commit> --tree <tag|commit>` (bumps the `COMMIT` constants, backs up to `data/yedek/`, rebuilds everything, prints a diff report: new/removed/changed gems and nodes, gem URLs that would change, missing translations; restores everything if a step fails). PoB-PoE2's git tags are PoE1-style numbers, so pass a commit there. Then translate (below), commit + push, and `--deploy-only` (needs `POEGEMS_DEPLOY=user@host`, optional `POEGEMS_SSH_KEY`) sends `data/` and runs `poegems-guncelle` on the server; `ai_translations.json` travels by git, never in the data upload. Careful: `build_tree.py` skips sprite files that already exist, so `update_data.py` deletes `data/tree/*.webp` when the tree commit changes.
- Translate game text with DeepSeek: `python -I tools/translate_all.py [--sample 20]` (needs `deepseek.key` file or `DEEPSEEK_API_KEY`; resumes where it left off).
- `tools/make_thumbs.py` regenerates `web/art/` thumbnails from the tree images; the only script needing a dependency (Pillow).

## Architecture

**Data pipeline → `data/` → server → static web UI.** Everything in `data/` is generated and git-ignored, except `data/ai_translations.json` (paid translations, committed). Upstream sources are pinned by commit hash constants (`COMMIT` in `build_data.py` for PathOfBuilding-PoE2, `build_tree.py` for GGG's skilltree export); bump the constant and re-run to update for a new game patch. Raw downloads are cached under `data/raw/`.

- `tools/luadata.py` parses PoB's Lua data files as data only, without executing anything. `describe.py` ports PoB's StatDescriber (stat ids → English sentences) and `compat.py` ports PoB's support-vs-skill compatibility rules (postfix skill-type expressions). Weapon restrictions and support-added skill types are intentionally not modelled.
- `relevance.py` (used by the server at startup) heuristically flags support/skill pairs that are compatible but likely useless (e.g. a Cold-only support on a non-Cold skill). Results go into each gem's `warn` map, in both directions.
- `server.py` is a single `BaseHTTPRequestHandler`. At import time it loads `gems.json` and enriches it in memory (reverse `skills` list on supports, `drop` info from lineage.json, icon fallbacks from icons.json, `warn`). Static files are served via an explicit whitelist dict `STATIC`, so a new web asset or route must be registered there. It binds only to 127.0.0.1 and rejects unexpected `Host` headers (DNS-rebinding guard); keep both properties.
- Translation fallback chain in `server.py:translate`: `sozluk.json` (manual glossary, exact-text match, highest priority) → `data/ai_translations.json` (DeepSeek) → Google Translate with cache in `data/translations.json`. AI translations are keyed on text with numbers replaced by `{0}`, `{1}` placeholders (`textkey.py`), so one translation covers every gem level; `textkey.valid` checks placeholders survived. The AI file is re-read when its mtime changes, so no restart is needed while translating.
- Text search (`/api/find`): `server.py` builds a per-gem corpus at startup (name, tags, description, level-1 stat lines, each in English plus the ready Turkish translation) and matches case/diacritic-insensitively via `fold()` (so `ışık`/`Işık`/`isik` are equal). Turkish query stems expand to English game terms through `esanlamlilar.json`, because translations deliberately keep game terms in English. Gem and node names are intentionally not translated (the game has no Turkish client). Restart the server after changing translations, the corpus is not reloaded.
- Gem card EN/TR switch: `attach_turkish()` in `server.py` adds `gem['tr'] = {sentence template: Turkish}` (numbers as `{0}`), delivered with `/api/gem` (not in `/api/index`). `web/app.js` `shown()` refills the numbers per level; a template with no Turkish falls back to the English line. The choice is kept in `localStorage['poegems.lang']` (default `en`). Card text uses `tx()` (term tooltips still work, no hover translation); `t()` with hover translation remains for tags, tree summary and node info.
- Routing is path-based (History API), not hash-based: `/`, `/gemler`, `/agac`, `/sozluk`, `/gem/<slug>`. The server serves `web/index.html` for all of them through `Handler.page()`/`render_page()`, which fill the `<!--head-->` (title, description, canonical, Open Graph) and `<!--seo-->` (server-written article for crawlers; `app.js` removes it after the first render) markers. Slugs come from `slugify()` in `server.py` (duplicate names get `-2`, `-3` by id order; they can shift when the game data adds a same-named gem). `app.js` `navigate()` + a global click handler keep in-app links from reloading; old `#...` links are rewritten on boot. `/sitemap.xml` and `/robots.txt` are generated per request; canonical URLs use `POEGEMS_BASE_URL` or the `X-Forwarded-Proto`/`Host` headers. The Google Search Console verification file lives in `web/` and must be registered in `STATIC` under its exact name. `server.py` runs on Python 3.10 in production: no nested same-type quotes in f-strings.
- Tree input (`web/tree.js`): mouse keeps hover info and click-to-take; touch/pen use a `pointers` map for two-finger pinch zoom + pan (`zoomAt()` is shared with the wheel), and a tap only selects the node (`tapNode()` -> `pin()`), showing the pinned info box whose Al/Bırak button (`actionButton()`) changes the build. Below 900 px the info/choice boxes become a bottom sheet in CSS.
- Static responses carry an ETag (304) and gzip; game images get a 1-day cache only when `POEGEMS_PUBLIC=1`.
- `web/app.js` (gem browser) and `web/tree.js` (passive tree planner, canvas-based) are separate scripts loaded by `web/index.html`; `web/terimler.json` holds term explanations for the UI.

## Notes

- Never commit `deepseek.key` / `.env` (ignored). The server is local-only by design; README warns against exposing it to the internet.
- Game text and art belong to Grinding Gear Games; keep the attribution in README.md.
