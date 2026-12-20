import { Router } from "express";
import { prisma } from "../lib/prisma.js";

export const versesRouter = Router();

versesRouter.get("/surahs", async (_req, res) => {
  const surahs = await prisma.verse.groupBy({
    by: ["surah", "surahNameAr", "surahNameEn"],
    _count: { ayah: true },
    orderBy: { surah: "asc" },
  });

  res.json({
    count: surahs.length,
    surahs: surahs.map((s) => ({
      surah: s.surah,
      nameAr: s.surahNameAr,
      nameEn: s.surahNameEn,
      totalAyahs: s._count.ayah,
    })),
  });
});

versesRouter.get("/surah/:surahNumber", async (req, res) => {
  const surah = Number(req.params.surahNumber);
  if (!Number.isInteger(surah) || surah < 1 || surah > 114) {
    res.status(400).json({ error: "Invalid surah number" });
    return;
  }

  const verses = await prisma.verse.findMany({
    where: { surah },
    orderBy: { ayah: "asc" },
  });

  res.json({ surah, totalAyahs: verses.length, verses });
});