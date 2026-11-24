// server.js — Levi generation relay. Streams OpenRouter chat/study with no
// serverless duration cap. Stateless; JWT-authed; no tool surface.
import express from "express";
import { chatGenerate, studyGenerate } from "./generate.js";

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

const port = parseInt(process.env.PORT || "8787", 10);
const host = process.env.HOST || "127.0.0.1"; // loopback only; Caddy fronts the TLS
app.listen(port, host, () => console.log(`[relay] levi-relay listening on ${host}:${port}`));
