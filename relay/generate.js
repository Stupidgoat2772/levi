// generate.js — chat + study generation for the Levi relay.
// Ported from Ritual's app/api/chat + app/api/study. Stateless: no tool
// surface, grounding is server-side, credits spend on finish.
import { streamText, isStepCount } from "ai";
import { createOpenAICompatible } from "@ai-sdk/openai-compatible";
import {
  bearerToken,
  createBearerClient,
  proOfferActive,
  brainContext,
  saveStudy,
  CHAT_SYSTEM,
  STUDY_PROMPT,
} from "./lib.js";
import { leviTools } from "./tools.js";

const MAX_CHAT_OUTPUT_TOKENS = 4000; // free model (non-reasoning) — plenty
// Pro chat rides a reasoning model; reasoning tokens count against the output
// budget, so a small cap leaves zero room for the answer on long queries.
// Use the same long-output budget as studies (16384) and max reasoning.
const PRO_CHAT_OUTPUT_TOKENS = parseInt(process.env.RITUAL_MAX_TOKENS || "16384", 10);

const MC_PER_USD = 1000;
const usdToMC = (usd) => Math.max(1, Math.round(usd * MC_PER_USD));

function json(res, status, obj) {
  return res.status(status).json(obj);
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

  const { data: profile } = await supabase
    .from("users")
    .select("subscription, tier, pro_tokens")
    .eq("id", user.id)
    .single();

  const isPaid = profile?.subscription || profile?.tier === "paid";
  const mode = body.mode === "pro" ? "pro" : "free";

  // Pro mode: subscribers always; free users draw from their token pool.
  let usePro = false;
  let useProTokens = false;
  if (mode === "pro") {
    if (isPaid) {
      usePro = true;
    } else {
      useProTokens = proOfferActive() && Number(profile?.pro_tokens || 0) > 0;
      usePro = useProTokens;
      if (!usePro) return json(res, 402, { error: "No pro credits available", code: "no_pro_credits" });
    }
  }

  const key = usePro ? process.env.RITUAL_AI_KEY_PAID : process.env.RITUAL_AI_KEY_FREE;
  if (!key) return json(res, 503, { error: "Generation unavailable — server keys not configured.", code: "keys_missing" });

  const inRate = parseFloat(process.env.RITUAL_PRO_RATE_IN || "0.19");
  const outRate = parseFloat(process.env.RITUAL_PRO_RATE_OUT || "3.03");

  if (usePro && isPaid) {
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

  const result = await streamText({
    model: provider(model),
    system: CHAT_SYSTEM + brain,
    messages: historyMsgs,
    tools: leviTools,
    // Tool loop: the model may look up several verses before answering.
    // The v7 default stop condition bails after one step; cap explicitly.
    stopWhen: isStepCount(10),
    temperature: 0.7,
    maxOutputTokens: usePro ? PRO_CHAT_OUTPUT_TOKENS : MAX_CHAT_OUTPUT_TOKENS,
    providerOptions: {
      openrouter: { reasoning: { effort: process.env.RITUAL_REASONING_EFFORT || "high" } },
    },
    onFinish: async ({ usage }) => {
      const usedTokens = (usage?.inputTokens || 0) + (usage?.outputTokens || 0);
      if (usePro && isPaid) {
        const costUsd = ((usage?.inputTokens || 0) * inRate + (usage?.outputTokens || 0) * outRate) / 1_000_000;
        try {
          await supabase.rpc("spend_credits", {
            p_amount_mc: usdToMC(costUsd),
            p_reason: "chat",
            p_meta: { model: model || "unknown", tokens: usedTokens },
          });
        } catch (e) {
          console.error("[relay] credit spend failed:", e);
        }
      } else if (useProTokens) {
        try {
          await supabase.rpc("spend_pro_tokens", { p_amount: usedTokens });
        } catch (e) {
          console.error("[relay] pro-token spend failed:", e);
        }
      }
    },
  });

  res.setHeader("Content-Type", "text/plain; charset=utf-8");
  res.setHeader("Cache-Control", "no-cache");
  for await (const chunk of result.textStream) res.write(chunk);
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

  const { data: profile } = await supabase.from("users").select("subscription, tier").eq("id", user.id).single();
  const isPaid = profile?.subscription || profile?.tier === "paid";

  const creditsActive = !isPaid && proOfferActive();
  const { data: profileCred } = isPaid
    ? { data: null }
    : await supabase.from("users").select("pro_tokens").eq("id", user.id).single();
  const offerTokens = Number(profileCred?.pro_tokens ?? 0);
  const useOfferCredit = creditsActive && !isPaid && offerTokens > 0;

  const key = isPaid || useOfferCredit ? process.env.RITUAL_AI_KEY_PAID : process.env.RITUAL_AI_KEY_FREE;
  if (!key) return json(res, 503, { error: "Generation unavailable — server keys not configured.", code: "keys_missing" });

  // ── tier caps ────────────────────────────────────────────────
  const MONTHLY_FREE_STUDIES = 15;
  const dailyCapUsd = parseFloat(process.env.RITUAL_PRO_DAILY_CAP_USD || "15.00");
  const now = new Date();
  const monthStartISO = `${now.getFullYear()}-${String(now.getMonth() + 1).padStart(2, "0")}-01`;

  if (!isPaid) {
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
  const model = isPaid || useOfferCredit
    ? process.env.RITUAL_MODEL || "~deepseek/deepseek-pro-latest"
    : process.env.RITUAL_MODEL_FREE || "nvidia/nemotron-3-ultra-550b-a55b:free";
  const maxOutputTokens = isPaid || useOfferCredit
    ? parseInt(process.env.RITUAL_MAX_TOKENS || "16384", 10)
    : parseInt(process.env.RITUAL_MAX_TOKENS_FREE || "8000", 10);
  const inRate = parseFloat(process.env.RITUAL_PRO_RATE_IN || "0.19");
  const outRate = parseFloat(process.env.RITUAL_PRO_RATE_OUT || "3.03");
  const date = now.toISOString().split("T")[0];

  if (isPaid) {
    const { data: bal } = await supabase.from("users").select("credit_balance_mc").maybeSingle();
    const balance = bal?.credit_balance_mc ?? 0;
    const worstUsd = ((2000 + query.length / 3.4) * inRate + maxOutputTokens * outRate) / 1_000_000;
    if (balance < usdToMC(worstUsd)) {
      return json(res, 402, { error: "Your Levi balance is too low for this generation.", code: "insufficient_credits" });
    }
  }

  const result = await streamText({
    model: provider(model),
    prompt: STUDY_PROMPT.replaceAll("{query}", query).replaceAll("{date}", date),
    tools: leviTools,
    // Tool loop: the model may look up several verses before answering.
    // The v7 default stop condition bails after one step; cap explicitly.
    stopWhen: isStepCount(10),
    temperature: 0.7,
    maxOutputTokens,
    providerOptions: {
      openrouter: { reasoning: { effort: process.env.RITUAL_REASONING_EFFORT || "high" } },
    },
    onFinish: async ({ text, usage }) => {
      const costUsd = ((usage?.inputTokens || 0) * inRate + (usage?.outputTokens || 0) * outRate) / 1_000_000;
      await saveStudy({ supabase, userId: user.id, markdown: text, query, date, cost: costUsd });
      if (isPaid) {
        try {
          await supabase.rpc("spend_credits", {
            p_amount_mc: usdToMC(costUsd),
            p_reason: "study",
            p_meta: { model: model || "unknown", query: query.slice(0, 120), tokens: (usage?.inputTokens || 0) + (usage?.outputTokens || 0) },
          });
        } catch (e) {
          console.error("[relay] credit spend failed after generation:", e);
        }
      } else if (useOfferCredit) {
        const usedTokens = (usage?.inputTokens || 0) + (usage?.outputTokens || 0);
        try {
          await supabase.rpc("spend_pro_tokens", { p_amount: usedTokens });
        } catch (e) {
          console.error("[relay] pro-token spend failed after generation:", e);
        }
      }
    },
  });

  res.setHeader("Content-Type", "text/plain; charset=utf-8");
  res.setHeader("Cache-Control", "no-cache");
  for await (const chunk of result.textStream) res.write(chunk);
  res.end();
}
