import { Router, Request, Response } from "express";
import { UserRole } from "@prisma/client";
import { prisma } from "../lib/prisma.js";
import { requireAuth, requireRole } from "../middleware/auth.js";

const router = Router();

// GET /api/cms/:key (Public)
router.get("/:key", async (req: Request, res: Response) => {
  try {
    const key = String(req.params.key || "").trim();
    if (!key) {
      res.status(400).json({ error: "CMS key আবশ্যক।" });
      return;
    }

    const section = await prisma.cmsSection.findUnique({ where: { key } });
    res.json({ key, data: section?.data ?? null, updatedAt: section?.updatedAt ?? null });
  } catch (err) {
    console.error("CMS fetch error:", err);
    res.status(500).json({ error: "CMS ডেটা লোড করা যায়নি।" });
  }
});

// PUT /api/cms/:key (SUPER_ADMIN only)
router.put("/:key", requireAuth, requireRole(UserRole.SUPER_ADMIN), async (req: Request, res: Response) => {
  try {
    const key = String(req.params.key || "").trim();
    const payload = req.body?.data;

    if (!key || payload === undefined) {
      res.status(400).json({ error: "key এবং data আবশ্যক।" });
      return;
    }

    const updated = await prisma.cmsSection.upsert({
      where: { key },
      update: { data: payload, updatedBy: req.user?.userId ?? null },
      create: { key, data: payload, updatedBy: req.user?.userId ?? null },
    });

    res.json({ key: updated.key, data: updated.data, updatedAt: updated.updatedAt });
  } catch (err) {
    console.error("CMS update error:", err);
    res.status(500).json({ error: "CMS ডেটা সংরক্ষণ করা যায়নি।" });
  }
});

export default router;