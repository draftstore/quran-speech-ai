import fs from "fs";
import path from "path";
import XLSX from "xlsx";
import { PrismaClient } from "@prisma/client";

const prisma = new PrismaClient();

function cleanStr(val) {
  if (val === null || val === undefined) return null;
  const s = String(val).replace(/\s+/g, " ").trim();
  return s.length > 0 ? s : null;
}

function cleanPhone(val) {
  const s = cleanStr(val);
  if (!s) return null;
  const digits = s.replace(/\D/g, "");
  if (digits.length === 10 && digits.startsWith("1")) return "0" + digits;
  return s;
}

async function main() {
  const filePath = process.argv[2] || path.join(process.cwd(), "data", "madrasas.xls");
  if (!fs.existsSync(filePath)) {
    console.error("File not found:", filePath);
    console.error("Usage: node scripts/import_madrasas.mjs <path-to-xls-file>");
    process.exit(1);
  }

  console.log("Reading Excel file:", filePath);
  const wb = XLSX.readFile(filePath);
  const sheet = wb.Sheets[wb.SheetNames[0]];
  const rows = XLSX.utils.sheet_to_json(sheet, { defval: null });
  console.log(`Found ${rows.length} rows. Preparing bulk insert...`);

  const records = [];
  for (const r of rows) {
    const eiin = cleanStr(r.EIIN);
    const name = cleanStr(r.NAME);
    if (!eiin || !name) continue;

    const division = cleanStr(r.DIVISION);
    const district = cleanStr(r.DISTRICT);
    const upazilaThana = cleanStr(r.UPAZILA_THANA);
    const address = [upazilaThana, district, division].filter(Boolean).join(", ");

    records.push({
      name,
      eiin,
      studentCode: `EIIN-${eiin}`,
      teacherInviteCode: `TCH-${eiin}`,
      division,
      district,
      upazilaThana,
      eduLevel: cleanStr(r.EDU_LEVEL),
      officialPhone: cleanPhone(r.MOBILE),
      email: cleanStr(r.EMAIL),
      management: cleanStr(r.MANAGEMENT),
      mpo: cleanStr(r.MPO),
      studType: cleanStr(r.STUD_TYPE),
      address: address || "Bangladesh",
      isVerified: true,
    });
  }

  const BATCH = 500;
  let inserted = 0;
  for (let i = 0; i < records.length; i += BATCH) {
    const chunk = records.slice(i, i + BATCH);
    const res = await prisma.madrasa.createMany({ data: chunk, skipDuplicates: true });
    inserted += res.count;
    process.stdout.write(`\rProcessed ${Math.min(i + BATCH, records.length)}/${records.length} (New inserted: ${inserted})`);
  }

  const total = await prisma.madrasa.count();
  console.log(`\nDone! Total Madrasas in PostgreSQL: ${total}`);
}

main()
  .catch((e) => {
    console.error(e);
    process.exit(1);
  })
  .finally(() => prisma.$disconnect());