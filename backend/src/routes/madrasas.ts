import { Router, Request, Response } from "express";
import { prisma } from "../lib/prisma.js";

const router = Router();

const SEED_MADRASAS = [
  { studentCode: "EIIN-108150", teacherInviteCode: "TCH-108150", name: "সরকারি মাদ্রাসা-ই-আলিয়া, ঢাকা", address: "ঢাকা" },
  { studentCode: "EIIN-108023", teacherInviteCode: "TCH-108023", name: "তা'মীরুল মিল্লাত কামিল মাদ্রাসা, ঢাকা", address: "ঢাকা" },
  { studentCode: "EIIN-104697", teacherInviteCode: "TCH-104697", name: "জামেয়া আহমদিয়া সুন্নিয়া কামিল মাদ্রাসা, চট্টগ্রাম", address: "চট্টগ্রাম" },
  { studentCode: "EIIN-130410", teacherInviteCode: "TCH-130410", name: "সরকারি আলিয়া মাদ্রাসা, সিলেট", address: "সিলেট" },
  { studentCode: "MDR-DHK-001", teacherInviteCode: "TCH-DHK-001", name: "জামিয়া রাহমানিয়া আরাবিয়া, মোহাম্মদপুর", address: "ঢাকা" },
  { studentCode: "MDR-DHK-002", teacherInviteCode: "TCH-DHK-002", name: "জামিয়া কুরআনিয়া আরাবিয়া, লালবাগ", address: "ঢাকা" },
  { studentCode: "MDR-DHK-003", teacherInviteCode: "TCH-DHK-003", name: "জামিয়া শারইয়্যাহ মালিবাগ, ঢাকা", address: "ঢাকা" },
  { studentCode: "MDR-DHK-004", teacherInviteCode: "TCH-DHK-004", name: "মারকাযুদ দাওয়াহ আলইসলামিয়া, ঢাকা", address: "ঢাকা" },
  { studentCode: "MDR-CTG-001", teacherInviteCode: "TCH-CTG-001", name: "আল-জামিয়াতুল আহলিয়া দারুল উলূম মুঈনুল ইসলাম, হাটহাজারী", address: "চট্টগ্রাম" },
  { studentCode: "MDR-CTG-002", teacherInviteCode: "TCH-CTG-002", name: "আল-জামিয়াতুল ইসলামিয়া পটিয়া, চট্টগ্রাম", address: "চট্টগ্রাম" },
  { studentCode: "MDR-SYL-001", teacherInviteCode: "TCH-SYL-001", name: "জামিয়া তাওয়াক্কুলিয়া রেঙ্গা, সিলেট", address: "সিলেট" },
  { studentCode: "MDR-BBR-001", teacherInviteCode: "TCH-BBR-001", name: "জামিয়া ইসলামিয়া ইউনুছিয়া, ব্রাহ্মণবাড়িয়া", address: "ব্রাহ্মণবাড়িয়া" },
];

let seeded = false;
async function ensureSeeded() {
  if (seeded) return;
  const count = await prisma.madrasa.count();
  if (count === 0) {
    await prisma.madrasa.createMany({ data: SEED_MADRASAS, skipDuplicates: true });
  }
  seeded = true;
}

function formatMadrasa(m: {
  id: string;
  name: string;
  studentCode: string;
  teacherInviteCode: string;
  address: string | null;
}) {
  const isEiin = m.studentCode.startsWith("EIIN-");
  return {
    id: m.id,
    code: m.studentCode,
    teacherInviteCode: m.teacherInviteCode,
    eiin: isEiin ? m.studentCode.replace("EIIN-", "") : null,
    name: m.name,
    district: m.address || "বাংলাদেশ",
    type: isEiin ? "আলিয়া" : "কওমি",
  };
}

// GET /api/madrasas?q=...
router.get("/", async (req: Request, res: Response) => {
  try {
    await ensureSeeded();
    const q = String(req.query.q || "").trim();

    const items = await prisma.madrasa.findMany({
      where: q
        ? {
            OR: [
              { name: { contains: q, mode: "insensitive" } },
              { address: { contains: q, mode: "insensitive" } },
              { studentCode: { contains: q, mode: "insensitive" } },
              { teacherInviteCode: { contains: q, mode: "insensitive" } },
            ],
          }
        : undefined,
      orderBy: { name: "asc" },
      take: 25,
    });

    res.json({ madrasas: items.map(formatMadrasa) });
  } catch (err) {
    console.error("Madrasa search error:", err);
    res.status(500).json({ error: "মাদ্রাসা তালিকা লোড করা যায়নি।" });
  }
});

// POST /api/madrasas (Dynamic add with auto-generated studentCode + teacherInviteCode)
router.post("/", async (req: Request, res: Response) => {
  try {
    const name = String(req.body?.name || "").trim();
    const address = String(req.body?.district || req.body?.address || "বাংলাদেশ").trim() || "বাংলাদেশ";
    const eiinRaw = req.body?.eiin ? String(req.body.eiin).trim() : null;

    if (name.length < 3) {
      res.status(400).json({ error: "মাদ্রাসার সঠিক নাম লিখুন (কমপক্ষে ৩ অক্ষর)।" });
      return;
    }

    const existing = await prisma.madrasa.findFirst({
      where: { name: { equals: name, mode: "insensitive" } },
    });
    if (existing) {
      res.json({ madrasa: formatMadrasa(existing) });
      return;
    }

    const rand = Math.floor(10000 + Math.random() * 90000);
    const studentCode = eiinRaw ? `EIIN-${eiinRaw}` : `MDR-${rand}`;
    const teacherInviteCode = eiinRaw ? `TCH-${eiinRaw}` : `TCH-${rand}`;

    const created = await prisma.madrasa.create({
      data: { name, studentCode, teacherInviteCode, address },
    });

    res.status(201).json({ madrasa: formatMadrasa(created) });
  } catch (err) {
    console.error("Madrasa create error:", err);
    res.status(500).json({ error: "নতুন মাদ্রাসা সংরক্ষণ করা যায়নি।" });
  }
});

export default router;