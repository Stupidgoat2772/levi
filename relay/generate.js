// generate.js — chat + study generation for the Levi relay.
// Levi calls his scripture tools here (read-only, bounded). A fallback
// guarantees the user never gets a blank: if the tool loop ends without an
// answer, we force one final no-tools generation with the gathered data.
//
// Credit currency: output tokens. 1 credit = 30,000 output tokens (a deep pro
// study at max reasoning). Admins are paid-tier but spend the token pool,
// which auto-refills to 3 credits when below 1 credit's worth.
import { streamText, isStepCount } from "ai";
import { z } from "zod";
import { createOpenAICompatible } from "@ai-sdk/openai-compatible";
import {
  bearerToken,
  createBearerClient,
  proOfferActive,
  brainContext,
  saveStudy,
  CHAT_SYSTEM,
  STUDY_PROMPT,
  VERSE_PROMPT,
  WORD_PROMPT,
  parseStudy,
} from "./lib.js";
import { leviTools, emitWatch } from "./tools.js";
import { rateLimit } from "./rate.js";

const MAX_CHAT_OUTPUT_TOKENS = 8000; // free chat — room for max reasoning + answer (ceiling, not target)
const PRO_CHAT_OUTPUT_TOKENS = parseInt(process.env.RITUAL_MAX_TOKENS || "16384", 10);

const MC_PER_USD = 1000;
const usdToMC = (usd) => Math.max(1, Math.round(usd * MC_PER_USD));

// How many model calls (steps) the tool loop may take before we cut it off.
const TOOL_STEPS = 10;


// makeSaveStudyTool — Levi's ONLY write tool. Append-only: creates one new
// study row for the signed-in caller. The model supplies title + markdown
// ONLY — user_id comes from the authenticated session, never from the model,
// and RLS ("own rows only") re-enforces it at the database. No update, no
// delete, no overwrite. Sizes are capped by the schema.
function makeSaveStudyTool(supabase, userId, saves) {
  return {
    description:
      "Save a markdown study into the signed-in user's own study library. Append-only — it creates a new saved study; it cannot modify or delete anything. Use only when the user asks you to save, write, or record a study for them.",
    inputSchema: z.object({
      title: z.string().max(160).describe("Short study title"),
      markdown: z.string().max(100000).describe("The full study body in markdown"),
    }),
    execute: async ({ title, markdown }) => {
      const date = new Date().toISOString().split("T")[0];
      const md = String(markdown || "").slice(0, 100000);
      const { slug } = parseStudy(md, title || "", date);
      const { data, error } = await supabase
        .from("studies")
        .insert({
          user_id: userId,
          title: String(title || "").slice(0, 160) || `Study ${date}`,
          slug,
          markdown: md,
          study_date: date,
          cost: 0,
        })
        .select("id, slug")
        .maybeSingle();
      if (error) return { error: "Could not save: " + error.message };
      if (saves) saves.push({ id: data.id, slug: data.slug, title: String(title || "").slice(0, 160) });
      return { saved: true, id: data.id, slug: data.slug };
    },
  };
}

function json(res, status, obj) {
  return res.status(status).json(obj);
}

