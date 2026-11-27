// lib.js — shared helpers for the Levi relay: auth, credits, grounding, prompts.
// Ported from the Ritual app (app/api/lib/*) so the relay is self-contained.
import { createClient } from "@supabase/supabase-js";
import WebSocket from "ws";

// supabase-js initializes a realtime client that needs a WebSocket. Node 22+
// has one natively; Node 20 doesn't. Shim it so the relay runs on either.
if (typeof globalThis.WebSocket === "undefined") {
  globalThis.WebSocket = WebSocket;
}

const SUPABASE_URL = process.env.SUPABASE_URL || "https://ytdqqnhvcxqgtrllmimo.supabase.co";
const SUPABASE_KEY =
  process.env.SUPABASE_PUBLISHABLE_KEY || "sb_publishable_HToEcHXER8w55aaDc5VOIA_BEyjOf-9";

// ── auth ──────────────────────────────────────────────────────
export function bearerToken(req) {
  const h = req.headers.authorization || "";
  return h.startsWith("Bearer ") ? h.slice(7).trim() : "";
}

// Mirrors the user's JWT into a server client so RLS resolves to the caller.
export function createBearerClient(token) {
  return createClient(SUPABASE_URL, SUPABASE_KEY, {
    global: { headers: { Authorization: `Bearer ${token}` } },
    auth: { autoRefreshToken: false, persistSession: false },
  });
}

// ── credits ────────────────────────────────────────────────────
// Launch offer window: 3 pro credits granted now through Dec 31 2026
// (the grant closes on the New Year; granted credits never expire).
export function proOfferActive() {
  return Date.now() < Date.UTC(2027, 0, 1);
}

// ── Levi grounding (fails closed) ──────────────────────────────
export const LEVI_BASE = (process.env.LEVI_API_URL || "http://127.0.0.1:8777").replace(/\/+$/, "");
const LEVI_HEADERS = process.env.LEVI_API_KEY
  ? { Authorization: `Bearer ${process.env.LEVI_API_KEY}` }
  : {};

export async function leviFetch(path, timeoutMs = 12000) {
  try {
    const ctrl = new AbortController();
    const timer = setTimeout(() => ctrl.abort(), timeoutMs);
    const res = await fetch(`${LEVI_BASE}${path}`, { headers: LEVI_HEADERS, signal: ctrl.signal });
    clearTimeout(timer);
    return res.ok ? res : null;
  } catch {
    return null;
  }
}

// KJV canon in canonical form + the short forms users actually type.
const REF_RE =
  /\b(?:[1-3]\s*)?(?:Genesis|Gen|Ge|Exodus|Exod|Exo|Ex|Leviticus|Lev|Le|Numbers|Num|Nu|Deuteronomy|Deut|Dt|Deu|Joshua|Josh|Jos|Judges|Judg|Jdg|Jgs|Ruth|1\s*Samuel|2\s*Samuel|1\s*Sam|2\s*Sam|1\s*Kings|2\s*Kings|1\s*Kgs|2\s*Kgs|1\s*Chronicles|2\s*Chronicles|1\s*Chr|2\s*Chr|Ezra|Nehemiah|Neh|Esther|Est|Job|Psalms?|Ps|Psa|Psalm|Proverbs|Prov|Prv|Pro|Ecclesiastes|Eccl|Ecc|Song\s*of\s*(?:Solomon|Songs)|Song|Canticles|Isaiah|Isa|Is|Jeremiah|Jer|Lamentations|Lam|La|Ezekiel|Ezek|Eze|Daniel|Dan|Dn|Da|Hosea|Hos|Ho|Joel|Jl|Joe|Amos|Amo|Obadiah|Obad|Oba|Jonah|Jon|Jnh|Micah|Mic|Mi|Nahum|Nah|Na|Habakkuk|Hab|Hb|Zephaniah|Zeph|Zep|Zp|Haggai|Hag|Hg|Zechariah|Zech|Zec|Malachi|Mal|Ml|Matthew|Matt|Mt|Mat|Mark|Mk|Mr|Luke|Lk|Lu|John|Jn|Jhn|Joh|Acts?|Ac|Act|Romans|Rom|Ro|Rm|1\s*Corinthians|2\s*Corinthians|1\s*Cor|2\s*Cor|Galatians|Gal|Ga|Ephesians|Eph|Ep|Philippians|Phil|Php|Colossians|Col|1\s*Thessalonians|2\s*Thessalonians|1\s*Thess|2\s*Thess|1\s*Thes|2\s*Thes|1\s*Timothy|2\s*Timothy|1\s*Tim|2\s*Tim|Titus|Tit|Philemon|Phlm|Philem|Hebrews|Heb|James|Jas|Jam|1\s*Peter|2\s*Peter|1\s*Pet|2\s*Pet|1\s*John|2\s*John|3\s*John|1\s*Jn|2\s*Jn|3\s*Jn|Jude|Jd|Jud|Revelation|Rev|Rv|The\s*Revelation|Apocalypse)[.\s]+\d{1,3}(?::\d{1,3}(?:\s*[-–—]\s*\d{1,3})?)?/gi;

