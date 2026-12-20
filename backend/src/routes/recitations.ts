import fs from "node:fs";
import path from "node:path";
import crypto from "node:crypto";
import { Router } from "express";
import multer from "multer";
import { prisma } from "../lib/prisma.js";
import { requireAuth } from "../middleware/auth.js";

export const recitationsRouter = Router();

const UPLOAD_DIR = path.resolve(process.cwd(), "uploads");
fs.mkdirSync(UPLOAD_DIR, { recursive: true });

const ALLOWED_EXTS = new Set([".mp3", ".wav", ".m4a", ".webm", ".ogg"]);

const storage = multer.diskStorage({
  destination: (_req, _file, cb) => cb(null, UPLOAD_DIR),
  filename: (_req, file, cb) => {
    const ext = path.extname(file.originalname).toLowerCase() || ".webm";
    const safeExt = ALLOWED_EXTS.has(ext) ? ext : ".webm";
    const unique = `${Date.now()}-${crypto.randomBytes(6).toString("hex")}${safeExt}`;
    cb(null, unique);
  },
});

const upload = multer({
  storage,
  limits: { fileSize: 50 * 1024 * 1024 }, // 50MB max
  fileFilter: (_req, file, cb) => {
    const ext = path.extname(file.originalname).toLowerCase();
    const isAudioMime = file.mimetype.startsWith("audio/") || file.mimetype === "application/octet-stream";
    if (isAudioMime || ALLOWED_EXTS.has(ext)) {
      cb(null, true);
    } else {
      cb(new Error("Only audio files (.mp3, .wav, .m4a, .webm, .ogg) are allowed"));
    }
  },
});

// 1. Full-Surah Audio Upload (.mp3 / .wav / .m4a)
recitationsRouter.post("/upload", requireAuth, upload.single("audio"), async (req, res) => {
  if (!req.file) {
    res.status(400).json({ error: "No audio file uploaded (field name must be 'audio')" });
    return;
  }

  const verseId = typeof req.body.verseId === "string" && req.body.verseId.trim() ? req.body.verseId.trim() : "1:1";
  const durationSec = req.body.durationSec ? Number(req.body.durationSec) : null;

  const verse = await prisma.verse.findUnique({ where: { id: verseId } });
  if (!verse) {
    fs.unlinkSync(req.file.path);
    res.status(400).json({ error: `Invalid verseId: ${verseId}` });
    return;
  }

  const recitation = await prisma.recitation.create({
    data: {
      userId: req.user!.userId,
      madrasaId: req.user!.madrasaId,
      verseId: verse.id,
      audioR2Key: `local/uploads/${req.file.filename}`,
      durationSec: Number.isFinite(durationSec) ? durationSec : null,
      status: "QUEUED",
    },
    include: {
      verse: { select: { surah: true, ayah: true, surahNameEn: true } },
    },
  });

  res.status(201).json({ message: "Audio uploaded and queued", recitation });
});

// 2. Live Hands-Free Chunk-by-Chunk Auto-Sync
recitationsRouter.post("/chunk", requireAuth, upload.single("audio"), async (req, res) => {
  if (!req.file) {
    res.status(400).json({ error: "No audio chunk uploaded" });
    return;
  }

  const sessionId = typeof req.body.sessionId === "string" && req.body.sessionId.trim()
    ? req.body.sessionId.trim()
    : crypto.randomUUID();
  const chunkIndex = Number.isInteger(Number(req.body.chunkIndex)) ? Number(req.body.chunkIndex) : 0;
  const verseId = typeof req.body.verseId === "string" && req.body.verseId.trim() ? req.body.verseId.trim() : "78:1";
  const durationSec = req.body.durationSec ? Number(req.body.durationSec) : null;

  const recitation = await prisma.recitation.create({
    data: {
      userId: req.user!.userId,
      madrasaId: req.user!.madrasaId,
      verseId,
      sessionId,
      chunkIndex,
      audioR2Key: `local/uploads/${req.file.filename}`,
      durationSec: Number.isFinite(durationSec) ? durationSec : null,
      status: "QUEUED",
    },
  });

  res.status(201).json({
    synced: true,
    sessionId,
    chunkIndex,
    recitationId: recitation.id,
    status: recitation.status,
  });
});

// 3. Get Current User's Synced Sessions & Recent Submissions
recitationsRouter.get("/mine", requireAuth, async (req, res) => {
  const recitations = await prisma.recitation.findMany({
    where: { userId: req.user!.userId },
    orderBy: { createdAt: "desc" },
    take: 30,
    include: {
      verse: { select: { id: true, surah: true, ayah: true, surahNameEn: true, surahNameAr: true } },
    },
  });

  res.json({ count: recitations.length, recitations });
});