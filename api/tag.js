// Vercel serverless function: POST /api/tag { text } -> structured tags for one post.
// The AI key stays on the server as a Vercel environment variable:
//   GEMINI_API_KEY (Google AI Studio)  or  ANTHROPIC_API_KEY (Claude).
// If both are set, Gemini is used. Optional: GEMINI_MODEL, ANTHROPIC_MODEL.
// Author: Syed Ibrahim Quadri
import Anthropic from '@anthropic-ai/sdk';
import { SYSTEM, SCHEMA, parseAndCheck, rules } from '../lib/engine.js';

const MODEL = process.env.ANTHROPIC_MODEL || 'claude-opus-5-6';
const GEMINI_MODELS = process.env.GEMINI_MODEL ? [process.env.GEMINI_MODEL] : ['gemini-3.5-flash-lite', 'gemini-3.5-flash-lite', 'gemini-3.5-flash-lite', 'gemini-3.6-flash', 'gemini-3.8-flash', 'gemini-flash-latest'];

class GeminiError extends Error { constructor(status, msg) { super(msg); this.status = status; } }

// Gemini (REST generateContent). Tries the next model if one is missing or out of free quota.
async function askGemini(messages, deadline) {
  const contents = messages.map(m => ({ role: m.role === 'assistant' ? 'model' : 'user', parts: [{ text: m.content }] }));
  let last;
  for (const [i, model] of GEMINI_MODELS.entries()) {
    if (i > 0 && model === GEMINI_MODELS[i - 1]) await new Promise(ok => setTimeout(ok, 800)); // busy: wait, then try again
    const left = deadline - Date.now();
    if (left < 4000) break;
    let r;
    try {
      r = await fetch('https://generativelanguage.googleapis.com/v1beta/models/' + encodeURIComponent(model) + ':generateContent', {
      method: 'POST',
      headers: { 'content-type': 'application/json', 'x-goog-api-key': process.env.GEMINI_API_KEY },
      body: JSON.stringify({ systemInstruction: { parts: [{ text: SYSTEM }] }, contents, generationConfig: { responseMimeType: 'application/json', maxOutputTokens: 2000 } }),
      signal: AbortSignal.timeout(Math.min(10000, left))
    });
    } catch (e) {
      // Slow or unreachable: try the next model.
      last = new GeminiError(504, String(e && e.name || e));
      continue;
    }
    if (r.ok) {
      const j = await r.json();
      const c = (j.candidates || [])[0] || {};
      const text = ((c.content && c.content.parts) || []).map(x => x.text || '').join('');
      const stop = c.finishReason === 'MAX_TOKENS' ? 'max_tokens' : (c.finishReason === 'SAFETY' || !c.content) ? 'refusal' : 'end_turn';
      return { stop, text, model };
    }
    let code = '';
    try { code = (await r.json()).error.status || ''; } catch (_) {}
    if (!(last && r.status === 404)) last = new GeminiError(r.status, code); // keep the real cause, not a missing fallback model
    if (![404, 429, 500, 503].includes(r.status)) break;
  }
  throw last || new GeminiError(504, 'out of time');
}

async function ask(client, messages) {
  const r = await client.beta.messages.create({
    model: MODEL,
    max_tokens: 2000,
    betas: ['server-side-fallback-2026-07-01'],
    fallbacks: 'default',
    output_config: { effort: 'low', format: { type: 'json_schema', schema: SCHEMA } },
    system: SYSTEM,
    messages
  });
  const text = r.content.filter(b => b.type === 'text').map(b => b.text).join('');
  return { stop: r.stop_reason, text };
}

export default async function handler(req, res) {
  if (req.method !== 'POST') return res.status(405).json({ error: 'Use POST.' });
  let body = {};
  try { body = typeof req.body === 'string' ? JSON.parse(req.body || '{}') : (req.body || {}); }
  catch (_) { body = { text: typeof req.body === 'string' ? req.body : '' }; } // plain text is fine too
  if (!body || typeof body !== 'object') body = {};
  const text = typeof body.text === 'string' ? body.text.trim() : '';
  if (text.length < 5) return res.status(400).json({ error: 'Please paste a post (at least a few words).' });
  if (text.length > 3000) return res.status(400).json({ error: 'Please paste a shorter post (under 3,000 characters).' });
  const baseline = rules(text);
  const useGemini = !!process.env.GEMINI_API_KEY;
  if (!useGemini && !process.env.ANTHROPIC_API_KEY) return res.status(503).json({ error: 'The AI key is not added yet.', baseline });

  const client = useGemini ? null : new Anthropic();
  const deadline = Date.now() + 52000; // Vercel stops the function at 60 s
  const call = msgs => useGemini ? askGemini(msgs, deadline) : ask(client, msgs);
  try {
    const messages = [{ role: 'user', content: 'Post:\n"""\n' + text + '\n"""' }];
    let a = await call(messages);
    if (a.stop === 'refusal') return res.status(422).json({ error: 'The AI declined to read this post. Showing the simple rules instead.', baseline });
    if (a.stop === 'max_tokens') return res.status(502).json({ error: 'The AI answer was cut off. Try a shorter post.', baseline });
    let checked = a.stop === 'end_turn' ? parseAndCheck(a.text, text) : { ok: false, problem: 'The answer did not match the format' };
    let retried = false;
    if (!checked.ok || checked.tags.issues.length) {
      // One repair try: tell the model what was wrong.
      retried = true;
      const fix = checked.ok ? checked.tags.issues.join('; ') : checked.problem;
      const msgs = a.stop === 'end_turn'
        ? [...messages, { role: 'assistant', content: a.text }, { role: 'user', content: 'Fix these problems: ' + fix }]
        : messages;
      let b = { stop: 'error', text: '' };
      try { b = await call(msgs); } catch (e) { if (!checked.ok) throw e; } // keep the first answer if the fix try fails
      const c2 = b.stop === 'end_turn' ? parseAndCheck(b.text, text) : { ok: false };
      if (c2.ok && (!checked.ok || c2.tags.issues.length <= checked.tags.issues.length)) checked = c2;
    }
    if (!checked.ok) return res.status(502).json({ error: 'The AI did not give a valid answer, so nothing is shown. Showing the simple rules instead.', baseline });
    return res.status(200).json({ tags: checked.tags, baseline, retried, model: a.model || MODEL });
  } catch (e) {
    if (e instanceof GeminiError) {
      if (e.status === 400 || e.status === 401 || e.status === 403) return res.status(503).json({ error: 'The AI key is not valid. Showing the simple rules instead.', baseline });
      if (e.status === 504) return res.status(504).json({ error: 'The AI took too long this time. Please press the button again.', baseline });
      if (e.status === 429) return res.status(429).json({ error: 'The free AI limit is used up for now. Please try again in a minute.', baseline });
      return res.status(502).json({ error: 'The AI service had a problem. Showing the simple rules instead.', baseline, detail: e.status + ' ' + e.message });
    }
    if (e instanceof Anthropic.AuthenticationError) return res.status(503).json({ error: 'The AI key is not valid. Showing the simple rules instead.', baseline });
    if (e instanceof Anthropic.RateLimitError) return res.status(429).json({ error: 'Too many requests right now. Please try again in a minute.', baseline });
    if (e instanceof Anthropic.APIError) return res.status(502).json({ error: 'The AI service had a problem. Showing the simple rules instead.', baseline });
    return res.status(500).json({ error: 'Something went wrong. Showing the simple rules instead.', baseline });
  }
}