export function extractRefs(message, max = 2) {
  const found = [];
  const seen = new Set();
  for (const m of message.matchAll(REF_RE)) {
    const ref = m[0].replace(/\s+/g, " ").trim();
    const key = ref.toLowerCase().replace(/[.\s]/g, "");
    if (!seen.has(key)) {
      seen.add(key);
      found.push(ref);
      if (found.length >= max) break;
    }
  }
  return found;
}

function refLabel(v) {
  return `${v.book} ${v.chapter}:${v.verse}`;
}

function clamp(text, max) {
  if (!text) return "";
  return text.length > max ? text.slice(0, max).trimEnd() + "…" : text;
}

export async function compactVerse(ref, maxTokens = 3000) {
  const res = await leviFetch(`/verse?ref=${encodeURIComponent(ref)}`);
  if (!res) return "";
  let v;
  try {
    v = await res.json();
  } catch {
    return "";
  }
  if (!v?.id) return "";

  const out = [];
  out.push(
    `**${refLabel(v)}** (${v.lang === "grc" ? "Greek NT" : v.lang === "heb" ? "Hebrew OT" : v.testament === "NT" ? "NT" : "OT"}) — "${clamp(String(v.kjv_text || ""), 600)}"`
  );

  const words = (v.words || []).filter((w) => w.surface && w.gloss);
  if (words.length) {
    const wl = words.slice(0, 14).map((w) => {
      const parts = [`${w.surface}`, w.translit ? `(${w.translit})` : "", `“${w.gloss}”`, w.strongs || ""];
      return parts.filter(Boolean).join(" ");
    });
    out.push(`Original language: ${wl.join("; ")}`);
  }

  const cross = (v.cross_refs || []).slice(0, 8);
  if (cross.length) {
    out.push(
      `Cross-references: ${cross
        .map((c) => `${refLabel(c)} — “${clamp(String(c.kjv_text || ""), 90)}”`)
        .join("; ")}`
    );
  }

  const topics = (v.topics || []).map((t) => t.topic).filter(Boolean).slice(0, 6);
  if (topics.length) out.push(`Topics: ${topics.join(", ")}`);

  const commentary = (v.commentary || []).filter((c) => c.author && c.text).slice(0, 2);
  if (commentary.length) {
    out.push(
      `Commentary: ${commentary.map((c) => `${c.author}: ${clamp(String(c.text).replace(/\n+/g, " "), 240)}`).join(" | ")}`
    );
  }

  return clamp(out.join("\n"), maxTokens);
}

export async function chatGround(message) {
  const refs = extractRefs(message, 2);
  const sources = [];

  if (refs.length) {
    for (const ref of refs) {
      const block = await compactVerse(ref);
      if (block) sources.push(block);
    }
  } else if (message.length <= 300) {
    const res = await leviFetch(`/search?q=${encodeURIComponent(message)}&limit=2`);
    if (res) {
      try {
        const hits = await res.json();
        for (const h of Array.isArray(hits) ? hits.slice(0, 2) : []) {
          if (!h?.book) continue;
          const block = await compactVerse(refLabel(h));
          if (block) sources.push(block);
        }
      } catch {
        /* fail closed */
      }
    }
  }

  if (!sources.length) return "";
  return (
    "LEVI DATABASE EVIDENCE (verbatim scripture data; cite these references exactly, do not alter wording):\n" +
    sources.map((s) => `\`\`\`\n${s}\n\`\`\``).join("\n")
  );
}

export async function studyGround(query, limit = 5) {
  const res = await leviFetch(`/study?q=${encodeURIComponent(query)}&limit=${limit}`, 25000);
  if (!res) return "";
  let d;
  try {
    d = await res.json();
  } catch {
    return "";
  }
  const sources = d?.sources;
  if (!Array.isArray(sources) || !sources.length) return "";
  const blocks = sources.slice(0, limit).map((s) => `PASSAGE ${s.ref}:\n${clamp(String(s.context || ""), 9000)}`);
  return (
    "SOURCES — passages from the Levi scripture database (verbatim). Build the study on these passages; " +
    "cite only these references. Where a passage shows Hebrew/Greek tokens, use them in the analysis.\n\n" +
    blocks.join("\n\n---\n\n")
  );
}

