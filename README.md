# Splitwise discovery engine

Finds why shared expenses stay unsettled, from public posts about splitting money.
Author: Syed Ibrahim Quadri

- `collectors/collect.py`: collects public Play Store and App Store reviews and YouTube comments (official API). No log-ins, no private pages.
- `schema/tagging-schema.md`: what each post is tagged with.
- `site/`: the live engine (Hatchable). `site/lib/engine.js` holds the system prompt, the allowed codes, the quality checks and a keyword-rules baseline. `site/api/tag.js` tags one post. `site/public/data.json` holds the 525 relevant posts out of 552 tagged ones.

Results are preliminary until the 22-post hand-labelled golden set is compared with the engine.

## Run it on Vercel

The site is `index.html` + `data.json` at the top of this repo. The AI call runs on the server in `api/tag.js`, so the key is never sent to the browser.

1. In Vercel, choose **Add New → Project**, import this repo, keep the default settings and press **Deploy**.
2. Open the project's **Settings → Environment Variables** and add **one** of these:
   - `GEMINI_API_KEY` (from Google AI Studio), or
   - `ANTHROPIC_API_KEY` (from the Claude Console).
   Optional: `GEMINI_MODEL` or `ANTHROPIC_MODEL` to pick a model.
3. Go to **Deployments**, open the latest one, and choose **Redeploy** so the key is picked up.

Without a key, the Results and How it works tabs still work, and Try it shows the keyword-rules answer.
