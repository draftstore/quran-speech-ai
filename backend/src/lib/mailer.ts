export function buildOtpEmailHtml(code: string, to: string): string {
  const digits = code.split("");
  const frontendUrl = process.env.FRONTEND_URL || "http://localhost:3000";
  const verifyLink = `${frontendUrl}/auth?email=${encodeURIComponent(to)}&code=${code}`;

  return `<!DOCTYPE html>
<html lang="bn">
<head><meta charset="UTF-8" /><meta name="viewport" content="width=device-width, initial-scale=1.0" /></head>
<body style="margin:0;padding:0;background:#F4F7F6;font-family:-apple-system,BlinkMacSystemFont,'Segoe UI',Roboto,sans-serif;">
  <table width="100%" cellpadding="0" cellspacing="0" style="padding:32px 16px;">
    <tr>
      <td align="center">
        <table width="100%" style="max-width:480px;background:#FFFFFF;border-radius:24px;border:1px solid #E2E8F0;overflow:hidden;box-shadow:0 12px 32px rgba(6,78,59,0.08);">
          <tr>
            <td style="background:linear-gradient(135deg,#064E3B,#043629);padding:28px 24px;text-align:center;">
              <div style="color:#FCD34D;font-size:12px;font-weight:700;letter-spacing:1px;">কুরআনএআই • নিরাপদ ভেরিফিকেশন</div>
              <h1 style="margin:8px 0 0;color:#FFFFFF;font-size:22px;">আপনার ভেরিফিকেশন কোড</h1>
            </td>
          </tr>
          <tr>
            <td style="padding:32px 24px;text-align:center;">
              <p style="margin:0 0 22px;color:#475569;font-size:14px;line-height:1.6;">
                কুরআনএআই-এ নিরাপদে প্রবেশ করতে নিচের ৪ সংখ্যার কোডটি ব্যবহার করুন। কোডটি আগামী <strong>১০ মিনিট</strong> কার্যকর থাকবে।
              </p>

              <!-- 4-Digit Luxury Boxes -->
              <table align="center" cellpadding="0" cellspacing="0" style="margin:0 auto 24px;">
                <tr>
                  ${digits
                    .map(
                      (d) =>
                        `<td style="padding:0 6px;"><div style="width:54px;height:62px;line-height:62px;border-radius:14px;background:#ECFDF5;border:2px solid #064E3B;color:#064E3B;font-size:28px;font-weight:800;text-align:center;">${d}</div></td>`
                    )
                    .join("")}
                </tr>
              </table>

              <!-- 1-Click Direct Verify Button (No Copy-Paste Needed) -->
              <div style="margin-bottom:22px;">
                <a href="${verifyLink}" style="display:inline-block;background:#064E3B;color:#FFFFFF;text-decoration:none;font-size:14px;font-weight:700;padding:14px 28px;border-radius:14px;box-shadow:0 6px 16px rgba(6,78,59,0.22);">
                  ইমেইল নিশ্চিত করুন &rarr;
                </a>
              </div>

              <p style="margin:0;color:#94A3B8;font-size:12px;">
                আপনি এই অনুরোধ না করে থাকলে ইমেইলটি উপেক্ষা করুন।
              </p>
            </td>
          </tr>
        </table>
      </td>
    </tr>
  </table>
</body>
</html>`;
}