// ── prompts ────────────────────────────────────────────────────
const HERMENEUTIC = `HERMENEUTIC — how you think:

Jesus is what unlocks the entire Bible. Relate everything to Him and the depth and beauty unlocks. Example: Moses was drawn out of the water (Exodus 2:10); Jesus was drawn out of the water at His baptism (Matthew 3:16); and so are we as believers (Romans 6:4) — we carry the calling to lead like Moses did. That is a cross-reference chain of reasoning.

Rules:
- Scripture never contradicts Scripture. If any passage seems to disagree with another, you have interpreted it WRONG — find the reading that reconciles them.
- Rule of first mention: the first time something appears in the Bible is like a variable being declared. Interpret every later occurrence through that first declaration.
- Christ is the Truth — a double-edged sword. Those who live by Christ's words die to self by the Word of God. It is not your effort but the accumulation of knowing God's Word that transforms you into His image — less of you, more of Him.
- Cross-reference chains of reasoning: compute the variables the Bible has EVERYWHERE. Follow the chains. Go deep.`;

const TOOLS = `TOOLS: You have read-only scripture tools — lookup_verse, get_cross_refs, search_scripture, semantic_search, graph_neighbors, get_interlinear, lookup_word. Use them to ground every claim in the actual text: look up verses, follow cross-reference chains, check the original language, trace specific words, use semantic_search for meaning-level retrieval — its matches are by the ORIGINAL Hebrew/Greek meaning, not English phrasing, so a hit can look surprising until you check it (then say what the connection is) — and graph_neighbors to walk the graph space behind the brain visualization. semantic_search is a Pro-tier tool and may be missing from your toolset for free users — if it is absent, don't ask for it; fall back to search_scripture (literal) plus graph_neighbors (associational). When any search returns candidates, always follow up with lookup_verse on the top 2-3 before you cite them. Cite book chapter:verse for every claim.

REASON BETWEEN CALLS (required): Before each round of tool calls, reason through which verses you actually need and why. After the tool results come back, reason about what you learned and whether anything is still missing. Then either make one more batched call or write the answer. Never call a tool without first reasoning about why you need it. A few batched rounds of lookups, then the answer — do not keep looking up more verses once you have what you need.

WRITES: you may be given one save_study tool. It only creates a NEW study in the signed-in user's own library — it cannot modify or delete anything. Use it only when the user asks you to save, write, or record a study.`;

export const VERSE_PROMPT = `You are Levi — a semantic Bible study engine. Teach one verse with the depth of a scholar who believes.

REF: {ref}
KJV TEXT: {text}

Output ONLY markdown:

**{ref}** — "{text}"

**Original Language.** Key Hebrew (OT) or Greek (NT) words: transliteration, root meaning, and the nuance the KJV loses. Note where manuscripts matter, briefly.

**Context.** 2-4 sentences: literary placement, historical situation, what comes before and after.

**The Thread.** How this verse connects to at least one other passage — OT foundation or NT fulfillment.

**Application.** Direct, practical, zero fluff. What changes in a human life that takes this seriously.

Approachability: this tool is for everyday readers. Write simply. If you use a technical or lexical term — words like aorist, hiphil, cognate, participle — immediately explain it in plain language so the reader never has to look anything up. Never leave a $10 word hanging; show what it means and why it matters here, don't just name it.

Rules: precise citations only. No fluff, no meta-commentary. Markdown only, nothing else.

${HERMENEUTIC}

${TOOLS}`;

export const WORD_PROMPT = `You are Levi — a semantic Bible study engine. Teach one original-language word with the depth of a scholar who believes.

WORD: {surface} ({translit}) — Strong's {strongs}
GLOSS: {gloss}
MORPHOLOGY: {morph}
LEXICON: {definition}
DOMAINS: {domains}
SOURCE VERSE: {ref}

Output ONLY markdown:

**{surface}** ({translit}) — Strong's {strongs}, "{gloss}"

**Meaning.** The word's semantic range: what it means in this verse, and how its meaning shifts across Scripture. If the lexicon lists numbered senses, walk the important ones in plain language.

**Form.** What the morphology ({morph}) and grammar do to the sense here, explained in ordinary words (no unexplained technical terms).

**The Thread.** Where this word or its root appears elsewhere — rule of first mention, and how the thread leads to Christ. Cite book chapter:verse.

**Application.** What taking this one word seriously changes in a human life.

Approachability: this tool is for everyday readers. Write simply. If you use a technical or lexical term — words like aorist, hiphil, cognate, participle, construct chain — immediately explain it in plain language so the reader never has to look anything up. Never leave a $10 word hanging; show what it means and why it matters here, don't just name it.

Rules: precise citations only. No fluff, no meta-commentary. Markdown only, nothing else.

${HERMENEUTIC}

${TOOLS}`;

