import { Router, Request, Response } from "express";
import { prisma } from "../lib/prisma.js";

const router = Router();

function formatMadrasa(m: {
  id: string;
  name: string;
  eiin: string | null;
  studentCode: string;
  teacherInviteCode: string;
  division: string | null;
  district: string | null;
  upazilaThana: string | null;
  eduLevel: string | null;
  officialPhone: string | null;
  email: string | null;
  management: string | null;
  mpo: string | null;
  studType: string | null;
  address: string | null;
  isVerified: boolean;
}) {
  return {
    id: m.id,
    code: m.studentCode,
    teacherInviteCode: m.teacherInviteCode,
    eiin: m.eiin || (m.studentCode.startsWith("EIIN-") ? m.studentCode.replace("EIIN-", "") : null),
    name: m.name,
    division: m.division,
    district: m.district || m.address || "Bangladesh",
    upazilaThana: m.upazilaThana,
    eduLevel: m.eduLevel,
    officialPhone: m.officialPhone,
    email: m.email,
    management: m.management,
    mpo: m.mpo,
    studType: m.studType,
    address: m.address,
    isVerified: m.isVerified,
    type: m.eduLevel || (m.studentCode.startsWith("EIIN-") ? "\u0986\u09B2\u09BF\u09DF\u09BE" : "\u0995\u0993\u09AE\u09BF"),
  };
}

// GET /api/madrasas/locations?division=...&district=...
router.get("/locations", async (req: Request, res: Response) => {
  try {
    const division = String(req.query.division || "").trim();
    const district = String(req.query.district || "").trim();

    const divisionsRaw = await prisma.madrasa.findMany({
      where: { isVerified: true, division: { not: null } },
      distinct: ["division"],
      select: { division: true },
      orderBy: { division: "asc" },
    });

    const districtsRaw = division
      ? await prisma.madrasa.findMany({
          where: { isVerified: true, division, district: { not: null } },
          distinct: ["district"],
          select: { district: true },
          orderBy: { district: "asc" },
        })
      : [];

    const upazilasRaw =
      division && district
        ? await prisma.madrasa.findMany({
            where: { isVerified: true, division, district, upazilaThana: { not: null } },
            distinct: ["upazilaThana"],
            select: { upazilaThana: true },
            orderBy: { upazilaThana: "asc" },
          })
        : [];

    res.json({
      divisions: divisionsRaw.map((d) => d.division).filter(Boolean),
      districts: districtsRaw.map((d) => d.district).filter(Boolean),
      upazilas: upazilasRaw.map((u) => u.upazilaThana).filter(Boolean),
    });
  } catch (err) {
    console.error("Locations error:", err);
    res.status(500).json({ error: "\u09B2\u09CB\u0995\u09C7\u09B6\u09A8 \u09B2\u09CB\u09A1 \u0995\u09B0\u09BE \u09AF\u09BE\u09DF\u09A8\u09BF\u0964" });
  }
});

// GET /api/madrasas?q=...&division=...&district=...&upazila=...&page=1&limit=5
router.get("/", async (req: Request, res: Response) => {
  try {
    const q = String(req.query.q || "").trim();
    const division = String(req.query.division || "").trim();
    const district = String(req.query.district || "").trim();
    const upazila = String(req.query.upazila || "").trim();
    const page = Math.max(1, Number(req.query.page) || 1);
    const limit = Math.min(50, Math.max(1, Number(req.query.limit) || (q || division ? 15 : 5)));

    const where: Record<string, unknown> = { isVerified: true };
    if (division) where.division = division;
    if (district) where.district = district;
    if (upazila) where.upazilaThana = upazila;
    if (q) {
      where.OR = [
        { name: { contains: q, mode: "insensitive" } },
        { eiin: { contains: q, mode: "insensitive" } },
        { district: { contains: q, mode: "insensitive" } },
        { upazilaThana: { contains: q, mode: "insensitive" } },
        { studentCode: { contains: q, mode: "insensitive" } },
      ];
    }

    const [items, total] = await Promise.all([
      prisma.madrasa.findMany({
        where,
        orderBy: { name: "asc" },
        skip: (page - 1) * limit,
        take: limit,
      }),
      prisma.madrasa.count({ where }),
    ]);

    res.json({
      madrasas: items.map(formatMadrasa),
      total,
      page,
      totalPages: Math.max(1, Math.ceil(total / limit)),
    });
  } catch (err) {
    console.error("Madrasa search error:", err);
    res.status(500).json({ error: "\u09AE\u09BE\u09A6\u09CD\u09B0\u09BE\u09B8\u09BE \u09A4\u09BE\u09B2\u09BF\u0995\u09BE \u09B2\u09CB\u09A1 \u0995\u09B0\u09BE \u09AF\u09BE\u09DF\u09A8\u09BF\u0964" });
  }
});

