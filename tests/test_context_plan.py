"""Offline CLI tests with synthetic inputs. Never invoke OpenClaw or a network."""
import json
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
TOOL = ROOT / "tools" / "context_plan.py"
SAMPLE = ROOT / "examples" / "catalog-before.json"
EXPECTED = ROOT / "examples" / "observed-after.json"
PILOT = "gpt-6.3-astra"


class ContextPlanTest(unittest.TestCase):
    def setUp(self):
        self.temp = tempfile.TemporaryDirectory()
        self.addCleanup(self.temp.cleanup)
        self.folder = Path(self.temp.name)
        self.data = json.loads(SAMPLE.read_text(encoding="utf-8"))
        self.rows = self.data["models"]

    def dump(self, name, obj):
        path = self.folder / name
        path.write_text(json.dumps(obj), encoding="utf-8")
        return str(path)

    def cli(self, *args, expected=0):
        r = subprocess.run([sys.executable, str(TOOL), *args], capture_output=True,
                           encoding="utf-8", cwd=self.folder, check=False)
        self.assertEqual(r.returncode, expected, r.stderr)
        return r

    def make(self, *scope, current=None, expected=0):
        base = ["--no-entries"] if current is None else ["--current", self.dump("base.json", current)]
        catalog = self.dump("catalog.json", self.data)
        return self.cli("plan", "--catalog", catalog, *base, *scope, expected=expected)

    def test_pilot_then_remaining_eight(self):
        one = json.loads(self.make("--model", PILOT).stdout)
        self.assertEqual(len(one), 1)
        self.rows[0]["contextTokens"] = one[0]["contextTokens"]
        remaining = json.loads(self.make("--all-available", current=one).stdout)
        self.assertEqual(len(remaining), 8)
        self.assertEqual(one + remaining, json.loads(EXPECTED.read_text(encoding="utf-8")))

    def test_existing_row_never_exports_other_fields(self):
        old = [{"id": PILOT, "name": "InternalAlias", "maxTokens": 1000,
                "params": {"note": "PRIVATE_MARKER"}, "contextTokens": 272000}]
        r = self.make("--model", PILOT, current=old)
        self.assertEqual(json.loads(r.stdout), [{"id": PILOT, "contextTokens": 1050000}])
        self.assertNotIn("PRIVATE_MARKER", r.stdout + r.stderr)

    def test_other_provider_unavailable_missing_and_invalid_metadata(self):
        self.rows[0]["key"] = "other/" + PILOT
        self.rows[1]["available"] = False
        del self.rows[2]["available"]
        del self.rows[3]["contextTokens"]
        self.rows[4]["contextWindow"] = True
        self.rows[5]["contextTokens"] = 3000000
        self.rows[6]["contextWindow"] = 500000
        del self.rows[7]["name"]
        self.rows[8]["key"] = "openai/image-example"
        r = json.loads(self.make("--all-available").stdout)
        self.assertEqual([(row["id"], row["contextTokens"]) for row in r], [("gpt-6.1-terra", 500000)])

    def test_no_changes_means_no_json(self):
        self.rows[0]["contextTokens"] = 1050000
        self.assertEqual(self.make("--model", PILOT, expected=3).stdout, "")

    def test_duplicate_catalog_and_existing_rejected(self):
        self.make("--all-available", current=[{"id": PILOT}] * 2, expected=2)
        self.rows[1]["key"] = self.rows[0]["key"]
        self.make("--all-available", expected=2)

    def test_conflict_is_not_silently_overwritten(self):
        self.make("--model", PILOT, current=[{"id": PILOT, "contextTokens": 64000}], expected=3)
        self.make("--model", PILOT, current=[{"id": PILOT, "contextWindow": 512000}], expected=3)

    def test_bad_source_or_missing_explicit_scope(self):
        self.make("--model", "gpt-no-such-model", expected=2)
        self.make("--all-available", current={"models": []}, expected=2)
        self.cli("plan", "--catalog", str(SAMPLE), "--all-available", expected=2)
        self.cli("plan", "--catalog", str(SAMPLE), "--no-entries", expected=2)
        self.data["count"] = 20
        self.make("--all-available", expected=2)

    def test_verify_catches_stale_rows_and_unavailable_models(self):
        proposal = self.dump("plan.json", json.loads(self.make("--model", PILOT).stdout))
        def check(expected):
            return self.cli("verify", "--catalog", self.dump("new.json", self.data),
                            "--plan", proposal, expected=expected)
        check(1)
        self.rows[0]["contextTokens"] = 1050000
        self.assertIn("1/1", check(0).stdout)
        self.rows[0]["available"] = False
        check(1)

    def test_empty_or_wrong_patch_rejected(self):
        for item in ([], [{"id": PILOT, "contextTokens": 1000, "maxTokens": 10}]):
            self.cli("verify", "--catalog", str(SAMPLE), "--plan", self.dump("p.json", item),
                     expected=2)


if __name__ == "__main__":
    unittest.main()
