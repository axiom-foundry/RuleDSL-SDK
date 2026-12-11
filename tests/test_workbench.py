"""Exercise the installed Workbench with real widgets, bytecode and input files."""
import json
import os
from pathlib import Path
import tempfile
import unittest

from ruledsl import RuleDSL, workbench


class ReplayTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.engine = RuleDSL(os.environ["RULEDSL_DLL"])
        cls.app = workbench.Workbench(cls.engine, "Test")
        cls.app.withdraw()

    @classmethod
    def tearDownClass(cls):
        cls.app.destroy()
        cls.engine.close()

    def setUp(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.path = Path(tmp.name) / "inputs.json"
        self.app.load_scenario(next(iter(workbench.SCENARIOS)))
        self.app.now_var.set("")

    def load(self, rules):
        self.code = self.engine.compile(rules)
        self.path.write_bytes(self.code.data)
        self.app.open_replay(str(self.path))

    def cases(self, rows, lines=False):
        text = "\n".join(map(json.dumps, rows)) if lines else json.dumps(rows)
        self.path.write_text(text, encoding="utf-8")
        self.app.open_cases(str(self.path))
        handles = self.app.cases_tree.get_children()
        self.assertEqual(len(handles), len(rows))
        return handles

    def inspect(self, row):
        self.app.cases_tree.selection_set(row)
        self.app._case_selected(None)
        return self.result()

    def result(self):
        return self.app.result_text.get("1.0", "end-1c").splitlines()

    def single(self, text):
        self.path.write_text(text, encoding="utf-8")
        self.app.load_inputs(str(self.path))
        self.app.run_once()
        return self.result()

    def test_json_and_details_replay_original_text(self):
        self.load('rule listed { when city in ["İzmir", "München", "香港"]; '
                  'then record = note, review; } rule rest { when true; then allow; }')
        for city in ("İzmir", "München", "香港", "London"):
            fields = {"city": city, "note": 'A "B"\\C\nα\t✅\u2028x'}
            expected = self.engine.evaluate(self.code, fields)
            digest = "decision hash: " + workbench.decision_hash(expected)
            for payload in (fields, {"fields": fields}):
                self.assertIn(digest, self.single(json.dumps(payload)))
                self.assertEqual(self.app._gather()[1], fields)
                row, = self.cases([payload])
                self.assertIn(digest, self.inspect(row))
                self.assertEqual(self.app._gather()[1], fields)

    def test_raw_unicode_separators_inside_jsonl_strings(self):
        self.load('rule listed { when city == "東京"; then review; } '
                  'rule rest { when true; then allow; }')
        rows = [{"city": city} for city in ("İzmir\u2028", "Z\u0085ürich", "a\u2029b", "東京")]
        self.path.write_bytes(("\r\n".join(json.dumps(row, ensure_ascii=False)
                                           for row in rows) + "\r\n").encode("utf-8"))
        self.app.open_cases(str(self.path))
        handles = self.app.cases_tree.get_children()
        self.assertEqual(len(handles), len(rows))
        for handle, fields in zip(handles, rows):
            self.assertEqual(self.inspect(handle)[0], self.engine.evaluate(self.code, fields).action)
            self.assertEqual(self.app._gather()[1], fields)
            raw = "city = " + json.dumps(fields["city"], ensure_ascii=False)
            self.assertEqual(workbench.parse_inputs(raw), fields)

    def test_implicit_clock_is_frozen_including_omission(self):
        self.load("rule late { when now_utc_ms > 1000; then review; } "
                  "rule rest { when true; then allow; }")
        self.app.now_var.set("1970-01-01T00:00:01Z")
        first, second, zero = self.cases([{"now_utc_ms": 1010}, {}, {"now_utc_ms": 0}], True)
        for row, expected in ((second, "ALLOW"), (first, "REVIEW"), (second, "ALLOW"), (zero, "ALLOW")):
            self.assertEqual(self.inspect(row)[0], expected)
        self.assertEqual(self.app._gather()[2], 0)
        self.app.now_var.set("")
        first, second = self.cases([{"now_utc_ms": 1010}, {}])
        self.assertEqual(self.inspect(first)[0], "REVIEW")
        self.assertTrue(self.inspect(second)[0].startswith("AX_ERR_"))
        self.assertEqual(self.app.now_var.get(), "")

    def test_switching_policy_invalidates_cases(self):
        a = "rule first { when true; then review; }"
        b = "rule second { when true; then allow; }"
        self.load(a)
        self.cases([{}])
        self.path.write_text(b, encoding="utf-8")
        self.app.open_rules(str(self.path))
        self.assertFalse(self.app.cases_tree.get_children())
        row, = self.cases([{}])
        self.app.cases_tree.selection_set(row)
        self.app.rules_text.delete("1.0", "end")
        self.app.rules_text.insert("1.0", a)
        self.app._case_selected(None)
        self.assertFalse(self.app.cases_tree.get_children())
        self.cases([{}])
        self.load(b)
        self.assertFalse(self.app.cases_tree.get_children())
        self.cases([{}])
        self.app.exit_replay()
        self.assertFalse(self.app.cases_tree.get_children())

    def test_no_match_is_not_a_review(self):
        self.load("rule check { when amount > 1000; then review; }")
        a, b = self.cases([{"amount": 100}, {"amount": 1100}])
        self.assertIn("1 REVIEW", self.app.cases_summary.get())
        self.assertIn("1 NO MATCH", self.app.cases_summary.get())
        self.assertEqual(self.app.cases_tree.item(a, "values")[2], "NO MATCH")
        self.assertEqual(self.inspect(a)[0], "NO MATCH")
        self.assertEqual(self.inspect(b)[0], "REVIEW")

    def test_limit_keeps_minor_units(self):
        for amount in ("12345.67", "10000000", "10000000.01"):
            self.load("rule cap { when true; then limit " + amount + " USD per 1 d; }")
            self.assertIn("limit        : " + amount + " USD per 1 D",
                          self.single('{"now_utc_ms": 1000}'))

    def test_bad_inputs_never_become_decisions(self):
        self.load("rule accepted { when true; then allow; }")
        invalid = [{"fields": {}, "now_utc_ms": x}
                   for x in (True, "1000", None, 1000.25, 1000.75, -1, 2**53 + 1)]
        invalid.extend([{"fields": {"now_utc_ms": 1001}, "now_utc_ms": 1000},
                        {"amount": 2**53 + 1}, {"amount": -(2**53 + 1)}])
        for obj in invalid:
            with self.subTest(obj=obj):
                self.assertNotEqual(self.single(json.dumps(obj))[0], "ALLOW")
        self.app.now_var.set("")
        rows = self.cases(invalid + [{"amount": 2**53 - 1}])
        for row in rows[:-1]:
            self.assertEqual(self.app.cases_tree.item(row, "values")[2], "ERROR")
            self.assertNotEqual(self.inspect(row)[0], "ALLOW")
            self.app.run_many()
            self.assertEqual(self.app.stability_var.get(), "")
        self.assertEqual(self.inspect(rows[-1])[0], "ALLOW")

    def test_duplicate_fields_in_editor_json_and_cases(self):
        self.load("rule accepted { when true; then allow; }")
        for x, y in ((900, 1200), (1200, 900)):
            with self.assertRaises(ValueError):
                workbench.parse_inputs("amount = %d\n amount = %d" % (x, y))
            obj = '{"fields":{"amount":%d,"amount":%d}}' % (x, y)
            self.assertNotEqual(self.single(obj)[0], "ALLOW")
            for text in ("[" + obj + "]", "{}\n" + obj):
                self.path.write_text(text, encoding="utf-8")
                self.app.open_cases(str(self.path))
                self.assertFalse(self.app.cases_tree.get_children())
                self.assertIn("duplicate", " ".join(self.result()).lower())


if __name__ == "__main__":
    unittest.main()
