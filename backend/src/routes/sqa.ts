import { Router, Request, Response } from "express";
import { UserRole } from "@prisma/client";
import { requireAuth, requireRole } from "../middleware/auth.js";
import { exec } from "child_process";
import path from "path";
import fs from "fs";
import { ddosProtectionEnabled, setDdosProtection, totalBlockedRequests } from "../middleware/security.js";

const router = Router();
let isRunning = false;

// GET /api/sqa/status
router.get("/status", (_req: Request, res: Response) => {
  res.json({
    ddosProtectionEnabled,
    totalBlockedRequests,
    isRunning,
  });
});

// POST /api/sqa/toggle-ddos
router.post("/toggle-ddos", requireAuth, requireRole(UserRole.SUPER_ADMIN), (req: Request, res: Response) => {
  const { enabled } = req.body || {};
  if (typeof enabled !== "boolean") {
    res.status(400).json({ error: "enabled (boolean) required" });
    return;
  }
  setDdosProtection(enabled);
  res.json({
    ddosProtectionEnabled,
    message: enabled
      ? "DDoS সুরক্ষা চালু (ON) করা হয়েছে।"
      : "SQA টেস্টের জন্য DDoS সুরক্ষা সাময়িকভাবে বন্ধ (OFF) করা হয়েছে।",
  });
});

// POST /api/sqa/run
router.post("/run", requireAuth, requireRole(UserRole.SUPER_ADMIN), (_req: Request, res: Response) => {
  if (isRunning) {
    res.status(409).json({ error: "একটি SQA রিগ্রেশন টেস্ট ইতিমধ্যে চলছে।" });
    return;
  }

  isRunning = true;
  const frontendDir = path.resolve(__dirname, "../../../frontend");
  const resultsPath = path.join(frontendDir, "playwright-report", "results.json");

  exec(
    "npx playwright test",
    { cwd: frontendDir, timeout: 180_000, maxBuffer: 10 * 1024 * 1024 },
    (error, stdout, stderr) => {
      isRunning = false;

      let parsedResults: unknown = null;
      if (fs.existsSync(resultsPath)) {
        try {
          parsedResults = JSON.parse(fs.readFileSync(resultsPath, "utf-8"));
        } catch {
          parsedResults = null;
        }
      }

      res.json({
        success: !error,
        timestamp: new Date().toISOString(),
        ddosProtectionEnabled,
        results: parsedResults,
        rawOutput: (stdout || stderr || "").slice(-4000),
      });
    }
  );
});

export default router;