import unittest
from src.recitation_evaluator import (
    RecitationEvaluator,
    normalize_arabic,
    detect_word_and_harakat_errors,
    compute_recitation_score,
)


class TestRecitationRegression(unittest.TestCase):
    """Commercial-grade local regression gate (runs in <2s, 0 GPU)."""

    def setUp(self):
        self.evaluator = RecitationEvaluator()

    def test_uthmani_imlai_normalization_parity(self):
        cases = [
            # 78:1 - Madd + Hamza
            (
                "\u0639\u064e\u0645\u0651\u064e \u064a\u064e\u062a\u064e\u0633\u064e\u0622\u0621\u064e\u0644\u064f\u0648\u0646\u064e",
                "\u0639\u064e\u0645\u0651\u064e \u064a\u064e\u062a\u064e\u0633\u064e\u0627\u0621\u064e\u0644\u064f\u0648\u0646\u064e",
            ),
            # 78:2 - Alif Wasla + Hamza under Alif
            (
                "\u0639\u064e\u0646\u0650 \u0671\u0644\u0646\u0651\u064e\u0628\u064e\u0625\u0650 \u0671\u0644\u0652\u0639\u064e\u0638\u0650\u064a\u0645\u0650",
                "\u0639\u0646 \u0627\u0644\u0646\u0628\u0623 \u0627\u0644\u0639\u0638\u064a\u0645",
            ),
            # 78:3 - Alif Maqsura vs Ya
            (
                "\u0671\u0644\u0651\u064e\u0630\u0650\u0649 \u0647\u064f\u0645\u0652 \u0641\u0650\u064a\u0647\u0650 \u0645\u064f\u062e\u0652\u062a\u064e\u0644\u0650\u0641\u064f\u0648\u0646\u064e",
                "\u0627\u0644\u0630\u064a \u0647\u0645 \u0641\u064a\u0647 \u0645\u062e\u062a\u0644\u0641\u0648\u0646",
            ),
            # 80:2 - Dagger Alif over Alif Maqsura
            (
                "\u0623\u064e\u0646 \u062c\u064e\u0622\u0621\u064e\u0647\u064f \u0671\u0644\u0652\u0623\u064e\u0639\u0652\u0645\u064e\u0649\u0670",
                "\u0623\u0646 \u062c\u0627\u0621\u0647 \u0627\u0644\u0623\u0639\u0645\u0649",
            ),
        ]
        for exp, pred in cases:
            with self.subTest(exp=exp):
                self.assertEqual(normalize_arabic(exp), normalize_arabic(pred))
                missing, wrong, extra, harakat, order_err = detect_word_and_harakat_errors(exp, pred)
                score = compute_recitation_score(exp, pred, missing, wrong, extra, harakat, order_err)
                self.assertEqual(wrong, [])
                self.assertEqual(score, 100.0)

    def test_evaluator_full_pass_on_valid_recitation(self):
        rule = {
            "ayah": 2,
            "uthmani": "\u0623\u064e\u0646 \u062c\u064e\u0622\u0621\u064e\u0647\u064f \u0671\u0644\u0652\u0623\u064e\u0639\u0652\u0645\u064e\u0649\u0670",
            "min_duration_sec": 1.2,
        }
        gate_res = {
            "route": "ARABIC_RECITATION",
            "arabic_text": "\u0623\u0646 \u062c\u0627\u0621\u0647 \u0627\u0644\u0623\u0639\u0645\u0649",
        }
        res = self.evaluator.evaluate(
            gate_res=gate_res,
            speech_span_sec=2.5,
            has_long_pause=False,
            rule=rule,
            all_rules=[rule],
        )
        self.assertTrue(res.passed)
        self.assertEqual(res.score_pct, 100.0)
        self.assertEqual(res.wrong_words, [])

    def test_evaluator_rejects_noise(self):
        rule = {
            "ayah": 1,
            "uthmani": "\u0639\u064e\u0645\u0651\u064e \u064a\u064e\u062a\u064e\u0633\u064e\u0622\u0621\u064e\u0644\u064f\u0648\u0646\u064e",
            "min_duration_sec": 1.2,
        }
        gate_res = {"route": "LOW_ENERGY_NOISE", "arabic_text": ""}
        res = self.evaluator.evaluate(
            gate_res=gate_res,
            speech_span_sec=0.3,
            has_long_pause=False,
            rule=rule,
            all_rules=[rule],
        )
        self.assertFalse(res.passed)


    def test_anti_cheat_rejects_recitation_errors(self):
        rules = [
            {"ayah": 1, "uthmani": "\u0628\u0650\u0633\u0652\u0645\u0650 \u0627\u0644\u0644\u0651\u064e\u0647\u0650 \u0627\u0644\u0631\u0651\u064e\u062d\u0652\u0645\u064e\u0670\u0646\u0650 \u0627\u0644\u0631\u0651\u064e\u062d\u0650\u064a\u0645\u0650", "min_duration_sec": 1.2},
            {"ayah": 2, "uthmani": "\u0627\u0644\u0652\u062d\u064e\u0645\u0652\u062f\u064f \u0644\u0650\u0644\u0651\u064e\u0647\u0650 \u0631\u064e\u0628\u0651\u0650 \u0627\u0644\u0652\u0639\u064e\u0627\u0644\u064e\u0645\u0650\u064a\u0646\u064e", "min_duration_sec": 1.2},
        ]
        # 1. Wrong word (?????? instead of ??????)
        r1 = self.evaluator.evaluate({"route": "ARABIC_RECITATION", "arabic_text": "\u0628\u0633\u0645 \u0627\u0644\u0644\u0647 \u0627\u0644\u0631\u062d\u0645\u0646 \u0627\u0644\u063a\u0641\u0648\u0631"}, 2.5, False, rules[0], rules)
        self.assertFalse(r1.passed)
        # 2. Missing word (skipped ??????)
        r2 = self.evaluator.evaluate({"route": "ARABIC_RECITATION", "arabic_text": "\u0628\u0633\u0645 \u0627\u0644\u0644\u0647 \u0627\u0644\u0631\u062d\u064a\u0645"}, 2.5, False, rules[0], rules)
        self.assertFalse(r2.passed)
        # 3. Swapped word order
        r3 = self.evaluator.evaluate({"route": "ARABIC_RECITATION", "arabic_text": "\u0628\u0633\u0645 \u0627\u0644\u0644\u0647 \u0627\u0644\u0631\u062d\u064a\u0645 \u0627\u0644\u0631\u062d\u0645\u0646"}, 2.5, False, rules[0], rules)
        self.assertFalse(r3.passed)
        # 4. Wrong ayah recited (recited ayah 2 instead of ayah 1)
        r4 = self.evaluator.evaluate({"route": "ARABIC_RECITATION", "arabic_text": "\u0627\u0644\u062d\u0645\u062f \u0644\u0644\u0647 \u0631\u0628 \u0627\u0644\u0639\u0627\u0644\u0645\u064a\u0646"}, 2.5, False, rules[0], rules)
        self.assertFalse(r4.passed)
        # 5. Non-Quran / random speech
        r5 = self.evaluator.evaluate({"route": "ARABIC_RECITATION", "arabic_text": "\u0627\u0644\u0633\u0644\u0627\u0645 \u0639\u0644\u064a\u0643\u0645 \u0643\u064a\u0641 \u062d\u0627\u0644\u0643"}, 2.5, False, rules[0], rules)
        self.assertFalse(r5.passed)



if __name__ == "__main__":
    unittest.main(verbosity=2)
