# Splitwise discovery engine

Finds why shared expenses stay unsettled, from public posts about splitting money.
Author: Syed Ibrahim Quadri

- `collectors/collect.py`: collects public Play Store and App Store reviews and YouTube comments (official API). No log-ins, no private pages.
- `schema/tagging-schema.md`: what each post is tagged with.
- `site/`: the live engine (Hatchable). `site/lib/engine.js` holds the system prompt, the allowed codes, the quality checks and a keyword-rules baseline. `site/api/tag.js` tags one post. `site/public/data.json` holds the 525 relevant posts out of 552 tagged ones.

Results are preliminary until the 22-post hand-labelled golden set is compared with the engine.
