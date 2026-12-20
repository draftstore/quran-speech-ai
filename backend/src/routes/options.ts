import { Router, Request, Response } from "express";
import { UserRole } from "@prisma/client";
import { prisma } from "../lib/prisma.js";
import { requireAuth, requireRole } from "../middleware/auth.js";

const router = Router();

// GET /api/options?category=... (100% PostgreSQL)
router.get("/", async (req: Request, res: Response) => {
  try {
    const category = typeof req.query.category === "string" ? req.query.category.trim() : undefined;

    const options = await prisma.systemOption.findMany({
      where: {
        isActive: true,
        ...(category ? { category } : {}),
      },
      orderBy: [{ sortOrder: "asc" }, { createdAt: "asc" }],
    });

    res.json({ options });
  } catch (err) {
    console.error("Options fetch error:", err);
    res.status(500).json({ error: "অপশন লোড করা যায়নি।" });
  }
});

// POST /api/options (SUPER_ADMIN only)
router.post("/", requireAuth, requireRole(UserRole.SUPER_ADMIN), async (req: Request, res: Response) => {
  try {
    const category = String(req.body?.category || "").trim();
    const value = String(req.body?.value || "").trim();
    const label = String(req.body?.label || value).trim();
    const sortOrder = Number.isFinite(Number(req.body?.sortOrder)) ? Number(req.body.sortOrder) : 99;

    if (!category || !value || !label) {
      res.status(400).json({ error: "category, value এবং label আবশ্যক।" });
      return;
    }

    const option = await prisma.systemOption.create({
      data: { category, value, label, sortOrder, isActive: true },
    });

    res.status(201).json({ option });
  } catch (err) {
    console.error("Option create error:", err);
    res.status(500).json({ error: "নতুন অপশন সংরক্ষণ করা যায়নি।" });
  }
});

// DELETE /api/options/:id (SUPER_ADMIN only)
router.delete("/:id", requireAuth, requireRole(UserRole.SUPER_ADMIN), async (req: Request, res: Response) => {
  try {
    const id = String(req.params.id || "").trim();
    if (!id) {
      res.status(400).json({ error: "অপশন ID আবশ্যক।" });
      return;
    }

    await prisma.systemOption.delete({ where: { id } });
    res.json({ ok: true });
  } catch (err) {
    console.error("Option delete error:", err);
    res.status(500).json({ error: "অপশন ডিলিট করা যায়নি।" });
  }
});

export default router;