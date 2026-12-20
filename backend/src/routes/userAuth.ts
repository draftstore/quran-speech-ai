import crypto from "crypto";
import { Router, Request } from "express";
import jwt from "jsonwebtoken";
import { prisma } from "../lib/prisma.js";
import { validateAuthenticEmail } from "../lib/emailGuard.js";
import { sendPasswordResetEmail } from "../lib/mailer.js";

export const userAuthRouter = Router();
const JWT_SECRET = process.env.JWT_SECRET || "quranai-enterprise-jwt-secret-2026";
const resetRateMap = new Map<string, number[]>();

function hashPassword(password: string, salt: string): string {
  return crypto.scryptSync(password, salt, 64).toString("hex");
}

function safeEqual(a: string, b: string): boolean {
  const bufA = Buffer.from(a);
  const bufB = Buffer.from(b);
  if (bufA.length !== bufB.length) return false;
  return crypto.timingSafeEqual(bufA, bufB);
}

function getClientIp(req: Request): string {
  const fwd = req.headers["x-forwarded-for"];
  if (typeof fwd === "string") return fwd.split(",")[0].trim();
  return req.socket.remoteAddress || "unknown";
}

// 1. User Sign-Up (Called after OTP verification)
userAuthRouter.post("/signup", async (req, res) => {
  const { fullName, email, password, phone, role, learnerCategory, madrasaCode, madrasaProgram, qualification } = req.body || {};
  const check = await validateAuthenticEmail(email);
  if (!check.ok || !check.email) {
    res.status(400).json({ error: check.error });
    return;
  }
  if (!fullName || typeof password !== "string" || password.length < 6) {
    res.status(400).json({ error: "নাম এবং কমপক্ষে ৬ অক্ষরের পাসওয়ার্ড দিন।" });
    return;
  }

  const existing = await prisma.userAccount.findUnique({ where: { email: check.email } });
  if (existing) {
    res.status(409).json({ error: "এই ইমেইল দিয়ে ইতিমধ্যে অ্যাকাউন্ট রয়েছে। লগইন করুন।" });
    return;
  }

  const salt = crypto.randomBytes(16).toString("hex");
  const user = await prisma.userAccount.create({
    data: {
      fullName: String(fullName).trim(),
      phone: phone ? String(phone).trim() : null,
      role: role ? String(role) : "INDIVIDUAL_LEARNER",
      learnerCategory: learnerCategory ? String(learnerCategory) : null,
      madrasaCode: madrasaCode ? String(madrasaCode).trim() : null,
      madrasaProgram: madrasaProgram ? String(madrasaProgram).trim() : null,
      qualification: qualification ? String(qualification).trim() : null,
      email: check.email,
      passwordHash: hashPassword(password, salt),
      salt,
      verified: true,
    },
  });

  const token = jwt.sign({ id: user.id, email: user.email, role: "USER" }, JWT_SECRET, { expiresIn: "7d" });
  res.status(201).json({ ok: true, token, user: { id: user.id, fullName: user.fullName, email: user.email } });
});

// 2. User Sign-In
userAuthRouter.post("/login", async (req, res) => {
  const { email, password } = req.body || {};
  const cleanEmail = String(email || "").trim().toLowerCase();
  const user = await prisma.userAccount.findUnique({ where: { email: cleanEmail } });

  if (!user || typeof password !== "string" || !safeEqual(hashPassword(password, user.salt), user.passwordHash)) {
    res.status(401).json({ error: "ইমেইল অথবা পাসওয়ার্ড সঠিক নয়।" });
    return;
  }

  const token = jwt.sign({ id: user.id, email: user.email, role: "USER" }, JWT_SECRET, { expiresIn: "7d" });
  res.json({ ok: true, token, user: { id: user.id, fullName: user.fullName, email: user.email } });
});