// streamWithToolsFallback — run the tool loop and stream to res. If the loop
// ends without any visible answer text, run a forced no-tools generation with
// the gathered tool data injected, so a blank is impossible.
async function streamWithToolsFallback({ res, provider, model, system, prompt, messages, temperature, maxOutputTokens, onText, writeTool, saves, semanticEnabled = false }) {
  const gathered = [];
  const tierNote = semanticEnabled
    ? "\n\nCOMPUTE ROUTE: this request runs on Pro compute (the paid model + pro credits are being spent)."
    : "\n\nCOMPUTE ROUTE: this request runs on Free compute (the free model; no pro credits are being spent).";

  // ── thought-watcher ─────────────────────────────────────────────────────
  // Scans the generation stream (visible text AND reasoning deltas) for
  // anything that exists in the DB: verse refs in any form, Strong's codes,
  // original Hebrew/Greek words and pericope chunks, transliterations.
  // Every hit pulses the corresponding synapse on the brain animator.
  const LEVI_BASE = (process.env.LEVI_API_URL || "http://127.0.0.1:8777").replace(/\/+$/, "");
  const WATCH_HEADERS = {
    "Content-Type": "application/json",
    ...(process.env.LEVI_API_KEY ? { Authorization: `Bearer ${process.env.LEVI_API_KEY}` } : {}),
  };
  let watcherBuf = "";
  let watcherTimer = null;

  // ── pulse time gate ───────────────────────────────────────────────────
  // A dense answer can match dozens of verses at once. Instead of one
  // white-out, hits queue and drain 2-3 at a time on a soft cadence, so
  // the brain reads as thinking — a cascade, not an explosion.
  const pulseQueue = [];
  let pulseDrainer = null;
  let lastMeta = "";
  const drainPulses = () => {
    pulseDrainer = null;
    if (!pulseQueue.length) return;
    const n = Math.min(2 + (Math.random() < 0.4 ? 1 : 0), pulseQueue.length);
    emitWatch(pulseQueue.splice(0, n), "think");
    if (pulseQueue.length) pulseDrainer = setTimeout(drainPulses, 340 + Math.random() * 220);
  };
  const enqueuePulse = (refs) => {
    for (const r of refs || []) {
      if (pulseQueue.length >= 48 || pulseQueue.includes(r)) continue;
      pulseQueue.push(r);
    }
    if (!pulseDrainer) pulseDrainer = setTimeout(drainPulses, 260);
  };

  const flushWatcher = () => {
    if (watcherTimer) { clearTimeout(watcherTimer); watcherTimer = null; }
    const s = watcherBuf;
    watcherBuf = "";
    if (!s || s.trim().length < 12) return;
    fetch(`${LEVI_BASE}/match`, {
      method: "POST",
      headers: WATCH_HEADERS,
      body: JSON.stringify({ text: s.slice(0, 4000) }),
    })
      .then((r) => (r && r.ok ? r.json() : null))
      .then((d) => {
        if (!d) return;
        if (d.verses && d.verses.length) enqueuePulse(d.verses.slice(0, 32));
        const meta = JSON.stringify({ s: d?.strongs || [], w: d?.words || [] });
        if (meta !== lastMeta && (d?.strongs?.length || d?.words?.length)) {
          lastMeta = meta;
          if (d.strongs && d.strongs.length) emitWatch(null, "think-strongs", { strongs: d.strongs });
          if (d.words && d.words.length) emitWatch(null, "think-word", { words: d.words });
        }
      })
      .catch(() => {});
  };

  const run = async (toolsEnabled, extraContext) => {
    const opts = {
      model: provider(model),
      temperature,
      maxOutputTokens,
      providerOptions: {
        openrouter: { reasoning: { effort: process.env.RITUAL_REASONING_EFFORT || "max" } },
      },
      onChunk: (info) => {
        const c = info && info.chunk;
        const t = c ? c.textDelta || c.text || c.reasoning || "" : "";
        if (!t) return;
        watcherBuf += typeof t === "string" ? t : "";
        if (watcherBuf.length >= 320) flushWatcher();
        else if (!watcherTimer) watcherTimer = setTimeout(flushWatcher, 650);
      },
      onFinish: (info) => {
        flushWatcher();
        onText(info);
      },
    };
    if (system != null) opts.system = system + tierNote + (extraContext || "");
    if (prompt != null) opts.prompt = prompt + tierNote + (extraContext || "");
    if (messages != null) opts.messages = messages;
    if (toolsEnabled) {
      // semantic_search is available on every route now: its embed cost is
      // negligible (bge-m3 ~1e-8/M; a query is ~10 tokens) and abuse is
      // bounded by the relay rate limit. Always copy; never mutate the
      // shared leviTools registry (the old unconditional delete stripped
      // semantic_search from EVERY request and mutated leviTools for the
      // process lifetime).
      const toolsBase = { ...leviTools };
      if (!semanticEnabled) delete toolsBase.semantic_search;
      opts.tools = toolsBase;
      opts.tools = writeTool ? { ...opts.tools, save_study: writeTool } : opts.tools;
      console.log("[relay] tools for this request:", Object.keys(opts.tools).join(", "));
      opts.stopWhen = isStepCount(TOOL_STEPS);
      opts.onStepFinish = (step) => {
        for (const tr of step.toolResults || []) {
          gathered.push({ [tr.toolName]: tr.output });
        }
      };
    }
    return streamText(opts);
  };

  const drain = async (toolsEnabled, extraContext) => {
    const r = await run(toolsEnabled, extraContext);
    let t = "";
    for await (const chunk of r.textStream) {
      res.write(chunk);
      t += chunk;
    }
    return t;
  };

  let text = "";
  let failed = false;
  try {
    text = await drain(true, "");
  } catch (err) {
    // Provider-side stalls (AI_StreamProviderError timeouts) must never leave
    // the client on infinite dots: one visible grace note + one retry, then
    // a polite close.
    console.error("[relay] stream attempt 1 failed:", err?.message || err);
    res.write("\n\n*The model stream stalled — giving it one more try…*\n\n");
    try {
      text = await drain(true, "");
    } catch (err2) {
      console.error("[relay] stream attempt 2 failed:", err2?.message || err2);
      failed = true;
      res.write("\n\n*Levi's line to the model went quiet (provider timeout). Ask again in a moment — or switch to Pro, which rides the paid line.*\n");
    }
  }

  if (!failed && !text.trim() && gathered.length) {
    console.error(`[relay] tool loop ended without an answer (${gathered.length} lookups) — forcing fallback`);
    const block = JSON.stringify(gathered).slice(0, 16000);
    const extra =
      `\n\nCRITICAL: You gathered this scripture data with your tools but stopped before writing the answer. ` +
      `Here is everything you gathered:\n${block}\n\nNow write the final answer using this data. ` +
      `Do not call any tools. Write the answer now.`;
    try {
      await drain(false, extra);
    } catch (err3) {
      console.error("[relay] fallback stream failed:", err3?.message || err3);
      res.write("\n\n*The model went quiet again — ask once more.*\n");
    }
  }

  // Studies Levi saved via the write tool become clickable links in the chat.
  if (!failed) {
    for (const s of saves || []) {
      const safeTitle = String(s.title || "Study").replace(/[|\]]/g, "–").slice(0, 160);
      res.write(`\n\n[[study:${s.id}|${safeTitle}]]\n\n`);
    }
  }
  res.end();
}