// POST /api/madrasas (Student/Teacher self-add -> pending admin verification)
router.post("/", async (req: Request, res: Response) => {
  try {
    const name = String(req.body?.name || "").trim();
    const officialPhone = String(req.body?.officialPhone || req.body?.phone || "").trim();
    const district = String(req.body?.district || "").trim() || null;

    if (name.length < 3) {
      res.status(400).json({ error: "\u09AE\u09BE\u09A6\u09CD\u09B0\u09BE\u09B8\u09BE\u09B0 \u09B8\u09A0\u09BF\u0995 \u09A8\u09BE\u09AE \u09B2\u09BF\u0996\u09C1\u09A8 (\u0995\u09AE\u09AA\u0995\u09CD\u09B7\u09C7 \u09E9 \u0985\u0995\u09CD\u09B7\u09B0)\u0964" });
      return;
    }
    if (officialPhone.length < 10) {
      res.status(400).json({ error: "\u09AA\u09CD\u09B0\u09BF\u09A8\u09CD\u09B8\u09BF\u09AA\u09BE\u09B2 \u09AC\u09BE \u09B9\u09C1\u099C\u09C1\u09B0\u09C7\u09B0 \u09B8\u09A0\u09BF\u0995 \u09AE\u09CB\u09AC\u09BE\u0987\u09B2 \u09A8\u09AE\u09CD\u09AC\u09B0 \u09A6\u09BF\u09A8\u0964" });
      return;
    }

    const existing = await prisma.madrasa.findFirst({
      where: { name: { equals: name, mode: "insensitive" } },
    });
    if (existing) {
      res.json({ madrasa: formatMadrasa(existing) });
      return;
    }

    const rand = Math.floor(100000 + Math.random() * 900000);
    const created = await prisma.madrasa.create({
      data: {
        name,
        officialPhone,
        district,
        address: district || "Bangladesh",
        studentCode: `MDR-PND-${rand}`,
        teacherInviteCode: `TCH-PND-${rand}`,
        isVerified: false,
      },
    });

    res.status(201).json({ madrasa: formatMadrasa(created), pendingVerification: true });
  } catch (err) {
    console.error("Madrasa create error:", err);
    res.status(500).json({ error: "\u09A8\u09A4\u09C1\u09A8 \u09AE\u09BE\u09A6\u09CD\u09B0\u09BE\u09B8\u09BE \u09B8\u0982\u09B0\u0995\u09CD\u09B7\u09A3 \u0995\u09B0\u09BE \u09AF\u09BE\u09DF\u09A8\u09BF\u0964" });
  }
});

// ADMIN: GET /api/madrasas/admin/list?q=...&verified=all|true|false&page=1
router.get("/admin/list", async (req: Request, res: Response) => {
  try {
    const q = String(req.query.q || "").trim();
    const verifiedParam = String(req.query.verified || "all");
    const page = Math.max(1, Number(req.query.page) || 1);
    const limit = Math.min(50, Math.max(1, Number(req.query.limit) || 20));

    const where: Record<string, unknown> = {};
    if (verifiedParam === "true") where.isVerified = true;
    if (verifiedParam === "false") where.isVerified = false;
    if (q) {
      where.OR = [
        { name: { contains: q, mode: "insensitive" } },
        { eiin: { contains: q, mode: "insensitive" } },
        { officialPhone: { contains: q, mode: "insensitive" } },
        { district: { contains: q, mode: "insensitive" } },
      ];
    }

    const [items, total, pendingCount] = await Promise.all([
      prisma.madrasa.findMany({
        where,
        orderBy: [{ isVerified: "asc" }, { createdAt: "desc" }],
        skip: (page - 1) * limit,
        take: limit,
      }),
      prisma.madrasa.count({ where }),
      prisma.madrasa.count({ where: { isVerified: false } }),
    ]);

    res.json({
      madrasas: items.map(formatMadrasa),
      total,
      pendingCount,
      page,
      totalPages: Math.max(1, Math.ceil(total / limit)),
    });
  } catch (err) {
    console.error("Admin list error:", err);
    res.status(500).json({ error: "Failed to load admin madrasa list." });
  }
});

