// tools.js — Levi's read-only scripture tools, exposed to the model.
// Every tool is read-only and bounded: it reads from the local Levi DB and
// returns a compact, token-capped result. No writes, no code execution, no
// network beyond localhost Levi. This is the audited tool surface.
//
// Every tool also emits the relata it pulled (canonical refs only — no user
// data) through a hook wired by server.js; the brain visualizer uses that
// stream to pulse the synapses Levi just touched.
import { z } from "zod";
import { leviFetch } from "./lib.js";

let relataHook = null;
export function setRelataHook(fn) { relataHook = fn; }
// kind tags which channel the hit came from, so the brain visualizer can
// render semantic (vector-space) hits distinctly from literal/graph ones.
function emit(refs, kind = "relata") {
  if (relataHook && refs.length) relataHook(refs, kind, Date.now());
}

// The thought-watcher's emitter: pulses what the AI *thinks about*, not just
// what its tools pulled. meta carries strongs codes / original words so the
// animator can light those layers too.
export function emitWatch(refs, kind = "think", meta = null) {
  if (relataHook && (refs?.length || meta)) relataHook(refs || [], kind, Date.now(), meta || null);
}

function clamp(text, max) {
  if (!text) return "";
  return text.length > max ? text.slice(0, max).trimEnd() + "…" : text;
}

function refLabel(v) {
  return `${v.book} ${v.chapter}:${v.verse}`;
}

async function fetchJson(path) {
  const res = await leviFetch(path);
  if (!res) return null;
  try {
    return await res.json();
  } catch {
    return null;
  }
}

// lookup_verse — one verse: KJV text, original-language words, cross-refs,
// topics, commentary. The core tool.
async function lookupVerse({ ref }) {
  const v = await fetchJson(`/verse?ref=${encodeURIComponent(ref)}`);
  if (!v?.id) return { error: `No verse found for "${ref}"` };
  emit([refLabel(v)], "verse");
  const out = [];
  out.push(
    `${refLabel(v)} (${v.lang === "grc" ? "Greek NT" : v.lang === "heb" ? "Hebrew OT" : v.testament === "NT" ? "NT" : "OT"}) — "${clamp(String(v.kjv_text || ""), 600)}"`
  );
  const words = (v.words || []).filter((w) => w.surface && w.gloss);
  if (words.length) {
    out.push(
      "Original language: " +
        words
          .slice(0, 14)
          .map((w) => `${w.surface}${w.translit ? ` (${w.translit})` : ""} “${w.gloss}” ${w.strongs || ""}`.trim())
          .join("; ")
    );
  }
  const cross = (v.cross_refs || []).slice(0, 8);
  if (cross.length) {
    out.push(
      "Cross-references: " +
        cross.map((c) => `${refLabel(c)} — “${clamp(String(c.kjv_text || ""), 90)}”`).join("; ")
    );
  }
  const topics = (v.topics || []).map((t) => t.topic).filter(Boolean).slice(0, 6);
  if (topics.length) out.push("Topics: " + topics.join(", "));
  const commentary = (v.commentary || []).filter((c) => c.author && c.text).slice(0, 2);
  if (commentary.length) {
    out.push(
      "Commentary: " +
        commentary.map((c) => `${c.author}: ${clamp(String(c.text).replace(/\n+/g, " "), 240)}`).join(" | ")
    );
  }
  return { verse: refLabel(v), data: clamp(out.join("\n"), 3000) };
}

// get_cross_refs — the full cross-reference list for a verse (the chains).
async function getCrossRefs({ ref }) {
  const list = await fetchJson(`/crossref?ref=${encodeURIComponent(ref)}&limit=30`);
  if (!Array.isArray(list) || !list.length) return { error: `No cross-references for "${ref}"` };
  const items = list
    .slice(0, 30)
    .map((c) => `${refLabel(c)} — “${clamp(String(c.kjv_text || c.text || ""), 90)}”`);
  // every relata Levi just pulled pulses on the brain
  emit([ref, ...list.slice(0, 30).map((c) => refLabel(c))], "crossref");
  return { ref, cross_references: items, count: items.length };
}

// search_scripture — find verses by topic/phrase/word.
async function searchScripture({ query, limit = 10 }) {
  const hits = await fetchJson(`/search?q=${encodeURIComponent(query)}&limit=${limit}`);
  if (!Array.isArray(hits) || !hits.length) return { error: `No results for "${query}"` };
  const items = hits
    .slice(0, limit)
    .map((h) => `${refLabel(h)} — “${clamp(String(h.kjv_text || h.text || ""), 120)}”`);
  emit(hits.slice(0, limit).map((h) => refLabel(h)), "literal");
  return { query, results: items, count: items.length };
}

// get_interlinear — word-by-word for a verse.
async function lookupWord({ q }) {
  const w = await fetchJson(`/word?q=${encodeURIComponent(q)}&limit=20`);
  if (!w) return { error: `No word data for "${q}"` };
  const strongs = (w.strongs || []).join(", ");
  const lex = (w.lexicon || [])
    .slice(0, 4)
    .map((l) => `${l.translit || l.lemma || l.strongs || ""} — ${l.gloss || ""}${l.definition ? " :: " + l.definition : ""}`.trim())
    .filter(Boolean)
    .join(" | ");
  const occ = (w.occurrences || [])
    .slice(0, 15)
    .map((o) => `${o.book} ${o.chapter}:${o.verse} — ${o.kjv_text || ""}`.trim())
    .join("\n");
  const dom = (w.domains || [])
    .map((d) => (typeof d === "string" ? d : d.label || ""))
    .filter(Boolean)
    .join(", ");
  if (Array.isArray(w.occurrences) && w.occurrences.length) {
    emit(w.occurrences.slice(0, 20).map((o) => `${o.book} ${o.chapter}:${o.verse}`), "word");
  }
  return { query: w.query, strongs, lexicon: lex, domains: dom, occurrences: occ };
}

