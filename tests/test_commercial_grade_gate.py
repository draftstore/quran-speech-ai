import unittest
from src.hybrid_asr_engine import CommercialHybridEvaluator
from src.recitation_evaluator import RecitationEvaluator, normalize_arabic


class TestCommercialGradeGate(unittest.TestCase):
    def setUp(self) -> None:
        self.ev = RecitationEvaluator()

    def test_uthmani_imlai_commercial_parity(self) -> None:
        """All verified Uthmani-to-Imlai orthographic rules must remain locked."""
        pairs = [
            ("\u0630\u064e\u0670\u0644\u0650\u0643\u064e", "\u0630\u0644\u0643"),  # ذلك
            (
                "\u0671\u0644\u0652\u062d\u064e\u064a\u064e\u0648\u0670\u0629\u064e",
                "\u0627\u0644\u062d\u064a\u0627\u0629",
            ),  # الحياة
            (
                "\u0645\u064e\u0640\u064e\u0654\u0627\u0628\u064b\u0627",
                "\u0645\u0622\u0628\u0627",
            ),  # مآبا
            (
                "\u0648\u064e\u0671\u0644\u0651\u064e\u064a\u0652\u0644\u0650",
                "\u0648\u0627\u0644\u0644\u064a\u0644",
            ),  # والليل
            (
                "\u0623\u064f\u0648\u06df\u0644\u064e\u0670\u0653\u0626\u0650\u0643\u064e",
                "\u0623\u0648\u0644\u0626\u0643",
            ),  # أولئك
            (
                "\u0628\u0650\u0645\u064f\u0635\u064e\u064a\u0652\u0637\u0650\u0631\u064d",
                "\u0628\u0645\u0633\u064a\u0637\u0631",
            ),  # بمسيطر
            (
                "\u0648\u064e\u062c\u0650\u0627\u06df\u0649\u0653\u0621\u064e",
                "\u0648\u062c\u064a\u0621",
            ),  # وجيء
        ]
        for uthmani, imlai in pairs:
            with self.subTest(uthmani=uthmani):
                self.assertEqual(normalize_arabic(uthmani), normalize_arabic(imlai))

    def test_zero_false_pass_on_genuine_makhraj_error(self) -> None:
        """Genuine user mistakes (e.g., ق -> ك) MUST ALWAYS FAIL."""
        rule = {
            "ayah": 31,
            "uthmani": "\u0625\u0650\u0646\u0651\u064e \u0644\u0650\u0644\u0652\u0645\u064f\u062a\u0651\u064e\u0642\u0650\u064a\u0646\u064e \u0645\u064e\u0641\u064e\u0627\u0632\u064b\u0627",
            "min_duration_sec": 1.0,
        }
        wrong_gate = {
            "route": "ARABIC_RECITATION",
            "arabic_text": "\u0625\u0646 \u0644\u0644\u0645\u062a\u0643\u064a\u0646 \u0645\u0641\u0627\u0632\u0627",  # للمتكين (WRONG)
        }
        res = self.ev.evaluate(wrong_gate, 2.0, False, rule, [rule])
        self.assertFalse(res.passed)

    def test_hybrid_cascade_recovers_tier1_asr_slip(self) -> None:
        """If Tier-1 ASR mishears ق as ك, Tier-2 Quran fallback recovers the true recitation."""
        rule = {
            "ayah": 31,
            "uthmani": "\u0625\u0650\u0646\u0651\u064e \u0644\u0650\u0644\u0652\u0645\u064f\u062a\u0651\u064e\u0642\u0650\u064a\u0646\u064e \u0645\u064e\u0641\u064e\u0627\u0632\u064b\u0627",
            "min_duration_sec": 1.0,
        }
        tier1_slip = {
            "route": "ARABIC_RECITATION",
            "arabic_text": "\u0625\u0646 \u0644\u0644\u0645\u062a\u0643\u064a\u0646 \u0645\u0641\u0627\u0632\u0627",
        }
        hybrid = CommercialHybridEvaluator(
            fallback_transcriber=lambda audio, sr: (
                "\u0625\u0646 \u0644\u0644\u0645\u062a\u0642\u064a\u0646 \u0645\u0641\u0627\u0632\u0627"
            )
        )
        out = hybrid.evaluate_with_cascade(
            tier1_gate_res=tier1_slip,
            speech_span_sec=2.0,
            has_long_pause=False,
            rule=rule,
            all_rules=[rule],
            audio_16k=[0.0] * 16000,
        )
        self.assertTrue(out.result.passed)
        self.assertEqual(out.engine_used, "tarteel_tier2_fallback")


if __name__ == "__main__":
    unittest.main()
