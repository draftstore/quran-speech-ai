import crypto from "crypto";
import { Router, Request, Response, NextFunction } from "express";
import jwt from "jsonwebtoken";
import { JWT_SECRET } from "../middleware/auth.js";
import { prisma } from "../lib/prisma.js";

export const adminRouter = Router();

const ADMIN_MASTER_KEY = process.env.ADMIN_MASTER_KEY || "QAI-MASTER-2026";

type AuthedRequest = Request & { admin?: { id: string; email: string; role: string } };
const failedLogins = new Map<string, number[]>();

function getClientIp(req: Request): string {
  const fwd = req.headers["x-forwarded-for"];
  if (typeof fwd === "string") return fwd.split(",")[0].trim();
  return req.socket.remoteAddress || "unknown";
}

function hashPassword(password: string, salt: string): string {
  return crypto.scryptSync(password, salt, 64).toString("hex");
}

function safeEqual(a: string, b: string): boolean {
  const bufA = Buffer.from(a);
  const bufB = Buffer.from(b);
  if (bufA.length !== bufB.length) return false;
  return crypto.timingSafeEqual(bufA, bufB);
}

async function logAudit(action: string, email: string, ip: string, status: "SUCCESS" | "BLOCKED") {
  try {
    await prisma.adminAuditLog.create({ data: { action, email, ip, status } });
  } catch {
    // non-blocking telemetry
  }
}

function requireSuperAdmin(req: AuthedRequest, res: Response, next: NextFunction) {
  const auth = req.headers.authorization;
  if (!auth?.startsWith("Bearer ")) {
    res.status(401).json({ error: "অ্যাডমিন অনুমোদন (টোকেন) পাওয়া যায়নি।" });
    return;
  }
  try {
    const decoded = jwt.verify(auth.slice(7), JWT_SECRET) as { id: string; email: string; role: string };
    if (decoded.role !== "SUPER_ADMIN") {
      res.status(403).json({ error: "এই প্যানেলে প্রবেশের অনুমতি নেই।" });
      return;
    }
    req.admin = decoded;
    next();
  } catch {
    res.status(401).json({ error: "সেশন মেয়াদোত্তীর্ণ হয়েছে। পুনরায় লগইন করুন।" });
  }
}

// 1. Invite-Only Admin Registration
adminRouter.post("/auth/register", async (req, res) => {
  const ip = getClientIp(req);
  const { fullName, email, password, masterKey } = req.body || {};

  if (typeof masterKey !== "string" || !safeEqual(masterKey.trim(), ADMIN_MASTER_KEY)) {
    await logAudit("ADMIN_REGISTER", String(email || "unknown"), ip, "BLOCKED");
    res.status(403).json({ error: "মাস্টার ইনভাইট কী সঠিক নয়।" });
    return;
  }

  if (!fullName || !email || typeof password !== "string" || password.length < 10) {
    res.status(400).json({ error: "সঠিক নাম, ইমেইল এবং কমপক্ষে ১০ অক্ষরের পাসওয়ার্ড দিন।" });
    return;
  }

  const cleanEmail = String(email).trim().toLowerCase();
  const existing = await prisma.adminAccount.findUnique({ where: { email: cleanEmail } });
  if (existing) {
    res.status(409).json({ error: "এই ইমেইল দিয়ে ইতিমধ্যে অ্যাডমিন অ্যাকাউন্ট রয়েছে।" });
    return;
  }

  const salt = crypto.randomBytes(16).toString("hex");
  const created = await prisma.adminAccount.create({
    data: {
      fullName: String(fullName).trim(),
      email: cleanEmail,
      passwordHash: hashPassword(password, salt),
      salt,
      role: "SUPER_ADMIN",
    },
  });

  await logAudit("ADMIN_REGISTER", cleanEmail, ip, "SUCCESS");

  const token = jwt.sign(
    { id: created.id, email: created.email, role: created.role },
    JWT_SECRET,
    { expiresIn: "12h" }
  );

  res.status(201).json({
    token,
    admin: { id: created.id, fullName: created.fullName, email: created.email, avatarUrl: created.avatarUrl || "", role: created.role },
  });
});

