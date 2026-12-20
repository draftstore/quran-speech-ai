import type { Request, Response, NextFunction } from "express";
import jwt from "jsonwebtoken";
import type { UserRole } from "@prisma/client";

export interface AuthPayload {
  userId: string;
  role: UserRole;
  madrasaId: string | null;
}

declare global {
  namespace Express {
    interface Request {
      user?: AuthPayload;
    }
  }
}

export const JWT_SECRET = process.env.JWT_SECRET || "dev-only-secret-change-in-prod";

export function signToken(payload: AuthPayload): string {
  return jwt.sign(payload, JWT_SECRET, { expiresIn: "7d" });
}

export function requireAuth(req: Request, res: Response, next: NextFunction) {
  const header = req.headers.authorization;
  if (!header?.startsWith("Bearer ")) {
    res.status(401).json({ error: "Unauthorized: Missing token" });
    return;
  }

  try {
    const token = header.slice(7);
    const decoded = jwt.verify(token, JWT_SECRET) as Partial<AuthPayload> & { id?: string };
    req.user = {
      userId: decoded.userId || decoded.id || "",
      role: decoded.role as UserRole,
      madrasaId: decoded.madrasaId ?? null,
    };
    next();
  } catch {
    res.status(401).json({ error: "Unauthorized: Invalid or expired token" });
  }
}

export function requireRole(...allowedRoles: UserRole[]) {
  return (req: Request, res: Response, next: NextFunction) => {
    if (!req.user || !allowedRoles.includes(req.user.role)) {
      res.status(403).json({ error: "Forbidden: Insufficient permissions" });
      return;
    }
    next();
  };
}

export function assertSameMadrasaOrAdmin(
  req: Request,
  targetMadrasaId: string | null
): boolean {
  if (!req.user) return false;
  if (req.user.role === "SUPER_ADMIN" || req.user.role === "MODERATOR") return true;
  if (!req.user.madrasaId || !targetMadrasaId) return false;
  return req.user.madrasaId === targetMadrasaId;
}