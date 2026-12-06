// Central view of environment configuration + which integrations are live.

import type { IntegrationStatus } from "./types";

export const config = {
  apify: {
    token: process.env.APIFY_TOKEN,
    actors: {
      tiktok: process.env.APIFY_TIKTOK_ACTOR || "clockwork~tiktok-shop-scraper",
      "meta-ads": process.env.APIFY_META_ADS_ACTOR || "apify~facebook-ads-scraper",
      pinterest: process.env.APIFY_PINTEREST_ACTOR || "apify~pinterest-scraper",
      reddit: process.env.APIFY_REDDIT_ACTOR || "trudax~reddit-scraper",
      trends: process.env.APIFY_TRENDS_ACTOR || "epctex~google-trends-scraper",
      amazon: process.env.APIFY_AMAZON_ACTOR || "junglee~amazon-crawler",
    },
    aliexpressReverseActor:
      process.env.APIFY_ALIEXPRESS_REVERSE_ACTOR || "compass~aliexpress-reverse-image-search",
  },
  mineaApiKey: process.env.MINEA_API_KEY,
  pinterestAccessToken: process.env.PINTEREST_ACCESS_TOKEN,
  cjKey: process.env.CJDROPSHIPPING_API_KEY,
  spocketKey: process.env.SPOCKET_API_KEY,
  zendropKey: process.env.ZENDROP_API_KEY,
  scoreThreshold: Number(process.env.SCORE_THRESHOLD ?? 0.35),
  topNPerWeek: Number(process.env.TOP_N_PER_WEEK ?? 20),
  shopify: {
    store: process.env.SHOPIFY_STORE,
    token: process.env.SHOPIFY_ADMIN_TOKEN,
  },
  autodsWebhook: process.env.AUTODS_WEBHOOK_URL,
  dsersWebhook: process.env.DSERS_WEBHOOK_URL,
  webhookSecret: process.env.WEBHOOK_SECRET,
  cronSecret: process.env.CRON_SECRET,
  dashboardUrl: process.env.DASHBOARD_URL || "http://localhost:3000",
  slackWebhook: process.env.SLACK_WEBHOOK_URL,
  telegram: {
    token: process.env.TELEGRAM_BOT_TOKEN,
    chatId: process.env.TELEGRAM_CHAT_ID,
  },
  emailWebhook: process.env.EMAIL_WEBHOOK_URL,
  airtable: {
    apiKey: process.env.AIRTABLE_API_KEY,
    baseId: process.env.AIRTABLE_BASE_ID,
  },
  /** Google Sheets Apps Script web app URL (Raw_Trend_Feed / Scored_Candidates mirror). */
  sheetsWebhook: process.env.GOOGLE_SHEETS_WEBHOOK_URL,
  /** Raw feed retention in days — bounds storage and Stage 2 scan cost. */
  rawRetentionDays: Number(process.env.RAW_RETENTION_DAYS ?? 45),
};

export function integrationStatus(): IntegrationStatus[] {
  const has = (v?: string) => Boolean(v && v.length > 0);
  return [
    {
      key: "apify",
      label: "Apify scrapers",
      stage: "Stage 1 · Discovery",
      live: has(config.apify.token),
      detail: has(config.apify.token)
        ? "TikTok / Meta Ads / Pinterest / Reddit / Trends actors"
        : "Demo feed — set APIFY_TOKEN for live scraping",
    },
    {
      key: "minea",
      label: "Minea ad-spy",
      stage: "Stage 1 · Discovery",
      live: has(config.mineaApiKey),
      detail: has(config.mineaApiKey) ? "Ad intelligence API" : "Not configured",
    },
    {
      key: "reverse",
      label: "Reverse image sourcing",
      stage: "Stage 3 · Auto-sourcing",
      live: has(config.apify.token) || has(config.cjKey) || has(config.spocketKey) || has(config.zendropKey),
      detail:
        has(config.apify.token) || has(config.cjKey) || has(config.spocketKey) || has(config.zendropKey)
          ? "AliExpress / CJ / Spocket / Zendrop / Alibaba"
          : "Demo supplier matches",
    },
    {
      key: "import",
      label: "Approve → store import",
      stage: "Stage 4 · Review",
      live: has(config.shopify.token) || has(config.autodsWebhook) || has(config.dsersWebhook),
      detail: has(config.shopify.token)
        ? `Shopify draft products · ${config.shopify.store}`
        : has(config.autodsWebhook)
          ? "AutoDS webhook"
          : has(config.dsersWebhook)
            ? "DSers webhook"
            : "Demo imports (payload preview)",
    },
    {
      key: "airtable",
      label: "Data mirrors",
      stage: "Storage",
      live: (has(config.airtable.apiKey) && has(config.airtable.baseId)) || has(config.sheetsWebhook),
      detail:
        has(config.airtable.apiKey) && has(config.airtable.baseId)
          ? "Airtable · Raw_Trend_Feed + Scored_Candidates"
          : has(config.sheetsWebhook)
            ? "Google Sheets webhook mirror"
            : "Local JSON store",
    },
    {
      key: "alerts",
      label: "Digest alerts",
      stage: "Stage 5 · Alerts",
      live: has(config.slackWebhook) || (has(config.telegram.token) && has(config.telegram.chatId)) || has(config.emailWebhook),
      detail:
        has(config.slackWebhook)
          ? "Slack webhook"
          : has(config.telegram.token) && has(config.telegram.chatId)
            ? "Telegram bot"
            : has(config.emailWebhook)
              ? "Email webhook"
              : "Digests recorded in-app",
    },
  ];
}

/** Discovery is "live" when any real scraper credential is present. */
export function pipelineMode(): "demo" | "live" {
  return config.apify.token ? "live" : "demo";
}
