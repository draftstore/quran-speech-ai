import tempfile
import unittest
from pathlib import Path

from scripts.run_fatiha_coach import UserProgressTracker, load_fatiha_rules
from src.recitation_evaluator import FailureReason, RecitationEvaluator, strip_diacritics
from src.voice_coach_tts import MALE_VOICE_CHAIN, sanitize_for_bengali_tts


class TestQuranAICoachPipeline(unittest.TestCase):
    @classmethod
    def setUpClass(cls) -> None:
        cls.rules = load_fatiha_rules()
        cls.ayah1 = cls.rules[0]
        cls.ayah3 = cls.rules[2]
        cls.evaluator = RecitationEvaluator()

    def test_perfect_recitation_passes_and_has_no_errors(self) -> None:
        res = self.evaluator.evaluate(
            gate_res={
                "route": "ARABIC_RECITATION",
                "arabic_text": "بِسْمِ اللَّهِ الرَّحْمَٰنِ الرَّحِيمِ",
            },
            speech_span_sec=1.6,
            has_long_pause=False,
            rule=self.ayah1,
            all_rules=self.rules,
            snr_db=25.0,
        )
        self.assertTrue(res.passed)
        self.assertEqual(res.score_pct, 100.0)
        self.assertEqual(res.failure_reasons, [])
        self.assertEqual(res.harakat_issues, [])
        self.assertIn("মাশাআল্লাহ", res.feedback_bn or "")

    def test_waqf_symbol_and_imlai_alrahman_pass_cleanly(self) -> None:
        res = self.evaluator.evaluate(
            gate_res={
                "route": "ARABIC_RECITATION",
                "arabic_text": "الرحمان الرَّحِيم ۚ",
            },
            speech_span_sec=2.5,
            has_long_pause=False,
            rule=self.ayah3,
            all_rules=self.rules,
        )
        self.assertTrue(res.passed)
        self.assertEqual(res.score_pct, 100.0)
        self.assertEqual(res.extra_words, [])
        self.assertEqual(res.harakat_issues, [])

    def test_score_improvement_motivation_feedback(self) -> None:
        res = self.evaluator.evaluate(
            gate_res={
                "route": "ARABIC_RECITATION",
                "arabic_text": "الرَّحْمَٰنِ الرُّحِيمِ",
            },
            speech_span_sec=2.5,
            has_long_pause=False,
            rule=self.ayah3,
            all_rules=self.rules,
            prev_score=50.0,
            attempt_num=2,
        )
        self.assertFalse(res.passed)
        self.assertIn("দারুণ উন্নতি", res.feedback_bn or "")
        self.assertIn("50", res.feedback_bn or "")
        self.assertIn("88", res.feedback_bn or "")

    def test_rushed_recitation_fails_with_explicit_feedback(self) -> None:
        res = self.evaluator.evaluate(
            gate_res={
                "route": "ARABIC_RECITATION",
                "arabic_text": "بِسْمِ اللَّهِ الرَّحْمَٰنِ الرَّحِيمِ",
            },
            speech_span_sec=0.75,
            has_long_pause=False,
            rule=self.ayah1,
            all_rules=self.rules,
        )
        self.assertFalse(res.passed)
        self.assertIn(FailureReason.TOO_FAST, res.failure_reasons)
        self.assertTrue(res.feedback_bn and "দ্রুত" in res.feedback_bn)

    def test_missing_and_wrong_words_all_reported_in_feedback(self) -> None:
        res = self.evaluator.evaluate(
            gate_res={
                "route": "ARABIC_RECITATION",
                "arabic_text": "بِسْمِ اللَّهِ الرَّحْمَٰدِ",
            },
            speech_span_sec=1.9,
            has_long_pause=True,
            rule=self.ayah1,
            all_rules=self.rules,
        )
        self.assertFalse(res.passed)
        self.assertIn(FailureReason.MISSING_WORD, res.failure_reasons)
        self.assertIn(FailureReason.WRONG_WORD, res.failure_reasons)
        self.assertIn(FailureReason.LONG_PAUSE, res.failure_reasons)
        self.assertIn("বাদ দিয়েছেন", res.feedback_bn or "")
        self.assertIn("স্পষ্ট করে পড়ুন", res.feedback_bn or "")
        self.assertIn("এক দমে", res.feedback_bn or "")

    def test_tracker_never_marks_mastered_when_failed(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            tracker = UserProgressTracker("test_user", Path(tmp) / "progress.json")
            out = tracker.record_attempt(1, score_pct=100.0, passed=False)
            self.assertEqual(out["status"], "in_progress")
            out2 = tracker.record_attempt(1, score_pct=100.0, passed=True)
            self.assertEqual(out2["status"], "mastered")

    def test_tts_sanitizer_strips_arabic_and_keeps_bengali(self) -> None:
        raw = "'বিসমি' শব্দটি স্পষ্ট করুন। সঠিক রূপ: بِسْمِ। শেষের টানে 0.7 সেকেন্ড টান দিন।"
        clean = sanitize_for_bengali_tts(raw)
        self.assertNotIn("بِسْمِ", clean)
        self.assertIn("বিসমি", clean)
        self.assertIn("0.7 সেকেন্ড টান দিন", clean)

    def test_male_only_voice_policy_enforced(self) -> None:
        for v in MALE_VOICE_CHAIN:
            self.assertNotIn("Nabanita", v)
            self.assertNotIn("Tanishaa", v)

    def test_ayah7_duplicate_word_no_false_order_error(self) -> None:
        ayah7 = self.rules[6]
        clean_ayah7 = strip_diacritics(ayah7["uthmani"])
        res = self.evaluator.evaluate(
            gate_res={"route": "ARABIC_RECITATION", "arabic_text": clean_ayah7},
            speech_span_sec=10.5,
            has_long_pause=False,
            rule=ayah7,
            all_rules=self.rules,
        )
        self.assertTrue(res.passed)
        self.assertEqual(res.score_pct, 100.0)
        self.assertFalse(res.word_order_error)

        words = clean_ayah7.split()
        words[0] = "\u0633\u0631\u0627\u0637"
        res_one_wrong = self.evaluator.evaluate(
            gate_res={"route": "ARABIC_RECITATION", "arabic_text": " ".join(words)},
            speech_span_sec=10.5,
            has_long_pause=False,
            rule=ayah7,
            all_rules=self.rules,
        )
        self.assertFalse(res_one_wrong.word_order_error)

    def test_stage2_ctc_harakaat_masking_and_makhraj_tip(self) -> None:
        import numpy as np
        from src.pronunciation_aligner import score_from_log_probs

        vocab = {
            "<pad>": 0,
            "|": 1,
            "\u0635": 2,
            "\u0633": 3,
            "\u0631": 4,
            "\u0627": 5,
            "\u0637": 6,
            "\u0652": 7,
        }
        lp = np.full((12, 8), -8.0, dtype=np.float32)
        # Frames strongly favor sukoon (harakaat id=7) + exact base letters -> harakaat MUST be masked out
        seq = [2, 2, 2, 4, 4, 4, 5, 5, 5, 6, 6, 6]
        for t, tid in enumerate(seq):
            lp[t, tid] = -0.05
            lp[t, 7] = -0.01
        rep_ok = score_from_log_probs(lp, "\u0635\u0631\u0627\u0637", vocab, blank_id=0, delim_id=1)
        self.assertTrue(rep_ok.ok)
        self.assertTrue(rep_ok.all_words_passed())

        # Now make initial Saad sound like Seen -> must trigger dynamic Bengali Makhraj tip
        lp_bad = lp.copy()
        for t in range(3):
            lp_bad[t, 2] = -4.0
            lp_bad[t, 3] = -0.05
        rep_bad = score_from_log_probs(
            lp_bad, "\u0635\u0631\u0627\u0637", vocab, blank_id=0, delim_id=1
        )
        self.assertTrue(rep_bad.ok)
        self.assertFalse(rep_bad.all_words_passed())
        self.assertTrue(len(rep_bad.makhraj_tips_bn) >= 1)


if __name__ == "__main__":
    unittest.main()
