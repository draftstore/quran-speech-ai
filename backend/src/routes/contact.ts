import crypto from "crypto";
import { Router } from "express";
import { prisma } from "../lib/prisma.js";

export const contactRouter = Router();

const CHALLENGE_SECRET = process.env.JWT_SECRET || "quranai-enterprise-contact-secret-2026";
const ipHits = new Map<string, number[]>();
const usedNonces = new Map<string, number>();

// Cleanup expired nonces & rate-limit windows every 10 minutes
setInterval(() => {
  const now = Date.now();
  for (const [nonce, exp] of usedNonces.entries()) {
    if (exp < now) usedNonces.delete(nonce);
  }
  for (const [ip, hits] of ipHits.entries()) {
    const recent = hits.filter((t) => now - t < 15 * 60 * 1000);
    if (recent.length === 0) ipHits.delete(ip);
    else ipHits.set(ip, recent);
  }
}, 10 * 60 * 1000);

function signPayload(data: string): string {
  return crypto.createHmac("sha256", CHALLENGE_SECRET).update(data).digest("hex");
}

function sanitizeText(input: unknown, maxLen: number): string {
  if (typeof input !== "string") return "";
  return input
    .replace(/<[^>]*>?/gm, "")
    .replace(/[\u0000-\u001F\u007F]/g, "")
    .trim()
    .slice(0, maxLen);
}

// 1. Issue Cryptographic Human Challenge
contactRouter.get("/challenge", (_req, res) => {
  const a = Math.floor(Math.random() * 7) + 2;
  const b = Math.floor(Math.random() * 6) + 2;
  const answer = a + b;
  const nonce = crypto.randomBytes(16).toString("hex");
  const issuedAt = Date.now();
  const payload = `${nonce}.${issuedAt}.${answer}`;
  const sig = signPayload(payload);

  res.json({
    question: `${a} + ${b} = ?`,
    token: Buffer.from(`${nonce}.${issuedAt}.${sig}`).toString("base64"),
  });
});

// 2. Hardened Contact Submission Endpoint (5-Layer Defense)
contactRouter.post("/", async (req, res) => {
  const now = Date.now();
  const ip =
    (typeof req.headers["x-forwarded-for"] === "string"
      ? req.headers["x-forwarded-for"].split(",")[0].trim()
      : req.socket.remoteAddress) || "unknown";

  // Layer 1: Strict IP Rate Limit (Max 3 requests per 15 minutes)
  const windowMs = 15 * 60 * 1000;
  const recentHits = (ipHits.get(ip) || []).filter((t) => now - t < windowMs);
  if (recentHits.length >= 3) {
    res.status(429).json({
      error: "অতিরিক্ত অনুরোধ শনাক্ত হয়েছে। নিরাপত্তার স্বার্থে অনুগ্রহ করে ১৫ মিনিট পর আবার চেষ্টা করুন।",
    });
    return;
  }

  const { name, email, phone, topic, message, websiteUrl, challengeToken, challengeAnswer } =
    req.body || {};

  // Layer 2: Invisible Honeypot Trap (Bots fill hidden fields)
  if (typeof websiteUrl === "string" && websiteUrl.trim().length > 0) {
    res.status(400).json({ error: "অবৈধ অনুরোধ শনাক্ত হয়েছে।" });
    return;
  }

  // Layer 3: Verify Cryptographic Signed Challenge + Nonce Replay + Fill Time
  if (typeof challengeToken !== "string" || challengeAnswer === undefined) {
    res.status(400).json({ error: "নিরাপত্তা যাচাইকরণ টোকেন পাওয়া যায়নি।" });
    return;
  }

  let decoded = "";
  try {
    decoded = Buffer.from(challengeToken, "base64").toString("utf8");
  } catch {
    res.status(400).json({ error: "অবৈধ নিরাপত্তা টোকেন।" });
    return;
  }

  const parts = decoded.split(".");
  if (parts.length !== 3) {
    res.status(400).json({ error: "অবৈধ নিরাপত্তা টোকেন।" });
    return;
  }

  const [nonce, issuedAtStr, sig] = parts;
  const issuedAt = Number(issuedAtStr);
  const parsedAnswer = Number(String(challengeAnswer).trim());

  if (!Number.isFinite(issuedAt) || !Number.isFinite(parsedAnswer)) {
    res.status(400).json({ error: "গণিত যাচাইয়ের উত্তর সঠিক নয়।" });
    return;
  }

  // Check HMAC signature
  const expectedSig = signPayload(`${nonce}.${issuedAt}.${parsedAnswer}`);
  const sigBuf = Buffer.from(sig);
  const expBuf = Buffer.from(expectedSig);
  if (sigBuf.length !== expBuf.length || !crypto.timingSafeEqual(sigBuf, expBuf)) {
    res.status(400).json({ error: "মানব যাচাইকরণ (গণিতের উত্তর) সঠিক হয়নি। আবার চেষ্টা করুন।" });
    return;
  }

  // Layer 4: Replay Protection + Minimum Human Fill Time (3s to 10m)
  if (usedNonces.has(nonce)) {
    res.status(409).json({ error: "এই নিরাপত্তা টোকেনটি ইতিমধ্যে ব্যবহৃত হয়েছে। পেজ রিলোড করুন।" });
    return;
  }
  const elapsedMs = now - issuedAt;
  if (elapsedMs < 3000) {
    res.status(429).json({ error: "খুব দ্রুত সাবমিট করা হয়েছে (অটোমেশন সন্দেহ)। কয়েক সেকেন্ড পর চেষ্টা করুন।" });
    return;
  }
  if (elapsedMs > 10 * 60 * 1000) {
    res.status(400).json({ error: "নিরাপত্তা টোকেনের মেয়াদ শেষ হয়েছে। অনুগ্রহ করে নতুন করে চেষ্টা করুন।" });
    return;
  }

  // Layer 5: Strict Sanitization & Field Validation
  const cleanName = sanitizeText(name, 80);
  const cleanEmail = sanitizeText(email, 120);
  const cleanPhone = sanitizeText(phone, 25);
  const cleanTopic = sanitizeText(topic, 80);
  const cleanMessage = sanitizeText(message, 1500);

  const emailRegex = /^[^\s@]+@[^\s@]+\.[^\s@]+$/;
  if (cleanName.length < 2 || !emailRegex.test(cleanEmail) || cleanMessage.length < 10) {
    res.status(400).json({ error: "অনুগ্রহ করে সঠিক নাম, ইমেইল এবং কমপক্ষে ১০ অক্ষরের বার্তা লিখুন।" });
    return;
  }

  // Consume nonce & record IP hit
  usedNonces.set(nonce, now + 15 * 60 * 1000);
  recentHits.push(now);
  ipHits.set(ip, recentHits);

  const refId = `QAI-${nonce.slice(0, 8).toUpperCase()}`;
  await prisma.contactMessage.create({ data: { referenceId: refId, name: cleanName, email: cleanEmail, phone: cleanPhone || null, topic: cleanTopic, message: cleanMessage, ip } });

  res.status(201).json({
    ok: true,
    message: "আপনার বার্তা নিরাপদে গৃহীত হয়েছে।",
    referenceId: refId,
  });
});