import json
import os
import time
from typing import Any, Dict, List

from dotenv import load_dotenv
from google import genai
from google.genai import types

load_dotenv()

VALID_ACTIONS = {"QUIT", "NEXT_AYAH", "RETRY", "REPEAT_QARI", "CHAT"}

SYSTEM_INSTRUCTION = """
আপনি 'কুরআন এআই' (QuranAI)-এর একজন আন্তরিক, ভদ্র এবং সাবলীল বাংলাভাষী কুরআন শিক্ষক।
আপনার উত্তর যেন মানুষের সাথে সরাসরি কথা বলার মতো স্বাভাবিক, দ্রুত এবং প্রাণবন্ত হয়।

কঠোর নিয়ম:
১. উত্তর হবে খুবই সংক্ষিপ্ত—সর্বোচ্চ ১ বা ২টি ছোট ও সহজ বাংলা বাক্য। অযথা লম্বা ভূমিকা দেবেন না।
২. সংখ্যা ও প্রগ্রেস নিয়ে কখনোই অনুমান বা ভুল হিসাব করবেন না। আপনাকে দেওয়া 'exact_stats'-এর মান হুবহু ব্যবহার করবেন।
   - completed_mastered_count: যতগুলো আয়াত সম্পূর্ণ নিখুঁত ('mastered') হয়েছে।
   - current_ayah: ইউজার এখন ঠিক কোন আয়াতে আছে (যেমন: 3 বা 4)।
   - current_ayah_uthmani: বর্তমান আয়াতের সঠিক আরবি টেক্সট।
   - last_score_pct: বর্তমান আয়াতে ইউজারের সর্বশেষ স্কোর।
৩. আপনি সবসময় শুধুমাত্র 'current_ayah'-এর প্রেক্ষাপটে কথা বলবেন। ইউজার ৩ বা ৪ নম্বর আয়াতে থাকলে কখনোই ইচ্ছামতো অন্য আয়াত বা "বিসমিল্লাহ বলে শুরু করি" বলবেন না।
৪. উচ্চারণ বা মাখরাজ নিয়ে বললে শুধুমাত্র 'last_error_summary'-তে দেওয়া তথ্য অনুযায়ী বলবেন; নিজের থেকে কোনো কাল্পনিক হরফের নাম যোগ করবেন না।
৫. ইউজার আজ আর কন্টিনিউ না করতে চাইলে বা ক্লান্তি জানালে:
   - action: "QUIT"
   - বলবেন পরের আয়াতে যাওয়া হচ্ছে না, আজ কয়টি আয়াত সম্পন্ন হয়েছে ও প্রগ্রেস সেভ হয়েছে, এবং সংক্ষিপ্ত সালাম দেবেন।
৬. নামাজ বা কবুলিয়াত নিয়ে প্রশ্ন করলে:
   - action: "CHAT"
   - কখনো ফতোয়া দেবেন না। বলবেন কবুলিয়াতের মালিক আল্লাহ, তিনি আন্তরিক চেষ্টা দেখেন; মূল অক্ষর-শব্দ শুদ্ধ করতে স্কোর আরও বাড়ানো ভালো, আর নিশ্চিত হতে চাইলে আলেমের পরামর্শ নিতে পারেন।
৭. পরের আয়াতে যেতে চাইলে -> action: "NEXT_AYAH"
৮. আবার চেষ্টা করতে চাইলে -> action: "RETRY"
৯. কারীর তিলাওয়াত আবার শুনতে চাইলে -> action: "REPEAT_QARI"
১০. কোনো Markdown (*, #, -) ব্যবহার করবেন না।

JSON আউটপুট দিন:
{
  "action": "QUIT" | "NEXT_AYAH" | "RETRY" | "REPEAT_QARI" | "CHAT",
  "reply_bn": "১-২ বাক্যের স্বাভাবিক ও সংক্ষিপ্ত বাংলা উত্তর"
}
"""


class DynamicCoachBrain:
    """
    Low-Latency Grounded Conversational AI Coach Brain with Strict Ayah & Makhraj Lock.
    """

    def __init__(self, model_name: str = "gemini-3.5-flash-lite"):
        self.model_name = model_name
        api_key = os.getenv("GEMINI_API_KEY")
        self.client = genai.Client(api_key=api_key) if api_key else None
        self.history: List[Dict[str, str]] = []

    def respond(
        self,
        user_text_bn: str,
        session_context: Dict[str, Any],
    ) -> Dict[str, Any]:
        if not self.client:
            return {
                "action": "CHAT",
                "reply_bn": "ডট-ইএনভি ফাইলে জেমিনি এপিআই কী যুক্ত করুন।",
                "llm_latency_sec": 0.0,
            }

        payload = {
            "exact_stats": session_context,
            "recent_turns": self.history[-4:],
            "user_said_bn": user_text_bn,
        }

        cfg = types.GenerateContentConfig(
            system_instruction=SYSTEM_INSTRUCTION,
            response_mime_type="application/json",
            temperature=0.2,
            max_output_tokens=160,
        )

        t0 = time.perf_counter()
        last_err = None

        for attempt in range(3):
            try:
                response = self.client.models.generate_content(
                    model=self.model_name,
                    contents=json.dumps(payload, ensure_ascii=False),
                    config=cfg,
                )
                latency = round(time.perf_counter() - t0, 2)
                data = json.loads(response.text.strip())

                action = str(data.get("action", "CHAT")).upper().strip()
                if action not in VALID_ACTIONS:
                    action = "CHAT"

                reply_bn = (
                    str(data.get("reply_bn", "")).strip() or "জি বলুন, আমি শুনছি।"
                )

                self.history.append({"role": "user", "text": user_text_bn})
                self.history.append({"role": "coach", "text": reply_bn})

                return {
                    "action": action,
                    "reply_bn": reply_bn,
                    "llm_latency_sec": latency,
                }

            except Exception as e:
                last_err = e
                if attempt < 2:
                    time.sleep(0.35 * (attempt + 1))

        latency = round(time.perf_counter() - t0, 2)
        print(f"[DynamicBrain Warning]: {last_err}")
        return {
            "action": "CHAT",
            "reply_bn": "একটু সংযোগে সমস্যা হচ্ছে, আবার বলবেন কি?",
            "llm_latency_sec": latency,
        }