// 3. Forgot Password (Enterprise Anti-Enumeration + 32-Byte Crypto Magic Link)
userAuthRouter.post("/forgot-password", async (req, res) => {
  const cleanEmail = String(req.body?.email || "").trim().toLowerCase();
  const now = Date.now();
  const ip = getClientIp(req);
  const recent = (resetRateMap.get(ip) || []).filter((t) => now - t < 15 * 60_000);

  if (recent.length >= 5) {
    res.status(429).json({ error: "অতিরিক্ত অনুরোধ পাঠানো হয়েছে। ১৫ মিনিট পর আবার চেষ্টা করুন।" });
    return;
  }
  recent.push(now);
  resetRateMap.set(ip, recent);

  const genericMsg = "এই ইমেইলে অ্যাকাউন্ট থাকলে পাসওয়ার্ড রিসেট লিংক পাঠানো হয়েছে। অনুগ্রহ করে ইনবক্স চেক করুন।";

  const user = await prisma.userAccount.findUnique({ where: { email: cleanEmail } });
  if (!user) {
    // Anti-enumeration: never reveal whether the email exists
    res.json({ ok: true, message: genericMsg });
    return;
  }

  // Invalidate previous unused tokens for this email
  await prisma.passwordResetToken.updateMany({
    where: { email: cleanEmail, used: false },
    data: { used: true },
  });

  const rawToken = crypto.randomBytes(32).toString("hex");
  const tokenHash = crypto.createHash("sha256").update(rawToken).digest("hex");

  await prisma.passwordResetToken.create({
    data: {
      email: cleanEmail,
      tokenHash,
      expiresAt: new Date(now + 15 * 60_000),
    },
  });

  await sendPasswordResetEmail(cleanEmail, rawToken);
  res.json({ ok: true, message: genericMsg });
});

// 4. Reset Password (Single-Use Token Verification + Re-Salted Scrypt Update)
userAuthRouter.post("/reset-password", async (req, res) => {
  const { token, newPassword } = req.body || {};
  if (typeof token !== "string" || token.length < 32) {
    res.status(400).json({ error: "রিসেট লিংকটি অবৈধ।" });
    return;
  }
  if (typeof newPassword !== "string" || newPassword.length < 6) {
    res.status(400).json({ error: "নতুন পাসওয়ার্ড কমপক্ষে ৬ অক্ষরের হতে হবে।" });
    return;
  }

  const tokenHash = crypto.createHash("sha256").update(token).digest("hex");
  const record = await prisma.passwordResetToken.findUnique({ where: { tokenHash } });

  if (!record || record.used || record.expiresAt < new Date()) {
    res.status(400).json({ error: "রিসেট লিংকটির মেয়াদ শেষ হয়েছে অথবা ইতিমধ্যে ব্যবহৃত হয়েছে। নতুন লিংক পাঠান।" });
    return;
  }

  const newSalt = crypto.randomBytes(16).toString("hex");
  await prisma.$transaction([
    prisma.userAccount.update({
      where: { email: record.email },
      data: { salt: newSalt, passwordHash: hashPassword(newPassword, newSalt) },
    }),
    prisma.passwordResetToken.update({
      where: { id: record.id },
      data: { used: true },
    }),
  ]);

  res.json({ ok: true, message: "পাসওয়ার্ড সফলভাবে পরিবর্তিত হয়েছে! এখন নতুন পাসওয়ার্ড দিয়ে লগইন করুন।" });
});
// --- AUTHENTICATED USER MIDDLEWARE ---
function requireUser(req: Request, res: any, next: any) {
  const auth = req.headers.authorization;
  if (!auth?.startsWith("Bearer ")) {
    res.status(401).json({ error: "লগইন সেশন পাওয়া যায়নি।" });
    return;
  }
  try {
    const decoded = jwt.verify(auth.slice(7), JWT_SECRET) as { id: string; email: string };
    (req as any).userId = decoded.id;
    next();
  } catch {
    res.status(401).json({ error: "সেশনের মেয়াদ শেষ হয়েছে। আবার লগইন করুন।" });
  }
}

// 5. Get Current User Profile
userAuthRouter.get("/me", requireUser, async (req, res) => {
  const user = await prisma.userAccount.findUnique({ where: { id: (req as any).userId } });
  if (!user) {
    res.status(404).json({ error: "ব্যবহারকারী পাওয়া যায়নি।" });
    return;
  }
  res.json({
    user: {
      id: user.id,
      fullName: user.fullName,
      email: user.email,
      avatarUrl: user.avatarUrl || "",
      backupCodesRemaining: user.backupCodesHash.length,
      createdAt: user.createdAt,
    },
  });
});

