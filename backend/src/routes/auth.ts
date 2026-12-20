import { Router } from "express";
import bcrypt from "bcryptjs";
import { z } from "zod";
import { LearnerCategory, UserRole } from "@prisma/client";
import { prisma } from "../lib/prisma.js";
import { requireAuth, signToken } from "../middleware/auth.js";

export const authRouter = Router();

const registerSchema = z.object({
  email: z.string().email(),
  password: z.string().min(8),
  fullName: z.string().min(2).max(100),
  phone: z.string().optional(),
  accountType: z.enum(["INDIVIDUAL_LEARNER", "MADRASA_STUDENT", "USTAD"]),
  learnerCategory: z.nativeEnum(LearnerCategory).optional(),
  madrasaCode: z.string().optional(),
  madrasaProgram: z.string().optional(),
  teachingType: z.enum(["MADRASA_TEACHER", "PRIVATE_ONLINE_USTAD"]).optional(),
  qualification: z.string().optional(),
  institution: z.string().optional(),
});

authRouter.post("/register", async (req, res) => {
  const parsed = registerSchema.safeParse(req.body);
  if (!parsed.success) {
    res.status(400).json({ error: "Validation failed", details: parsed.error.flatten() });
    return;
  }

  const data = parsed.data;
  const existing = await prisma.user.findUnique({ where: { email: data.email.toLowerCase() } });
  if (existing) {
    res.status(409).json({ error: "Email already registered" });
    return;
  }

  let madrasaId: string | null = null;
  let role: UserRole = data.accountType;

  if (data.accountType === "MADRASA_STUDENT" && data.madrasaCode) {
    const madrasa = await prisma.madrasa.findUnique({ where: { studentCode: data.madrasaCode } });
    if (!madrasa) {
      res.status(400).json({ error: "Invalid Madrasa student code" });
      return;
    }
    madrasaId = madrasa.id;
  }

  if (data.accountType === "USTAD" && data.madrasaCode) {
    const madrasa = await prisma.madrasa.findUnique({ where: { teacherInviteCode: data.madrasaCode } });
    if (!madrasa) {
      res.status(400).json({ error: "Invalid Ustad invite code" });
      return;
    }
    madrasaId = madrasa.id;
  }

  const passwordHash = await bcrypt.hash(data.password, 12);

  const user = await prisma.user.create({
    data: {
      email: data.email.toLowerCase(),
      passwordHash,
      fullName: data.fullName,
      phone: data.phone,
      role,
      learnerCategory: data.accountType === "INDIVIDUAL_LEARNER" ? data.learnerCategory : null,
      madrasaProgram: data.accountType === "MADRASA_STUDENT" ? data.madrasaProgram : null,
      madrasaId,
      ...(data.accountType === "USTAD"
        ? {
            ustadVerification: {
              create: {
                teachingType: data.teachingType ?? "PRIVATE_ONLINE_USTAD",
                qualification: data.qualification ?? "Pending details",
                institution: data.institution,
                status: madrasaId ? "APPROVED" : "PENDING",
              },
            },
          }
        : {}),
    },
    select: {
      id: true,
      email: true,
      fullName: true,
      role: true,
      learnerCategory: true,
      madrasaId: true,
    },
  });

  const token = signToken({ userId: user.id, role: user.role, madrasaId: user.madrasaId });
  res.status(201).json({ user, token });
});

const loginSchema = z.object({
  email: z.string().email(),
  password: z.string().min(1),
});

authRouter.post("/login", async (req, res) => {
  const parsed = loginSchema.safeParse(req.body);
  if (!parsed.success) {
    res.status(400).json({ error: "Invalid email or password format" });
    return;
  }

  const user = await prisma.user.findUnique({
    where: { email: parsed.data.email.toLowerCase() },
  });

  if (!user || !user.passwordHash || !(await bcrypt.compare(parsed.data.password, user.passwordHash))) {
    res.status(401).json({ error: "Invalid credentials" });
    return;
  }

  if (!user.isActive) {
    res.status(403).json({ error: "Account is suspended" });
    return;
  }

  const token = signToken({ userId: user.id, role: user.role, madrasaId: user.madrasaId });
  res.json({
    user: {
      id: user.id,
      email: user.email,
      fullName: user.fullName,
      role: user.role,
      learnerCategory: user.learnerCategory,
      madrasaId: user.madrasaId,
    },
    token,
  });
});

authRouter.get("/me", requireAuth, async (req, res) => {
  const user = await prisma.user.findUnique({
    where: { id: req.user!.userId },
    select: {
      id: true,
      email: true,
      fullName: true,
      role: true,
      learnerCategory: true,
      madrasaId: true,
      ustadVerification: { select: { status: true } },
    },
  });
  res.json({ user });
});