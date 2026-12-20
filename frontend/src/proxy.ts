import { NextResponse } from "next/server";
import type { NextRequest } from "next/server";

export function proxy(req: NextRequest) {
  const host = req.headers.get("host") || "";
  const { pathname } = req.nextUrl;

  // Detect ops.* or admin.* subdomain in production hosting
  const isAdminSubdomain =
    host.startsWith("ops.") || host.startsWith("admin.");

  if (isAdminSubdomain && !pathname.startsWith("/admin") && !pathname.startsWith("/_next") && !pathname.startsWith("/images") && !pathname.startsWith("/fonts")) {
    const url = req.nextUrl.clone();
    url.pathname = pathname === "/" ? "/admin" : `/admin${pathname}`;
    return NextResponse.rewrite(url);
  }

  return NextResponse.next();
}

export const config = {
  matcher: ["/((?!api|_next/static|_next/image|favicon.ico).*)"],
};