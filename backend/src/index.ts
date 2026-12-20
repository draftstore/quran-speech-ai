import "dotenv/config";
import express from "express";
import cors from "cors";
import helmet from "helmet";
import rateLimit from "express-rate-limit";
import { prisma } from "./lib/prisma.js";
import { authRouter } from "./routes/auth.js";
import { versesRouter } from "./routes/verses.js";
import { recitationsRouter } from "./routes/recitations.js";
import { contactRouter } from "./routes/contact.js";
import { adminRouter } from "./routes/admin.js";
import { securityRouter } from "./routes/security.js";
import { otpRouter } from "./routes/otp.js";
import { userAuthRouter } from "./routes/userAuth.js";
import { enterpriseSecurityMiddleware } from "./middleware/security.js";
import sqaRouter from "./routes/sqa.js";
import madrasasRouter from "./routes/madrasas.js";
import optionsRouter from "./routes/options.js";
import cmsRouter from "./routes/cms.js";

const app = express();
const PORT = Number(process.env.PORT) || 4000;

app.use(helmet());
app.use(cors({ origin: process.env.FRONTEND_URL || "http://localhost:3000", credentials: true }));
app.use(express.json({ limit: "2mb" }));
app.use(enterpriseSecurityMiddleware);

app.get("/api/health", async (_req, res) => {
  try {
    const verseCount = await prisma.verse.count();
    res.json({ status: "ok", db: "connected", seededVerses: verseCount });
  } catch {
    res.status(503).json({ status: "error", db: "disconnected" });
  }
});

const authLimiter = rateLimit({
  windowMs: 15 * 60 * 1000,
  max: 20,
  standardHeaders: true,
  legacyHeaders: false,
  message: { error: "\u0985\u09A8\u09C7\u0995\u09AC\u09BE\u09B0 \u099A\u09C7\u09B7\u09CD\u099F\u09BE \u0995\u09B0\u09BE \u09B9\u09DF\u09C7\u099B\u09C7\u0964 \u09E7\u09EB \u09AE\u09BF\u09A8\u09BF\u099F \u09AA\u09B0 \u0986\u09AC\u09BE\u09B0 \u099A\u09C7\u09B7\u09CD\u099F\u09BE \u0995\u09B0\u09C1\u09A8\u0964" },
});

const otpLimiter = rateLimit({
  windowMs: 15 * 60 * 1000,
  max: 10,
  standardHeaders: true,
  legacyHeaders: false,
  message: { error: "\u0985\u09A8\u09C7\u0995\u09AC\u09BE\u09B0 OTP \u099A\u09BE\u0993\u09DF\u09BE \u09B9\u09DF\u09C7\u099B\u09C7\u0964 \u0995\u09BF\u099B\u09C1\u0995\u09CD\u09B7\u09A3 \u09AA\u09B0 \u099A\u09C7\u09B7\u09CD\u099F\u09BE \u0995\u09B0\u09C1\u09A8\u0964" },
});

app.use("/api/auth", authLimiter);
app.use("/api/otp", otpLimiter);
app.use("/api/auth", authRouter);
app.use("/api/cms", cmsRouter);
app.use("/api/options", optionsRouter);
app.use("/api/madrasas", madrasasRouter);
app.use("/api/sqa", sqaRouter);
app.use("/api/verses", versesRouter);
app.use("/api/recitations", recitationsRouter);
app.use("/api/contact", contactRouter);
app.use("/api/admin", adminRouter);
app.use("/api/admin/security", securityRouter);
app.use("/api/otp", otpRouter);
app.use("/api/auth", userAuthRouter);

app.listen(PORT, () => {
  console.log(`🚀 QuranAI Backend running at http://localhost:${PORT}`);
});