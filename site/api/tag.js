// POST /api/tag  { text }  ->  structured tags for one post.
import { ai } from 'hatchable';
import { SYSTEM, parseAndCheck, rules } from 'lib/engine.js';

export const methods = ['POST'];
export const access = 'public';

const MODELS = [undefined, 'haiku', 'gemini', 'gpt-mini'];

async function callModel(messages) {
  let last;
  for (const model of MODELS) {
    try {
      const r = await ai.generateText({ purpose: 'tag-post', model, system: SYSTEM, messages, maxTokens: 600, signal: AbortSignal.timeout(45000) });
      return { r, model: model || 'default' };
    } catch (e) {
      last = e;
      const msg = String(e && e.message || e);
      if (!/key|412|not configured|setup/i.test(msg)) throw e;
    }
  }
  throw last;
}

export default async function (req, res) {
  const text = req.body && typeof req.body.text === 'string' ? req.body.text.trim() : '';
  if (text.length < 5) return res.status(400).json({ error: 'Please paste a post (at least a few words).' });
  if (text.length > 3000) return res.status(400).json({ error: 'Please paste a shorter post (under 3,000 characters).' });
  const baseline = rules(text);
  try {
    const messages = [{ role: 'user', content: 'Post:\n"""\n' + text + '\n"""' }];
    let { r, model } = await callModel(messages);
    if (r.finishReason === 'length' || r.finishReason === 'max_tokens') return res.status(502).json({ error: 'The AI answer was cut off. Try a shorter post.', baseline });
    let checked = parseAndCheck(r.text, text);
    let retried = false;
    if (!checked.ok || checked.tags.issues.length) {
      // One repair try: tell the model what was wrong.
      retried = true;
      const fix = checked.ok ? checked.tags.issues.join('; ') : checked.problem;
      const again = await callModel([...messages, { role: 'assistant', content: r.text }, { role: 'user', content: 'Fix these problems and answer with JSON only: ' + fix }]);
      const c2 = parseAndCheck(again.r.text, text);
      if (c2.ok && (!checked.ok || c2.tags.issues.length <= checked.tags.issues.length)) checked = c2;
    }
    if (!checked.ok) return res.status(502).json({ error: 'The AI did not give a valid answer, so nothing is shown. Showing the simple rules instead.', baseline });
    res.json({ tags: checked.tags, baseline, model, retried });
  } catch (e) {
    const msg = String(e && e.message || e);
    if (/key|412|setup/i.test(msg)) return res.status(503).json({ error: 'The AI part is not switched on yet (no AI key added). The results tab still works. Showing the simple rules instead.', baseline });
    if (/spend/i.test(msg)) return res.status(503).json({ error: 'Today\'s AI budget is used up. Please try again tomorrow.', baseline });
    return res.status(500).json({ error: 'Something went wrong with the AI call. Showing the simple rules instead.', baseline });
  }
}
