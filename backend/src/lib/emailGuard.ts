import dns from "dns/promises";

// Top disposable & temporary email providers (easily extensible)
const DISPOSABLE_DOMAINS = new Set([
  "10minutemail.com", "10minutemail.net", "tempmail.com", "temp-mail.org", "temp-mail.io",
  "guerrillamail.com", "guerrillamail.net", "guerrillamail.org", "sharklasers.com",
  "mailinator.com", "yopmail.com", "yopmail.fr", "yopmail.net", "cool.fr.nf",
  "throwawaymail.com", "getnada.com", "nada.email", "dispostable.com", "maildrop.cc",
  "trashmail.com", "trashmail.net", "fakeinbox.com", "mohmal.com", "emailondeck.com",
  "mintemail.com", "mytemp.email", "burnermail.io", "mailnesia.com", "tmpmail.org",
  "tmpmail.net", "internxt.com", "dropmail.me", "moakt.com", "inboxkitten.com",
  "spamgourmet.com", "getairmail.com", "mailcatch.com", "tempinbox.com", "crazymailing.com",
]);

const SUSPICIOUS_KEYWORDS = ["tempmail", "temp-mail", "10minute", "guerrilla", "throwaway", "disposable", "trashmail", "fakeinbox", "yopmail"];

export async function validateAuthenticEmail(rawEmail: string): Promise<{ ok: boolean; email?: string; error?: string }> {
  const email = String(rawEmail || "").trim().toLowerCase();
  const emailRegex = /^[a-z0-9._%+-]+@[a-z0-9.-]+\.[a-z]{2,}$/;

  if (!emailRegex.test(email)) {
    return { ok: false, error: "সঠিক ইমেইল ঠিকানা লিখুন।" };
  }

  const domain = email.split("@")[1];
  if (!domain) return { ok: false, error: "ইমেইল ডোমেইন সঠিক নয়।" };

  // 1. Block known disposable domains & suspicious temp-mail patterns
  if (DISPOSABLE_DOMAINS.has(domain) || SUSPICIOUS_KEYWORDS.some((kw) => domain.includes(kw))) {
    return {
      ok: false,
      error: "টেম্পোরারি বা ডিসপোজেবল ইমেইল অনুমোদিত নয়। অনুগ্রহ করে আপনার আসল Gmail, Outlook বা প্রফেশনাল ইমেইল ব্যবহার করুন।",
    };
  }

  // 2. Live DNS MX Record check (verifies the domain actually receives real emails)
  try {
    const mxRecords = await dns.resolveMx(domain);
    if (!mxRecords || mxRecords.length === 0) {
      return { ok: false, error: "এই ইমেইল ডোমেইনটি সক্রিয় নয়। আসল ইমেইল ব্যবহার করুন।" };
    }
  } catch {
    return { ok: false, error: "ইমেইল ডোমেইন যাচাই করা যায়নি। সঠিক ইমেইল দিন।" };
  }

  return { ok: true, email };
}