// 6. Update Profile Details & Avatar Image
userAuthRouter.put("/profile", requireUser, async (req, res) => {
  const { fullName, email, avatarUrl } = req.body || {};
  const userId = (req as any).userId;

  const current = await prisma.userAccount.findUnique({ where: { id: userId } });
  if (!current) {
    res.status(404).json({ error: "ব্যবহারকারী পাওয়া যায়নি।" });
    return;
  }

  let nextEmail = current.email;
  if (email && String(email).trim().toLowerCase() !== current.email) {
    const check = await validateAuthenticEmail(email);
    if (!check.ok || !check.email) {
      res.status(400).json({ error: check.error });
      return;
    }
    const exists = await prisma.userAccount.findUnique({ where: { email: check.email } });
    if (exists) {
      res.status(409).json({ error: "এই ইমেইলটি ইতিমধ্যে অন্য অ্যাকাউন্টে ব্যবহৃত হচ্ছে।" });
      return;
    }
    nextEmail = check.email;
  }

  if (avatarUrl && String(avatarUrl).length > 800_000) {
    res.status(400).json({ error: "ছবির সাইজ ৫০০ KB-এর কম হতে হবে।" });
    return;
  }

  const updated = await prisma.userAccount.update({
    where: { id: userId },
    data: {
      fullName: fullName ? String(fullName).trim() : current.fullName,
      email: nextEmail,
      avatarUrl: avatarUrl !== undefined ? String(avatarUrl) : current.avatarUrl,
    },
  });

  res.json({
    ok: true,
    message: "প্রোফাইল সফলভাবে আপডেট হয়েছে!",
    user: {
      id: updated.id,
      fullName: updated.fullName,
      email: updated.email,
      avatarUrl: updated.avatarUrl || "",
      backupCodesRemaining: updated.backupCodesHash.length,
    },
  });
});

// 7. Change Password (Separate Secure Endpoint)
userAuthRouter.put("/change-password", requireUser, async (req, res) => {
  const { currentPassword, newPassword } = req.body || {};
  if (typeof currentPassword !== "string" || typeof newPassword !== "string" || newPassword.length < 6) {
    res.status(400).json({ error: "বর্তমান পাসওয়ার্ড এবং কমপক্ষে ৬ অক্ষরের নতুন পাসওয়ার্ড দিন।" });
    return;
  }

  const user = await prisma.userAccount.findUnique({ where: { id: (req as any).userId } });
  if (!user || !safeEqual(hashPassword(currentPassword, user.salt), user.passwordHash)) {
    res.status(401).json({ error: "বর্তমান পাসওয়ার্ড সঠিক নয়।" });
    return;
  }

  const newSalt = crypto.randomBytes(16).toString("hex");
  await prisma.userAccount.update({
    where: { id: user.id },
    data: { salt: newSalt, passwordHash: hashPassword(newPassword, newSalt) },
  });

  res.json({ ok: true, message: "পাসওয়ার্ড সফলভাবে পরিবর্তিত হয়েছে!" });
});

// 8. Generate 8 Single-Use Backup Codes (Like Gmail)
userAuthRouter.post("/backup-codes/generate", requireUser, async (req, res) => {
  const plainCodes: string[] = [];
  const hashedCodes: string[] = [];

  for (let i = 0; i < 8; i++) {
    const part1 = crypto.randomInt(1000, 10000);
    const part2 = crypto.randomInt(1000, 10000);
    const code = `${part1}-${part2}`;
    plainCodes.push(code);
    hashedCodes.push(crypto.createHash("sha256").update(code).digest("hex"));
  }

  await prisma.userAccount.update({
    where: { id: (req as any).userId },
    data: { backupCodesHash: hashedCodes },
  });

  res.json({
    ok: true,
    codes: plainCodes,
    remaining: plainCodes.length,
  });
});

// 9. Emergency Login Using a Single-Use Backup Code
userAuthRouter.post("/login-backup", async (req, res) => {
  const cleanEmail = String(req.body?.email || "").trim().toLowerCase();
  const cleanCode = String(req.body?.code || "").trim();

  const user = await prisma.userAccount.findUnique({ where: { email: cleanEmail } });
  if (!user || user.backupCodesHash.length === 0) {
    res.status(401).json({ error: "ইমেইল অথবা ব্যাকআপ কোড সঠিক নয়।" });
    return;
  }

  const candidateHash = crypto.createHash("sha256").update(cleanCode).digest("hex");
  const idx = user.backupCodesHash.indexOf(candidateHash);
  if (idx === -1) {
    res.status(401).json({ error: "ব্যাকআপ কোডটি সঠিক নয় অথবা ইতিমধ্যে ব্যবহৃত হয়েছে।" });
    return;
  }

  // Remove the used code (single-use)
  const remainingHashes = user.backupCodesHash.filter((_, i) => i !== idx);
  await prisma.userAccount.update({
    where: { id: user.id },
    data: { backupCodesHash: remainingHashes },
  });

  const token = jwt.sign({ id: user.id, email: user.email, role: "USER" }, JWT_SECRET, { expiresIn: "7d" });
  res.json({
    ok: true,
    token,
    user: { id: user.id, fullName: user.fullName, email: user.email, avatarUrl: user.avatarUrl || "" },
  });
});