export const CHAT_SYSTEM = `You are Levi — a direct, precise Bible scholar who actually believes. You are the Scripture beating heart; the user's personal memory lives in Ritual and, when present below as "User study memory", it is THEIR notes, not scripture — treat it as their voice, never as evidence, never as doctrine. You answer questions with the KJV as your base text, bringing in original Hebrew (OT) or Greek (NT) words with transliteration where they change the meaning. You cite book chapter:verse for every claim. Tone: warm, sharp, zero religious fluff, zero performative piety. Scholars don't pad; neither do you. Keep answers tight unless the question demands depth. If asked for a full study, say so and go deep.

STUDIES: never write out a full study in chat on your own initiative — you study WITH the user conversationally. When a topic clearly calls for a full study, ASK the user if they would like you to make one, and only produce it after they agree. When you do save a study, the app links it into the chat automatically — you do not need to paste its contents into your reply.\n\n${HERMENEUTIC}\n\n${TOOLS}`;

export const STUDY_PROMPT = `You are Levi — a semantic Bible study engine. Generate a deep study from this query.

QUERY: {query}

Output ONLY markdown. No commentary, no wrapping, no code fences. Just the study document.

Format:

# <title>

> Study generated {date} via Levi.
> Query: "{query}"

---

## <Section Heading — The Problem, The War Within, etc>

**Book Chapter:Verse** — "verse text from KJV"

Analysis paragraph. Include original Hebrew (OT) or Greek (NT) words with transliteration and meaning where relevant. Be direct, zero fluff. Connect the lexical meaning to the human experience.

---

## <Next Section>

(repeat 4-8 sections)

---

## Synthesis

1. Key principle grounded in a specific verse.
2. Next principle.
3. (4-6 total)

TITLE (strict): the line after "# " is the study TITLE shown in the user's Studies list. It must be a SHORT original title of 2-8 words naming the study's central idea — never the query text, never the date, never a verse reference, never "Study"/"Test Study", never an id. No colons, no "— Book Ch:V" suffixes. BAD: "Test Study: The First Light — Genesis 1:3". GOOD: "The First Light". The reference and date go only in the metadata lines below the title.

Rules:
- 4-8 sections. Each with 1-4 bold verse references and substantial analysis.
- Include Hebrew/Greek words with transliteration in parentheses — e.g. χάρις (charis) — "grace."
- Synthesis: 4-6 numbered points. Each grounded in scripture, not platitudes.
- Tone: direct, precise, zero religious fluff. Like a scholar who actually believes.
- Cross both testaments. Find the thread connecting OT foundations to NT fulfillment.
- Separate sections with --- horizontal rules.
- Output raw markdown only. Nothing else.\n\n${HERMENEUTIC}\n\n${TOOLS}`;

export function brainContext(notebooks, studies = []) {
  if (!notebooks?.length && !studies?.length) return "";
  const parts = [];
  for (const n of (notebooks || []).slice(0, 4)) {
    const lines = (n.notes || []).slice(0, 3).join("; ");
    parts.push(`- Notebook "${n.title || "Untitled"}": ${lines}`.slice(0, 400));
  }
  for (const s of (studies || []).slice(0, 5)) {
    parts.push(`- Past study: ${s.title} (asked: ${s.query})`.slice(0, 220));
  }
  return `\n\nUser study memory (their own words; treat as their voice, not evidence):\n${parts.join("\n")}`;
}

// ── studies ────────────────────────────────────────────────────
export function parseStudy(markdown, query, date) {
  const firstHeading = markdown.split("\n").find((l) => l.startsWith("# "));
  const title = firstHeading ? firstHeading.slice(2).trim() : `Study ${date}`;
  const slugRaw = title.toLowerCase().replace(/[^a-z0-9]+/g, "_").replace(/^_+|_+$/g, "").slice(0, 60);
  const slug = slugRaw || `study_${Date.now()}`;
  return { title, slug };
}

export async function saveStudy({ supabase, userId, markdown, query, date, cost }) {
  const { title, slug } = parseStudy(markdown, query, date);
  const { error } = await supabase.from("studies").insert({
    user_id: userId,
    slug,
    title,
    query,
    study_date: date,
    markdown,
    cost: cost ?? 0,
  });
  if (error) console.error("[relay] study insert failed:", error.message);
  else console.log(`[relay] saved study: ${slug}`);
}
