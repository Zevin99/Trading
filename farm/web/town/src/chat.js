// Claude-written dialogue between agents — optional, always checked, always with a scripted fallback.
//
// The desk's hand-offs already carry a scripted `reply` built from the step's numbers. When a Claude brain is
// connected (the hosted demo's window.claude capability, or Jarvis' /api/ask with a key on the server), the
// receiving agent can answer in its own words instead, and idle agents can hold a short open conversation.
//
// Nothing the model writes can act on anything: it is displayed as text. And it cannot slip an invented number
// in: every figure in a line must appear in the facts the step computed (grounded()), otherwise the scripted
// reply is used instead. Lines written by the model carry an "AI" tag in the channel.
import { ROLEDESC } from "./data.js";

const FIGURE = /\d[\d,]*(?:\.\d+)?/g;
const num = (s) => parseFloat(String(s).replace(/,/g, ""));

/** every figure in `text` must be one of the figures in `facts` (small whole numbers like "one", "2", "10" are free) */
export function grounded(text, facts) {
  const have = (String(facts).match(FIGURE) || []).map(num).filter((x) => isFinite(x));
  for (const tok of String(text).match(FIGURE) || []) {
    const x = num(tok); if (!isFinite(x)) continue;
    if (Number.isInteger(x) && x >= 0 && x <= 10) continue;
    const dec = (tok.split(".")[1] || "").length, tol = 0.5 * Math.pow(10, -dec) + 1e-9; // only rounding to the digits written: "11" for 11.04, "26,903" for 26902.5
    if (!have.some((f) => Math.abs(f - x) <= tol)) return false;
  }
  return true;
}

/** one plain sentence or two: no markdown, no quotes, no links, no meta talk */
export function clean(raw) {
  let t = String(raw == null ? "" : raw).replace(/\s+/g, " ").replace(/https?:\/\/\S+/g, "").replace(/[*_`#>~|]/g, "").trim();
  t = t.replace(/^[A-Z][a-z]+:\s+/, "").replace(/^["“'”]+|["“'”]+$/g, "").trim(); // drop a leading "Max:", then wrapping quotes
  if (t.length > 190) { const cut = t.slice(0, 190), end = Math.max(cut.lastIndexOf(". "), cut.lastIndexOf("! "), cut.lastIndexOf("? ")); t = end > 60 ? cut.slice(0, end + 1) : cut.replace(/\s\S*$/, "") + "…"; }
  if (t.length < 6 || /\b(as an ai|language model|i can't|i cannot|i'm unable|i am unable)\b/i.test(t)) return "";
  return t;
}

const PERSONA = {
  jarvis: "calm and brief, safety first, keeps everyone on the plan", sam: "curious, hunts for edges but admits when they are thin",
  max: "a precise executor who respects the stop and the size limit", quinn: "a skeptical quant who trusts replays more than hunches",
  mia: "practical, sizes everything on the downside first", iris: "strict about risk, polite but never lets a limit slide", rudy: "cheerful, loves the sleigh, never ships anything that is not cleared",
};
const who = (a) => `${a.name}, ${ROLEDESC[a.k] || a.role.toLowerCase()} (${PERSONA[a.k] || "friendly"})`;
const RULES = "Everything here is paper trading: nobody places real orders or moves money. Reply with ONE sentence of at most 25 words, in character, plain text only (no markdown, no quotes, no emojis, no name prefix). Use only the numbers in the facts; never invent a number.";

export function createChat(S) {
  const stats = (S.chat = { ai: 0, fell: 0, off: false });
  const ready = () => !!S.brain && !stats.off && typeof document !== "undefined" && !document.hidden;
  const ask = (prompt) => Promise.race([S.ask(prompt), new Promise((_, rej) => setTimeout(() => rej(new Error("slow")), 9000))]);

  /** `b` answers what `a` just said. Resolves to {text, ai} — the model's line if it passes the checks, else `fallback`. */
  async function answer(a, b, said, facts, fallback) {
    if (!ready()) return { text: fallback, ai: false };
    try {
      const raw = await ask(`You are ${who(b)} at the North Pole trading farm. ${RULES}\n${a.name} just said to you: "${said}"\nFacts you may use: ${facts}\nAnswer ${a.name}: acknowledge what they said and say what you will do next.`);
      const t = clean(raw);
      if (t && grounded(t, facts + " " + said)) { stats.ai++; return { text: t, ai: true }; }
    } catch (e) { /* no brain this time */ }
    stats.fell++; return { text: fallback, ai: false };
  }

  /** the next line of an open conversation: `a` speaks to `b`, given the lines so far */
  async function line(a, b, topic, facts, history) {
    if (!ready()) return null;
    try {
      const raw = await ask(`You are ${who(a)} at the North Pole trading farm, chatting with ${who(b)}. ${RULES}\nTopic: ${topic}\nFacts you may use: ${facts}\n` +
        (history.length ? "The conversation so far:\n" + history.map((h) => `${h.name}: ${h.text}`).join("\n") + "\n" : "") +
        `Say your next line to ${b.name}${history.length ? ", answering what was just said" : ", opening the topic"}.`);
      const t = clean(raw);
      if (t && grounded(t, facts + " " + history.map((h) => h.text).join(" "))) { stats.ai++; return t; }
    } catch (e) { /* ignore */ }
    stats.fell++; return null;
  }

  return { ready, answer, line, stats };
}