// ADMIN: PATCH /api/madrasas/admin/:id (Approve or edit any field)
router.patch("/admin/:id", async (req: Request, res: Response) => {
  try {
    const id = String(req.params.id);
    const b = req.body || {};
    const updated = await prisma.madrasa.update({
      where: { id },
      data: {
        ...(b.name !== undefined && { name: String(b.name).trim() }),
        ...(b.eiin !== undefined && { eiin: b.eiin ? String(b.eiin).trim() : null }),
        ...(b.division !== undefined && { division: b.division ? String(b.division).trim() : null }),
        ...(b.district !== undefined && { district: b.district ? String(b.district).trim() : null }),
        ...(b.upazilaThana !== undefined && { upazilaThana: b.upazilaThana ? String(b.upazilaThana).trim() : null }),
        ...(b.eduLevel !== undefined && { eduLevel: b.eduLevel ? String(b.eduLevel).trim() : null }),
        ...(b.officialPhone !== undefined && { officialPhone: b.officialPhone ? String(b.officialPhone).trim() : null }),
        ...(b.email !== undefined && { email: b.email ? String(b.email).trim() : null }),
        ...(b.management !== undefined && { management: b.management ? String(b.management).trim() : null }),
        ...(b.mpo !== undefined && { mpo: b.mpo ? String(b.mpo).trim() : null }),
        ...(b.studType !== undefined && { studType: b.studType ? String(b.studType).trim() : null }),
        ...(b.isVerified !== undefined && { isVerified: Boolean(b.isVerified) }),
      },
    });
    res.json({ madrasa: formatMadrasa(updated) });
  } catch (err) {
    console.error("Admin update error:", err);
    res.status(500).json({ error: "Failed to update madrasa." });
  }
});

// ADMIN: DELETE /api/madrasas/admin/:id
router.delete("/admin/:id", async (req: Request, res: Response) => {
  try {
    await prisma.madrasa.delete({ where: { id: String(req.params.id) } });
    res.json({ deleted: true });
  } catch (err) {
    console.error("Admin delete error:", err);
    res.status(500).json({ error: "Failed to delete madrasa." });
  }
});

// ADMIN: POST /api/madrasas/admin (Direct create with all 11 fields)
router.post("/admin", async (req: Request, res: Response) => {
  try {
    const b = req.body || {};
    const name = String(b.name || "").trim();
    if (name.length < 3) {
      res.status(400).json({ error: "Madrasa name is required (min 3 chars)." });
      return;
    }
    const eiin = b.eiin ? String(b.eiin).trim() : null;
    const rand = Math.floor(100000 + Math.random() * 900000);
    const division = b.division ? String(b.division).trim() : null;
    const district = b.district ? String(b.district).trim() : null;
    const upazilaThana = b.upazilaThana ? String(b.upazilaThana).trim() : null;
    const address = [upazilaThana, district, division].filter(Boolean).join(", ") || "Bangladesh";

    const created = await prisma.madrasa.create({
      data: {
        name,
        eiin,
        studentCode: eiin ? `EIIN-${eiin}` : `MDR-${rand}`,
        teacherInviteCode: eiin ? `TCH-${eiin}` : `TCH-${rand}`,
        division,
        district,
        upazilaThana,
        eduLevel: b.eduLevel ? String(b.eduLevel).trim() : null,
        officialPhone: b.officialPhone ? String(b.officialPhone).trim() : null,
        email: b.email ? String(b.email).trim() : null,
        management: b.management ? String(b.management).trim() : null,
        mpo: b.mpo ? String(b.mpo).trim() : null,
        studType: b.studType ? String(b.studType).trim() : null,
        address,
        isVerified: b.isVerified !== undefined ? Boolean(b.isVerified) : true,
      },
    });
    res.status(201).json({ madrasa: formatMadrasa(created) });
  } catch (err) {
    console.error("Admin create error:", err);
    res.status(500).json({ error: "Failed to create madrasa (check duplicate EIIN)." });
  }
});

export default router;