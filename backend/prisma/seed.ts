import fs from "node:fs";
import path from "node:path";
import { PrismaClient } from "@prisma/client";

const prisma = new PrismaClient();

interface MasterRecord {
  id: string;
  surah: number;
  ayah: number;
  surah_name_ar: string;
  surah_name_en: string;
  uthmani: string;
  uccharon_bn?: string;
  words_bn?: string[];
  meaning_bn?: string;
  breath_guide_bn?: string | null;
  qari_url?: string | null;
  min_duration_sec?: number | null;
  allow_mid_pause?: boolean;
}

async function main() {
  const jsonPath = path.resolve(process.cwd(), "..", "data", "quran_unified_master.json");
  if (!fs.existsSync(jsonPath)) {
    throw new Error(`Master JSON not found at: ${jsonPath}`);
  }

  const raw = fs.readFileSync(jsonPath, "utf-8");
  const parsed = JSON.parse(raw) as { records?: MasterRecord[] };
  const records = parsed.records ?? [];

  if (records.length === 0) {
    throw new Error("No verse records found in quran_unified_master.json");
  }

  const verseRows = records.map((r) => ({
    id: r.id,
    surah: r.surah,
    ayah: r.ayah,
    surahNameAr: r.surah_name_ar,
    surahNameEn: r.surah_name_en,
    textUthmani: r.uthmani,
    uccharonBn: r.uccharon_bn ?? "",
    wordsBn: r.words_bn ?? [],
    meaningBn: r.meaning_bn ?? "",
    breathGuideBn: r.breath_guide_bn ?? null,
    qariUrl: r.qari_url ?? null,
    minDurationSec: r.min_duration_sec ?? null,
    allowMidPause: Boolean(r.allow_mid_pause),
  }));

  const result = await prisma.verse.createMany({
    data: verseRows,
    skipDuplicates: true,
  });

  console.log(`✅ Seeded ${result.count} new verses (total in JSON: ${records.length}).`);
}

main()
  .catch((err) => {
    console.error("❌ Seed failed:", err);
    process.exit(1);
  })
  .finally(async () => {
    await prisma.$disconnect();
  });