// ── chat ───────────────────────────────────────────────────────
export async function chatGenerate(req, res) {
  const token = bearerToken(req);
  if (!token) return json(res, 401, { error: "Login required. Open Account to sign in.", code: "auth_required" });
  const supabase = createBearerClient(token);
  const { data: { user } } = await supabase.auth.getUser();
  if (!user) return json(res, 401, { error: "Login required. Open Account to sign in.", code: "auth_required" });

  const body = req.body || {};
  const history = Array.isArray(body.messages) ? body.messages.slice(-12) : [];
  if (!history.length) return json(res, 400, { error: "Empty message" });

  // Per-user generation rate limit (tight loop -> 429, not a quota burn).
  if (!rateLimit(user.id, 30, 5 * 60 * 1000)) {
    return json(res, 429, { error: "Slow down — too many requests. Try again in a moment.", code: "rate_limited" });
  }

  const { data: profile } = await supabase
    .from("users")
    .select("subscription, tier, is_admin, pro_tokens")
    .eq("id", user.id)
    .single();

  const isPaid = profile?.subscription || profile?.tier === "paid";
  const isAdmin = !!profile?.is_admin;

  // Admin refill: top the token pool up to 3 credits when below 1 credit.
  if (isAdmin) {
    try {
      await supabase.rpc("admin_replenish_tokens");
    } catch (e) {
      console.error("[relay] admin replenish failed:", e);
    }
  }

  let proTokens = Number(profile?.pro_tokens ?? 0);
  if (isAdmin) {
    const { data: fresh } = await supabase.from("users").select("pro_tokens").eq("id", user.id).maybeSingle();
    proTokens = Number(fresh?.pro_tokens ?? proTokens);
  }

  const mode = body.mode === "pro" ? "pro" : "free";
  let usePro = false;
  let useTokens = false; // token-currency spenders: admins + offer users
  if (mode === "pro") {
    if (isPaid || isAdmin) {
      usePro = true;
      useTokens = !isPaid; // admin spends tokens; subscribers spend mLC
    } else {
      useTokens = proOfferActive() && proTokens > 0;
      usePro = useTokens;
      if (!usePro) return json(res, 402, { error: "No pro credits available", code: "no_pro_credits" });
    }
  }

  const key = usePro ? process.env.RITUAL_AI_KEY_PAID : process.env.RITUAL_AI_KEY_FREE;
  if (!key) return json(res, 503, { error: "Generation unavailable — server keys not configured.", code: "keys_missing" });

  // Actual deepseek-pro-latest pricing ($/M tokens), for subscriber mLC spend.
  const inRate = parseFloat(process.env.RITUAL_PRO_RATE_IN || "0.171");
  const outRate = parseFloat(process.env.RITUAL_PRO_RATE_OUT || "5.00");

  if (usePro && isPaid && !isAdmin) {
    const { data: bal } = await supabase.from("users").select("credit_balance_mc").maybeSingle();
    const balance = bal?.credit_balance_mc ?? 0;
    const histTokens = history.reduce((n, m) => n + Math.ceil((m.text?.length || 0) / 3.4), 0);
    const worstUsd = ((histTokens + 1500) * inRate + PRO_CHAT_OUTPUT_TOKENS * outRate) / 1_000_000;
    if (balance < usdToMC(worstUsd)) {
      return json(res, 402, { error: "Your Levi balance is too low for this generation.", code: "insufficient_credits" });
    }
  }

  const provider = createOpenAICompatible({
    name: "openrouter",
    baseURL: "https://openrouter.ai/api/v1",
    apiKey: key,
  });
  const model = usePro
    ? process.env.RITUAL_MODEL || "~deepseek/deepseek-pro-latest"
    : process.env.RITUAL_MODEL_FREE || "nvidia/nemotron-3-ultra-550b-a55b:free";

  const historyMsgs = history.map((m) => ({
    role: m.role === "assistant" ? "assistant" : "user",
    content: String(m.text || ""),
  }));

  let brain = "";
  try {
    const [nbRes, stRes] = await Promise.all([
      supabase.from("notebooks").select("title, notes").eq("user_id", user.id).order("updated_at", { ascending: false }).limit(4),
      supabase.from("studies").select("title, query").eq("user_id", user.id).order("created_at", { ascending: false }).limit(5),
    ]);
    brain = brainContext(nbRes.data || [], stRes.data || []);
  } catch {
    brain = "";
  }

  res.setHeader("Content-Type", "text/plain; charset=utf-8");
  res.setHeader("Cache-Control", "no-cache");

  const chatSaves = [];
  await streamWithToolsFallback({
    res,
    provider,
    model,
    semanticEnabled: true,
    system: CHAT_SYSTEM + brain,
    messages: historyMsgs,
    temperature: 0.7,
    maxOutputTokens: usePro ? PRO_CHAT_OUTPUT_TOKENS : MAX_CHAT_OUTPUT_TOKENS,
    writeTool: makeSaveStudyTool(supabase, user.id, chatSaves),
    saves: chatSaves,
    onText: async ({ usage }) => {
      // Spend OUTPUT tokens only — input is ~30x cheaper per token and cached.
      const spent = usage?.outputTokens || 0;
      if (usePro && isPaid && !isAdmin) {
        const costUsd = ((usage?.inputTokens || 0) * inRate + spent * outRate) / 1_000_000;
        try {
          await supabase.rpc("spend_credits", {
            p_amount_mc: usdToMC(costUsd),
            p_reason: "chat",
            p_meta: { model: model || "unknown", tokens: spent },
          });
        } catch (e) {
          console.error("[relay] credit spend failed:", e);
        }
      } else if (useTokens) {
        try {
          await supabase.rpc("spend_pro_tokens", { p_amount: spent });
        } catch (e) {
          console.error("[relay] pro-token spend failed:", e);
        }
      }
    },
  });

  res.end();
}

