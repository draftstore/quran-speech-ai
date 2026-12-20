import { Request, Response, NextFunction } from "express";

const globalIpHits = new Map<string, number[]>();
export let totalBlockedRequests = 0;
export let ddosProtectionEnabled = true;

export function setDdosProtection(enabled: boolean) {
  ddosProtectionEnabled = enabled;
  if (!enabled) {
    globalIpHits.clear();
  }
}

// Clean up rate-limit map every 5 minutes
setInterval(() => {
  const now = Date.now();
  for (const [ip, hits] of globalIpHits.entries()) {
    const recent = hits.filter((t) => now - t < 60_000);
    if (recent.length === 0) globalIpHits.delete(ip);
    else globalIpHits.set(ip, recent);
  }
}, 5 * 60_000);

// OWASP Security Headers + Global DDoS/Flood Rate Limiter
export function enterpriseSecurityMiddleware(req: Request, res: Response, next: NextFunction) {
  // 1. Strict OWASP HTTP Security Headers
  res.setHeader("X-Content-Type-Options", "nosniff");
  res.setHeader("X-Frame-Options", "DENY");
  res.setHeader("X-XSS-Protection", "1; mode=block");
  res.setHeader("Referrer-Policy", "strict-origin-when-cross-origin");
  res.setHeader("Permissions-Policy", "camera=(), geolocation=(), microphone=(self)");
  res.setHeader("Strict-Transport-Security", "max-age=31536000; includeSubDomains; preload");
  res.removeHeader("X-Powered-By");

  // 2. Global IP Rate Limit (100% ON by default; can only be toggled by Admin for SQA)
  if (ddosProtectionEnabled) {
    const now = Date.now();
    const fwd = req.headers["x-forwarded-for"];
    const ip = (typeof fwd === "string" ? fwd.split(",")[0].trim() : req.socket.remoteAddress) || "unknown";

    const recent = (globalIpHits.get(ip) || []).filter((t) => now - t < 60_000);
    if (recent.length >= 120) {
      totalBlockedRequests++;
      res.status(429).json({
        error: "অতিরিক্ত রিকোয়েস্ট শনাক্ত হয়েছে (DDoS সুরক্ষা)। অনুগ্রহ করে ১ মিনিট পর চেষ্টা করুন।",
      });
      return;
    }
    recent.push(now);
    globalIpHits.set(ip, recent);
  }

  // 3. Block suspicious prototype pollution keys in JSON body
  if (req.body && typeof req.body === "object") {
    const raw = JSON.stringify(req.body);
    if (raw.includes("__proto__") || raw.includes("constructor") || raw.includes("prototype")) {
      totalBlockedRequests++;
      res.status(400).json({ error: "অবৈধ পেলোড শনাক্ত ও ব্লক করা হয়েছে।" });
      return;
    }
  }

  next();
}