import { timingSafeEqual } from "node:crypto";
import { NextRequest, NextResponse } from "next/server";

function equalSecret(left: string, right: string): boolean {
  const a = Buffer.from(left);
  const b = Buffer.from(right);
  return a.length === b.length && timingSafeEqual(a, b);
}

export function proxy(request: NextRequest) {
  if (process.env.NODE_ENV !== "production") return NextResponse.next();

  const expectedUser = process.env.NUR_APP_ACCESS_USER;
  const expectedPassword = process.env.NUR_APP_ACCESS_PASSWORD;
  if (!expectedUser || !expectedPassword || expectedPassword.length < 20) {
    return new NextResponse("Nūr Studio is not configured for secure access.", { status: 503 });
  }

  const authorization = request.headers.get("authorization") || "";
  if (!authorization.startsWith("Basic ")) {
    return new NextResponse("Authentication required.", {
      status: 401,
      headers: { "WWW-Authenticate": 'Basic realm="Nur Studio", charset="UTF-8"', "Cache-Control": "no-store" }
    });
  }

  try {
    const decoded = Buffer.from(authorization.slice(6), "base64").toString("utf8");
    const separator = decoded.indexOf(":");
    if (separator < 1) throw new Error("Invalid credentials");
    const user = decoded.slice(0, separator);
    const password = decoded.slice(separator + 1);
    if (!equalSecret(user, expectedUser) || !equalSecret(password, expectedPassword)) throw new Error("Invalid credentials");
    return NextResponse.next();
  } catch {
    return new NextResponse("Invalid credentials.", {
      status: 401,
      headers: { "WWW-Authenticate": 'Basic realm="Nur Studio", charset="UTF-8"', "Cache-Control": "no-store" }
    });
  }
}

export const config = {
  matcher: ["/((?!_next/static|_next/image|favicon.ico).*)"]
};