// ── study ──────────────────────────────────────────────────────
export async function studyGenerate(req, res) {
  const token = bearerToken(req);
  if (!token) return json(res, 401, { error: "Login required. Open Account to sign in.", code: "auth_required" });
  const supabase = createBearerClient(token);
  const { data: { user } } = await supabase.auth.getUser();
  if (!user) return json(res, 401, { error: "Login required. Open Account to sign in.", code: "auth_required" });

  const body = req.body || {};
  const query = String(body.query || "").trim();
  if (!query) return json(res, 400, { error: "Empty query" });

  if (!rateLimit(user.id, 30, 5 * 60 * 1000)) {
    return json(res, 429, { error: "Slow down — too many requests. Try again in a moment.", code: "rate_limited" });
  }

  const { data: profile } = await supabase.from("users").select("subscription, tier, is_admin").eq("id", user.id).single();
  const isPaid = profile?.subscription || profile?.tier === "paid";
  const isAdmin = !!profile?.is_admin;

  // Admin refill: top the token pool up to 3 credits when below 1 credit.
  if (isAdmin) {
    try {
      await supabase.rpc("admin_replenish_tokens");
    } catch (e) {
      console.error("[relay] admin replenish failed:", e);
    }
  }

  const { data: profileCred } = await supabase.from("users").select("pro_tokens").eq("id", user.id).maybeSingle();
  const tokens = Number(profileCred?.pro_tokens ?? 0);

  // Token-currency spenders: admins always; free users with offer credits.
  const useTokens = isAdmin || (!isPaid && proOfferActive() && tokens > 0);

  const key = isPaid || useTokens ? process.env.RITUAL_AI_KEY_PAID : process.env.RITUAL_AI_KEY_FREE;
  if (!key) return json(res, 503, { error: "Generation unavailable — server keys not configured.", code: "keys_missing" });

  // ── tier caps ────────────────────────────────────────────────
  const MONTHLY_FREE_STUDIES = 15;
  const dailyCapUsd = parseFloat(process.env.RITUAL_PRO_DAILY_CAP_USD || "15.00");
  const now = new Date();
  const monthStartISO = `${now.getFullYear()}-${String(now.getMonth() + 1).padStart(2, "0")}-01`;

  if (!isPaid && !isAdmin) {
    const { count } = await supabase
      .from("studies")
      .select("id", { count: "exact", head: true })
      .eq("user_id", user.id)
      .gte("study_date", monthStartISO);
    if ((count || 0) >= MONTHLY_FREE_STUDIES) {
      return json(res, 429, { error: `Free plan limit reached: ${MONTHLY_FREE_STUDIES} studies this month.`, code: "monthly_limit" });
    }
  } else {
    const dayStart = new Date(now);
    dayStart.setHours(0, 0, 0, 0);
    const { data: todayRows } = await supabase
      .from("studies")
      .select("cost")
      .eq("user_id", user.id)
      .gte("created_at", dayStart.toISOString());
    const dailyCost = (todayRows || []).reduce((sum, r) => sum + (r.cost || 0), 0);
    if (dailyCost >= dailyCapUsd) {
      return json(res, 429, { error: "Daily generation budget reached. It resets at midnight (UTC).", code: "daily_credit_limit" });
    }
  }

  const provider = createOpenAICompatible({
    name: "openrouter",
    baseURL: "https://openrouter.ai/api/v1",
    apiKey: key,
  });
  const model = isPaid || useTokens
    ? process.env.RITUAL_MODEL || "~deepseek/deepseek-pro-latest"
    : process.env.RITUAL_MODEL_FREE || "nvidia/nemotron-3-ultra-550b-a55b:free";
  const maxOutputTokens = isPaid || useTokens
    ? parseInt(process.env.RITUAL_MAX_TOKENS || "16384", 10)
    : parseInt(process.env.RITUAL_MAX_TOKENS_FREE || "8000", 10);
  const inRate = parseFloat(process.env.RITUAL_PRO_RATE_IN || "0.171");
  const outRate = parseFloat(process.env.RITUAL_PRO_RATE_OUT || "5.00");
  const date = now.toISOString().split("T")[0];

  if (isPaid && !isAdmin) {
    const { data: bal } = await supabase.from("users").select("credit_balance_mc").maybeSingle();
    const balance = bal?.credit_balance_mc ?? 0;
    const worstUsd = ((2000 + query.length / 3.4) * inRate + maxOutputTokens * outRate) / 1_000_000;
    if (balance < usdToMC(worstUsd)) {
      return json(res, 402, { error: "Your Levi balance is too low for this generation.", code: "insufficient_credits" });
    }
  }

  res.setHeader("Content-Type", "text/plain; charset=utf-8");
  res.setHeader("Cache-Control", "no-cache");

  await streamWithToolsFallback({
    res,
    provider,
    model,
    semanticEnabled: true,
    prompt: STUDY_PROMPT.replaceAll("{query}", query).replaceAll("{date}", date),
    temperature: 0.7,
    maxOutputTokens,
    onText: async ({ text, usage }) => {
      const spent = usage?.outputTokens || 0;
      const costUsd = ((usage?.inputTokens || 0) * inRate + spent * outRate) / 1_000_000;
      if (text && text.trim()) {
        await saveStudy({ supabase, userId: user.id, markdown: text, query, date, cost: costUsd });
      }
      if (isPaid && !isAdmin) {
        try {
          await supabase.rpc("spend_credits", {
            p_amount_mc: usdToMC(costUsd),
            p_reason: "study",
            p_meta: { model: model || "unknown", query: query.slice(0, 120), tokens: spent },
          });
        } catch (e) {
          console.error("[relay] credit spend failed after generation:", e);
        }
      } else if (useTokens) {
        try {
          await supabase.rpc("spend_pro_tokens", { p_amount: spent });
        } catch (e) {
          console.error("[relay] pro-token spend failed after generation:", e);
        }
      }
    },
  });

  res.end();
}