async function semanticSearch({ query, limit = 12 }) {
  query = String(query || "").slice(0, 400);
  limit = Math.max(1, Math.min(parseInt(limit) || 12, 12));
  const d = await fetchJson(`/semantic?q=${encodeURIComponent(query)}&limit=${limit}`);
  const results = d?.results || [];
  if (!results.length) return { error: `No semantic results for "${query}"` };
  emit(results.map((r) => `${r.book} ${r.chapter}:${r.verse}`), "semantic");
  const items = results.slice(0, limit).map((r) => `${r.book} ${r.chapter}:${r.verse} — ${r.kjv_text || ""}`.trim()).join("\n");
  return { query, results: items };
}

async function getInterlinear({ ref }) {
  const v = await fetchJson(`/interlinear?ref=${encodeURIComponent(ref)}`);
  if (!v) return { error: `No interlinear for "${ref}"` };
  // REST shape: { verses: [{ words: [...] }] }
  const verse = Array.isArray(v.verses) ? v.verses[0] : v;
  const words = (verse?.words || v.words || v.tokens || []).filter((w) => w.surface);
  if (!words.length) return { error: `No interlinear data for "${ref}"` };
  emit([refLabel(verse)], "interlinear");
  const items = words
    .slice(0, 30)
    .map((w) => `${w.surface}${w.translit ? ` (${w.translit})` : ""} ${w.strongs || ""} — ${w.gloss || ""}`.trim());
  return { ref, words: items };
}

async function graphNeighbors({ ref, q, limit = 10 }) {
  ref = String(ref || "").slice(0, 80);
  q = String(q || "").slice(0, 400);
  limit = Math.max(1, Math.min(parseInt(limit) || 10, 20));
  const params = [];
  if (ref) params.push(`ref=${encodeURIComponent(ref)}`);
  if (q) params.push(`q=${encodeURIComponent(q)}`);
  params.push(`limit=${limit}`);
  const d = await fetchJson(`/graph_neighbors?${params.join("&")}`);
  const results = d?.results || [];
  if (!results.length) return { error: `No graph neighbors for "${ref || q}"` };
  emit(results.map((r) => `${r.book} ${r.chapter}:1`), "graph");
  const items = results.map((r) => `${r.ref} (3D-distance ${r.distance})`).join("\n");
  return { seed: ref || q, neighbors: items };
}

export const leviTools = {
  lookup_verse: {
    description:
      "Look up one Bible verse: KJV text, original Hebrew/Greek words with glosses, cross-references, topics, and commentary. Use this to ground any claim in the actual text before you state it.",
    inputSchema: z.object({
      ref: z.string().describe("Book chapter:verse, e.g. 'Romans 5:1' or 'Genesis 15:6'"),
    }),
    execute: lookupVerse,
  },
  get_cross_refs: {
    description:
      "Get the full cross-reference list for a verse — the verses the Bible itself links to it. Use this to build cross-reference chains of reasoning and to trace a theme across Scripture.",
    inputSchema: z.object({
      ref: z.string().describe("Book chapter:verse"),
    }),
    execute: getCrossRefs,
  },
  search_scripture: {
    description:
      "Search the Bible for verses by topic, phrase, or word. Use this to find where a theme first appears (rule of first mention) or to gather verses on a subject.",
    inputSchema: z.object({
      query: z.string().describe("Topic or phrase to search"),
      limit: z.number().optional().describe("Max results (default 10)"),
    }),
    execute: searchScripture,
  },
  get_interlinear: {
    description:
      "Get the word-by-word interlinear for a verse: surface form, transliteration, Strong's number, and gloss. Use this for precise original-language analysis.",
    inputSchema: z.object({
      ref: z.string().describe("Book chapter:verse"),
    }),
    execute: getInterlinear,
  },
  graph_neighbors: {
    description:
      "Find the chapters nearest to a seed chapter (or to the chapters hit by a phrase) in Levi's 3D graph space — the same spectral layout behind the background brain visualization. Associationally close chapters cluster together, so give it a reference like 'Romans 5' or a phrase, then open the most promising neighboring chapters with lookup_verse. This is free and always available.",
    inputSchema: z.object({
      ref: z.string().optional().describe("Seed reference, e.g. 'Romans 5'"),
      q: z.string().optional().describe("Alternative seed phrase (top search hits become seeds)"),
      limit: z.number().optional().describe("Max neighbor chapters (default 10)"),
    }),
    execute: graphNeighbors,
  },
  semantic_search: {
    description:
      "SEMANTIC verse search over Levi's dense embedding index: find verses that are conceptually closest to a phrase or question even when the exact words don't match. Prefer this when a theme is broader than its vocabulary (grace, resurrection, covenant) or when search_scripture comes back thin. Take the top 2-3 hits and verify each with lookup_verse before citing.",
    inputSchema: z.object({
      query: z.string().describe("The phrase, theme, or question to find verses for"),
      limit: z.number().optional().describe("Max results (default 12)"),
    }),
    execute: semanticSearch,
  },
  lookup_word: {
    description:
      "Look up one Hebrew/Greek word by Strong's number or transliteration: its lexicon gloss and definition, semantic domains, and up to 20 verses where it occurs. Use this when the user asks about a specific word so you can trace its meaning and its other occurrences.",
    inputSchema: z.object({
      q: z.string().describe("Strong's code (e.g. H7225, G4102) or the word/transliteration"),
    }),
    execute: lookupWord,
  },
};