// 2. Brute-Force Protected Admin Login
adminRouter.post("/auth/login", async (req, res) => {
  const now = Date.now();
  const ip = getClientIp(req);
  const windowMs = 15 * 60 * 1000;
  const attempts = (failedLogins.get(ip) || []).filter((t) => now - t < windowMs);

  if (attempts.length >= 5) {
    await logAudit("ADMIN_LOGIN_LOCKED", String(req.body?.email || "unknown"), ip, "BLOCKED");
    res.status(429).json({ error: "অতিরিক্ত ভুল চেষ্টার কারণে আইপি ১৫ মিনিটের জন্য ব্লক হয়েছে।" });
    return;
  }

  const { email, password } = req.body || {};
  const cleanEmail = String(email || "").trim().toLowerCase();
  const admin = await prisma.adminAccount.findUnique({ where: { email: cleanEmail } });

  if (!admin || typeof password !== "string" || !safeEqual(hashPassword(password, admin.salt), admin.passwordHash)) {
    attempts.push(now);
    failedLogins.set(ip, attempts);
    await logAudit("ADMIN_LOGIN_FAILED", cleanEmail, ip, "BLOCKED");
    res.status(401).json({ error: "ইমেইল অথবা পাসওয়ার্ড সঠিক নয়।" });
    return;
  }

  failedLogins.delete(ip);
  await logAudit("ADMIN_LOGIN", cleanEmail, ip, "SUCCESS");

  const token = jwt.sign(
    { id: admin.id, email: admin.email, role: admin.role },
    JWT_SECRET,
    { expiresIn: "12h" }
  );

  res.json({
    token,
    admin: { id: admin.id, fullName: admin.fullName, email: admin.email, avatarUrl: admin.avatarUrl || "", role: admin.role },
  });
});

// 3. Get Current Admin Profile
adminRouter.get("/me", requireSuperAdmin, async (req: AuthedRequest, res) => {
  const admin = await prisma.adminAccount.findUnique({ where: { id: req.admin?.id } });
  if (!admin) {
    res.status(404).json({ error: "অ্যাডমিন পাওয়া যায়নি।" });
    return;
  }
  res.json({
    admin: { id: admin.id, fullName: admin.fullName, email: admin.email, avatarUrl: admin.avatarUrl || "", role: admin.role },
  });
});

// 4. Update Admin Profile & Avatar
adminRouter.put("/profile", requireSuperAdmin, async (req: AuthedRequest, res) => {
  const ip = getClientIp(req);
  const { fullName, avatarUrl } = req.body || {};
  const updated = await prisma.adminAccount.update({
    where: { id: req.admin?.id },
    data: {
      ...(typeof fullName === "string" && fullName.trim().length >= 2 ? { fullName: fullName.trim() } : {}),
      ...(typeof avatarUrl === "string" ? { avatarUrl: avatarUrl.trim() } : {}),
    },
  });
  await logAudit("ADMIN_PROFILE_UPDATE", updated.email, ip, "SUCCESS");
  res.json({
    ok: true,
    admin: { id: updated.id, fullName: updated.fullName, email: updated.email, avatarUrl: updated.avatarUrl || "", role: updated.role },
  });
});

// 5. Change Admin Password
adminRouter.put("/password", requireSuperAdmin, async (req: AuthedRequest, res) => {
  const ip = getClientIp(req);
  const { currentPassword, newPassword } = req.body || {};
  if (typeof currentPassword !== "string" || typeof newPassword !== "string" || newPassword.length < 10) {
    res.status(400).json({ error: "নতুন পাসওয়ার্ড কমপক্ষে ১০ অক্ষরের হতে হবে।" });
    return;
  }
  const admin = await prisma.adminAccount.findUnique({ where: { id: req.admin?.id } });
  if (!admin) {
    res.status(404).json({ error: "অ্যাডমিন পাওয়া যায়নি।" });
    return;
  }
  if (!safeEqual(hashPassword(currentPassword, admin.salt), admin.passwordHash)) {
    await logAudit("ADMIN_PASSWORD_CHANGE_FAILED", admin.email, ip, "BLOCKED");
    res.status(401).json({ error: "বর্তমান পাসওয়ার্ড সঠিক নয়।" });
    return;
  }
  const newSalt = crypto.randomBytes(16).toString("hex");
  await prisma.adminAccount.update({
    where: { id: admin.id },
    data: { salt: newSalt, passwordHash: hashPassword(newPassword, newSalt) },
  });
  await logAudit("ADMIN_PASSWORD_CHANGED", admin.email, ip, "SUCCESS");
  res.json({ ok: true, message: "পাসওয়ার্ড সফলভাবে পরিবর্তিত হয়েছে।" });
});

// 8. Live PostgreSQL Overview & Audit Logs
adminRouter.get("/overview", requireSuperAdmin, async (_req, res) => {
  const [adminCount, auditLogs, contactCount] = await Promise.all([
    prisma.adminAccount.count(),
    prisma.adminAuditLog.findMany({ orderBy: { createdAt: "desc" }, take: 15 }),
    prisma.contactMessage.count(),
  ]);
  res.json({
    stats: {
      totalUsers: adminCount,
      totalVerses: 571,
      totalRecitations: contactCount,
      pendingUstads: 0,
    },
    auditLogs,
    users: [],
    recitations: [],
  });
});