// ── verse teaching ("Ask Levi about this verse") ────────────────
export async function verseGenerate(req, res) {
  const token = bearerToken(req);
  if (!token) return json(res, 401, { error: "Login required. Open Account to sign in.", code: "auth_required" });
  const supabase = createBearerClient(token);
  const { data: { user } } = await supabase.auth.getUser();
  if (!user) return json(res, 401, { error: "Login required. Open Account to sign in.", code: "auth_required" });

  const body = req.body || {};
  const ref = String(body.ref || "").trim();
  const text = String(body.text || "").trim();
  if (!ref || !text) return json(res, 400, { error: "ref and text required" });
  if (text.length > 20000) return json(res, 400, { error: "Verse text too long" });

  if (!rateLimit(user.id, 30, 5 * 60 * 1000)) {
    return json(res, 429, { error: "Slow down — too many requests. Try again in a moment.", code: "rate_limited" });
  }

  const { data: profile } = await supabase
    .from("users")
    .select("subscription, tier, is_admin, pro_tokens")
    .eq("id", user.id)
    .single();

  const isPaid = profile?.subscription || profile?.tier === "paid";
  const isAdmin = !!profile?.is_admin;

  if (isAdmin) {
    try {
      await supabase.rpc("admin_replenish_tokens");
    } catch (e) {
      console.error("[relay] admin replenish failed:", e);
    }
  }

  let proTokens = Number(profile?.pro_tokens ?? 0);
  if (isAdmin) {
    const { data: fresh } = await supabase.from("users").select("pro_tokens").eq("id", user.id).maybeSingle();
    proTokens = Number(fresh?.pro_tokens ?? proTokens);
  }

  // Follows the chat switcher's mode (the client sends it).
  const mode = body.mode === "pro" ? "pro" : "free";
  let usePro = false;
  let useTokens = false;
  if (mode === "pro") {
    if (isPaid || isAdmin) {
      usePro = true;
      useTokens = !isPaid;
    } else {
      useTokens = proOfferActive() && proTokens > 0;
      usePro = useTokens;
      if (!usePro) return json(res, 402, { error: "No pro credits available", code: "no_pro_credits" });
    }
  }

  const key = usePro ? process.env.RITUAL_AI_KEY_PAID : process.env.RITUAL_AI_KEY_FREE;
  if (!key) return json(res, 503, { error: "Generation unavailable — server keys not configured.", code: "keys_missing" });

  const inRate = parseFloat(process.env.RITUAL_PRO_RATE_IN || "0.171");
  const outRate = parseFloat(process.env.RITUAL_PRO_RATE_OUT || "5.00");

  if (usePro && isPaid && !isAdmin) {
    const { data: bal } = await supabase.from("users").select("credit_balance_mc").maybeSingle();
    const balance = bal?.credit_balance_mc ?? 0;
    const worstUsd = ((2000 + text.length / 3.4) * inRate + PRO_CHAT_OUTPUT_TOKENS * outRate) / 1_000_000;
    if (balance < usdToMC(worstUsd)) {
      return json(res, 402, { error: "Your Levi balance is too low for this generation.", code: "insufficient_credits" });
    }
  }

  const provider = createOpenAICompatible({
    name: "openrouter",
    baseURL: "https://openrouter.ai/api/v1",
    apiKey: key,
  });
  const model = usePro
    ? process.env.RITUAL_MODEL || "~deepseek/deepseek-pro-latest"
    : process.env.RITUAL_MODEL_FREE || "nvidia/nemotron-3-ultra-550b-a55b:free";

  res.setHeader("Content-Type", "text/plain; charset=utf-8");
  res.setHeader("Cache-Control", "no-cache");

  const verseSaves = [];
  await streamWithToolsFallback({
    res,
    provider,
    model,
    semanticEnabled: true,
    prompt: VERSE_PROMPT.replaceAll("{ref}", ref).replaceAll("{text}", text),
    temperature: 0.7,
    maxOutputTokens: usePro ? PRO_CHAT_OUTPUT_TOKENS : MAX_CHAT_OUTPUT_TOKENS,
    writeTool: makeSaveStudyTool(supabase, user.id, verseSaves),
    saves: verseSaves,
    onText: async ({ usage }) => {
      const spent = usage?.outputTokens || 0;
      if (usePro && isPaid && !isAdmin) {
        const costUsd = ((usage?.inputTokens || 0) * inRate + spent * outRate) / 1_000_000;
        try {
          await supabase.rpc("spend_credits", {
            p_amount_mc: usdToMC(costUsd),
            p_reason: "verse",
            p_meta: { model: model || "unknown", ref: ref.slice(0, 60) },
          });
        } catch (e) {
          console.error("[relay] credit spend failed:", e);
        }
      } else if (useTokens) {
        try {
          await supabase.rpc("spend_pro_tokens", { p_amount: spent });
        } catch (e) {
          console.error("[relay] pro-token spend failed:", e);
        }
      }
    },
  });

  res.end();
}


