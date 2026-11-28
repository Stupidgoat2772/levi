// server.js — Levi generation relay. Streams OpenRouter chat/study with no
// serverless duration cap. Stateless; JWT-authed; no tool surface.
import express from "express";
import { chatGenerate, studyGenerate, verseGenerate, wordGenerate } from "./generate.js";
import { setRelataHook } from "./tools.js";

const app = express();
app.use(express.json({ limit: "1mb" }));

// CORS: the browser calls this cross-origin from the Ritual frontend. Auth is
// the Supabase JWT (not CORS), so a permissive origin is fine behind Caddy.
app.use((req, res, next) => {
  res.setHeader("Access-Control-Allow-Origin", "*");
  res.setHeader("Access-Control-Allow-Methods", "GET,POST,OPTIONS");
  res.setHeader("Access-Control-Allow-Headers", "Authorization, Content-Type, X-User-Id");
  if (req.method === "OPTIONS") return res.sendStatus(204);
  next();
});

// ── relata pulse stream ───────────────────────────────────────────────────
// Every tool call emits the canonical refs Levi pulled. Clients (the brain
// visualizer) subscribe here and pulse those synapses. No user identity,
// no content — just book chapter:verse strings with timestamps.
const relataEvents = []; // { refs: string[], t: number }
const sseClients = new Set();
setRelataHook((refs, kind, t, meta) => {
  const ev = { refs: refs.slice(0, 32), kind: kind || "relata", t };
  if (meta) ev.meta = meta;
  relataEvents.push(ev);
  if (relataEvents.length > 200) relataEvents.splice(0, relataEvents.length - 200);
  const line = `data: ${JSON.stringify(ev)}\n\n`;
  for (const c of sseClients) {
    try { c.write(line); } catch { /* client gone */ }
  }
});

app.get("/events", (req, res) => {
  res.setHeader("Content-Type", "text/event-stream");
  res.setHeader("Cache-Control", "no-cache, no-transform");
  res.setHeader("Connection", "keep-alive");
  res.flushHeaders();
  for (const ev of relataEvents.slice(-20)) res.write(`data: ${JSON.stringify(ev)}\n\n`);
  sseClients.add(res);
  const beat = setInterval(() => {
    try { res.write(": ping\n\n"); } catch { clearInterval(beat); }
  }, 25000);
  req.on("close", () => {
    clearInterval(beat);
    sseClients.delete(res);
  });
});

app.get("/health", (req, res) => res.json({ ok: true, ts: Date.now() }));

app.post("/chat", (req, res) => {
  chatGenerate(req, res).catch((e) => {
    console.error("[relay] chat error:", e);
    if (!res.headersSent) res.status(500).json({ error: "Generation failed", code: "internal" });
    else res.end();
  });
});

app.post("/study", (req, res) => {
  studyGenerate(req, res).catch((e) => {
    console.error("[relay] study error:", e);
    if (!res.headersSent) res.status(500).json({ error: "Generation failed", code: "internal" });
    else res.end();
  });
});

app.post("/verse", (req, res) => {
  verseGenerate(req, res).catch((e) => {
    console.error("[relay] verse error:", e);
    if (!res.headersSent) res.status(500).json({ error: "Generation failed", code: "internal" });
    else res.end();
  });
});

app.post("/word", (req, res) => {
  wordGenerate(req, res).catch((e) => {
    console.error("[relay] word error:", e);
    if (!res.headersSent) res.status(500).json({ error: "Generation failed", code: "internal" });
    else res.end();
  });
});

const port = parseInt(process.env.PORT || "8787", 10);
const host = process.env.HOST || "127.0.0.1"; // loopback only; Caddy fronts the TLS
app.listen(port, host, () => console.log(`[relay] levi-relay listening on ${host}:${port}`));
