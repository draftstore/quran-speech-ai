import crypto from "crypto";
import { Router, Request } from "express";
import { validateAuthenticEmail } from "../lib/emailGuard.js";
import { sendOtpEmail } from "../lib/mailer.js";

export const otpRouter = Router();

interface OtpEntry {
  hash: string;
  expiresAt: number;
  attempts: number;
}

const otpStore = new Map<string, OtpEntry>();
const sendRateMap = new Map<string, number[]>();

function getClientIp(req: Request): string {
  const fwd = req.headers["x-forwarded-for"];
  if (typeof fwd === "string") return fwd.split(",")[0].trim();
  return req.socket.remoteAddress || "unknown";
}

function hashCode(email: string, code: string): string {
  return crypto.createHash("sha256").update(`${email}:${code}`).digest("hex");
}

// 1. Reusable Email Validation (for Footer Newsletter & Forms)
otpRouter.post("/validate-email", async (req, res) => {
  const check = await validateAuthenticEmail(req.body?.email);
  if (!check.ok) {
    res.status(400).json({ error: check.error });
    return;
  }
  res.json({ ok: true, email: check.email });
});

// 2. Send 4-Digit Verification Code
otpRouter.post("/send", async (req, res) => {
  const check = await validateAuthenticEmail(req.body?.email);
  if (!check.ok || !check.email) {
    res.status(400).json({ error: check.error });
    return;
  }

  const now = Date.now();
  const rateKey = `${getClientIp(req)}:${check.email}`;
  const recent = (sendRateMap.get(rateKey) || []).filter((t) => now - t < 10 * 60_000);

  if (recent.length >= 3) {
    res.status(429).json({ error: "অতিরিক্ত কোড পাঠানো হয়েছে। অনুগ্রহ করে ১০ মিনিট পর আবার চেষ্টা করুন।" });
    return;
  }

  const code = String(crypto.randomInt(1000, 10000));
  otpStore.set(check.email, {
    hash: hashCode(check.email, code),
    expiresAt: now + 10 * 60_000,
    attempts: 0,
  });

  recent.push(now);
  sendRateMap.set(rateKey, recent);

  const delivery = await sendOtpEmail(check.email, code);

  res.json({
    ok: true,
    email: check.email,
    deliveredVia: delivery.deliveredVia,
    message: "আপনার ইমেইলে ৪ সংখ্যার ভেরিফিকেশন কোড পাঠানো হয়েছে।",
  });
});

// 3. Verify 4-Digit Code
otpRouter.post("/verify", (req, res) => {
  const email = String(req.body?.email || "").trim().toLowerCase();
  const code = String(req.body?.code || "").replace(/\D/g, "").slice(0, 4);

  if (code.length !== 4) {
    res.status(400).json({ error: "সঠিক ৪ সংখ্যার কোড দিন।" });
    return;
  }

  const entry = otpStore.get(email);
  if (!entry || Date.now() > entry.expiresAt) {
    otpStore.delete(email);
    res.status(400).json({ error: "কোডটির মেয়াদ শেষ হয়েছে। নতুন কোড পাঠান।" });
    return;
  }

  if (entry.attempts >= 5) {
    otpStore.delete(email);
    res.status(429).json({ error: "অতিরিক্ত ভুল চেষ্টার কারণে কোডটি বাতিল হয়েছে। নতুন কোড পাঠান।" });
    return;
  }

  const candidate = hashCode(email, code);
  const valid = crypto.timingSafeEqual(Buffer.from(candidate), Buffer.from(entry.hash));

  if (!valid) {
    entry.attempts++;
    res.status(401).json({ error: "কোডটি সঠিক নয়। আবার চেষ্টা করুন।" });
    return;
  }

  otpStore.delete(email);
  res.json({ ok: true, verified: true, message: "ইমেইল সফলভাবে ভেরিফাই হয়েছে!" });
});