// ── word ────────────────────────────────────────────────────────
async function wordGenerate(req, res) {
  const token = bearerToken(req);
  if (!token) return json(res, 401, { error: "Login required. Open Account to sign in.", code: "auth_required" });
  const supabase = createBearerClient(token);
  const { data: { user } } = await supabase.auth.getUser();
  if (!user) return json(res, 401, { error: "Login required. Open Account to sign in.", code: "auth_required" });

  const body = req.body || {};
  const surface = String(body.surface || "").trim();
  const translit = String(body.translit || "").trim();
  const strongs = String(body.strongs || "").trim();
  const gloss = String(body.gloss || "").trim();
  const definition = String(body.definition || "").trim();
  const morph = String(body.morph || "").trim();
  const ref = String(body.ref || "").trim();
  const domains = Array.isArray(body.domains) ? body.domains.map(String).join(", ") : String(body.domains || "").trim();

  if (!ref) return json(res, 400, { error: "word source ref required" });
  if (!surface && !strongs) return json(res, 400, { error: "surface or strongs required" });
  if (definition.length > 20000) return json(res, 400, { error: "Word definition too long" });

  if (!rateLimit(user.id, 30, 5 * 60 * 1000)) {
    return json(res, 429, { error: "Slow down — too many requests. Try again in a moment.", code: "rate_limited" });
  }

  const { data: profile } = await supabase
    .from("users")
    .select("subscription, tier, is_admin, pro_tokens")
    .eq("id", user.id)
    .single();

  const isPaid = profile?.subscription || profile?.tier === "paid";
  const isAdmin = !!profile?.is_admin;

  if (isAdmin) {
    try {
      await supabase.rpc("admin_replenish_tokens");
    } catch (e) {
      console.error("[relay] admin replenish failed:", e);
    }
  }

  let proTokens = Number(profile?.pro_tokens ?? 0);
  if (isAdmin) {
    const { data: fresh } = await supabase.from("users").select("pro_tokens").eq("id", user.id).maybeSingle();
    proTokens = Number(fresh?.pro_tokens ?? proTokens);
  }

  const mode = body.mode === "pro" ? "pro" : "free";
  let usePro = false;
  let useTokens = false;
  if (mode === "pro") {
    if (isPaid || isAdmin) {
      usePro = true;
      useTokens = !isPaid;
    } else {
      useTokens = proOfferActive() && proTokens > 0;
      usePro = useTokens;
      if (!usePro) return json(res, 402, { error: "No pro credits available", code: "no_pro_credits" });
    }
  }

  const key = usePro ? process.env.RITUAL_AI_KEY_PAID : process.env.RITUAL_AI_KEY_FREE;
  if (!key) return json(res, 503, { error: "Generation unavailable — server keys not configured.", code: "keys_missing" });

  const inRate = parseFloat(process.env.RITUAL_PRO_RATE_IN || "0.171");
  const outRate = parseFloat(process.env.RITUAL_PRO_RATE_OUT || "5.00");

  if (usePro && isPaid && !isAdmin) {
    const { data: bal } = await supabase.from("users").select("credit_balance_mc").maybeSingle();
    const balance = bal?.credit_balance_mc ?? 0;
    const worstUsd = ((2000 + definition.length / 3.4) * inRate + PRO_CHAT_OUTPUT_TOKENS * outRate) / 1_000_000;
    if (balance < usdToMC(worstUsd)) {
      return json(res, 402, { error: "Your Levi balance is too low for this generation.", code: "insufficient_credits" });
    }
  }

  const provider = createOpenAICompatible({
    name: "openrouter",
    baseURL: "https://openrouter.ai/api/v1",
    apiKey: key,
  });
  const model = usePro
    ? process.env.RITUAL_MODEL || "~deepseek/deepseek-pro-latest"
    : process.env.RITUAL_MODEL_FREE || "nvidia/nemotron-3-ultra-550b-a55b:free";

  res.setHeader("Content-Type", "text/plain; charset=utf-8");
  res.setHeader("Cache-Control", "no-cache");

  const wordSaves = [];
  await streamWithToolsFallback({
    res,
    provider,
    model,
    semanticEnabled: true,
    prompt: WORD_PROMPT
      .replaceAll("{surface}", surface)
      .replaceAll("{translit}", translit)
      .replaceAll("{strongs}", strongs)
      .replaceAll("{gloss}", gloss)
      .replaceAll("{definition}", definition)
      .replaceAll("{morph}", morph)
      .replaceAll("{domains}", domains)
      .replaceAll("{ref}", ref),
    temperature: 0.7,
    maxOutputTokens: usePro ? PRO_CHAT_OUTPUT_TOKENS : MAX_CHAT_OUTPUT_TOKENS,
    writeTool: makeSaveStudyTool(supabase, user.id, wordSaves),
    saves: wordSaves,
    onText: async ({ usage }) => {
      const spent = usage?.outputTokens || 0;
      if (usePro && isPaid && !isAdmin) {
        const costUsd = ((usage?.inputTokens || 0) * inRate + spent * outRate) / 1_000_000;
        try {
          await supabase.rpc("spend_credits", {
            p_amount_mc: usdToMC(costUsd),
            p_reason: "word",
            p_meta: { model: model || "unknown", ref: ref.slice(0, 60) },
          });
        } catch (e) {
          console.error("[relay] credit spend failed:", e);
        }
      } else if (useTokens) {
        try {
          await supabase.rpc("spend_pro_tokens", { p_amount: spent });
        } catch (e) {
          console.error("[relay] pro-token spend failed:", e);
        }
      }
    },
  });

  res.end();
}

export { wordGenerate };