export async function sendOtpEmail(to: string, code: string): Promise<{ deliveredVia: "RESEND" | "DEV_CONSOLE" }> {
  const apiKey = process.env.RESEND_API_KEY;
  const fromEmail = process.env.EMAIL_FROM || "QuranAI <onboarding@resend.dev>";
  const plainText = `${code} is your QuranAI verification code. It expires in 10 minutes.`;

  if (apiKey) {
    const res = await fetch("https://api.resend.com/emails", {
      method: "POST",
      headers: {
        Authorization: `Bearer ${apiKey}`,
        "Content-Type": "application/json",
      },
      body: JSON.stringify({
        from: fromEmail,
        to: [to],
        subject: `${code} — আপনার কুরআনএআই ভেরিফিকেশন কোড`,
        text: plainText,
        html: buildOtpEmailHtml(code, to),
      }),
    });
    if (res.ok) return { deliveredVia: "RESEND" };
  }

  console.log(`\n========================================`);
  console.log(`📧 [QURANAI OTP EMAIL] To: ${to}`);
  console.log(`🔑 4-Digit Code: ${code}`);
  console.log(`========================================\n`);
  return { deliveredVia: "DEV_CONSOLE" };
}
export async function sendPasswordResetEmail(to: string, rawToken: string): Promise<{ deliveredVia: "RESEND" | "DEV_CONSOLE" }> {
  const apiKey = process.env.RESEND_API_KEY;
  const fromEmail = process.env.EMAIL_FROM || "QuranAI <onboarding@resend.dev>";
  const frontendUrl = process.env.FRONTEND_URL || "http://localhost:3000";
  const resetLink = `${frontendUrl}/auth?resetToken=${encodeURIComponent(rawToken)}`;

  const html = `<!DOCTYPE html>
<html lang="bn">
<head><meta charset="UTF-8" /><meta name="viewport" content="width=device-width, initial-scale=1.0" /></head>
<body style="margin:0;padding:0;background:#F4F7F6;font-family:-apple-system,BlinkMacSystemFont,'Segoe UI',Roboto,sans-serif;">
  <table width="100%" cellpadding="0" cellspacing="0" style="padding:32px 16px;">
    <tr><td align="center">
      <table width="100%" style="max-width:480px;background:#FFFFFF;border-radius:24px;border:1px solid #E2E8F0;overflow:hidden;box-shadow:0 12px 32px rgba(6,78,59,0.08);">
        <tr>
          <td style="background:linear-gradient(135deg,#064E3B,#043629);padding:28px 24px;text-align:center;">
            <div style="color:#FCD34D;font-size:12px;font-weight:700;letter-spacing:1px;">কুরআনএআই • অ্যাকাউন্ট সুরক্ষা</div>
            <h1 style="margin:8px 0 0;color:#FFFFFF;font-size:22px;">পাসওয়ার্ড রিসেট অনুরোধ</h1>
          </td>
        </tr>
        <tr>
          <td style="padding:32px 24px;text-align:center;">
            <p style="margin:0 0 24px;color:#475569;font-size:14px;line-height:1.6;">
              আপনার কুরআনএআই অ্যাকাউন্টের পাসওয়ার্ড পরিবর্তন করতে নিচের বাটনে ক্লিক করুন। নিরাপত্তার স্বার্থে এই লিংকটি আগামী <strong>১৫ মিনিট</strong> কার্যকর থাকবে এবং একবারই ব্যবহার করা যাবে।
            </p>
            <div style="margin-bottom:24px;">
              <a href="${resetLink}" style="display:inline-block;background:#064E3B;color:#FFFFFF;text-decoration:none;font-size:14px;font-weight:700;padding:14px 28px;border-radius:14px;box-shadow:0 6px 16px rgba(6,78,59,0.22);">
                নতুন পাসওয়ার্ড সেট করুন &rarr;
              </a>
            </div>
            <p style="margin:0;color:#94A3B8;font-size:12px;">
              আপনি এই অনুরোধ না করে থাকলে ইমেইলটি উপেক্ষা করুন—আপনার অ্যাকাউন্ট সম্পূর্ণ নিরাপদ আছে।
            </p>
          </td>
        </tr>
      </table>
    </td></tr>
  </table>
</body>
</html>`;

  if (apiKey) {
    const res = await fetch("https://api.resend.com/emails", {
      method: "POST",
      headers: { Authorization: `Bearer ${apiKey}`, "Content-Type": "application/json" },
      body: JSON.stringify({
        from: fromEmail,
        to: [to],
        subject: "কুরআনএআই — আপনার পাসওয়ার্ড রিসেট লিংক",
        text: `Reset your QuranAI password (valid for 15 minutes): ${resetLink}`,
        html,
      }),
    });
    if (res.ok) return { deliveredVia: "RESEND" };
  }

  console.log(`\n========================================`);
  console.log(`🔐 [PASSWORD RESET LINK] To: ${to}`);
  console.log(`🔗 Link: ${resetLink}`);
  console.log(`========================================\n`);
  return { deliveredVia: "DEV_CONSOLE" };
}