from copy import deepcopy
import json
from pathlib import Path
import subprocess
import sys
import tempfile
import unittest

from guide_route import route

HERE = Path(__file__).resolve().parent
DEMO = json.loads((HERE/"demo.json").read_text(encoding="utf-8"))


class RouterTest(unittest.TestCase):
    def setUp(self):
        self.case = deepcopy(DEMO)

    def test_numeric_range_and_legacy_baseline(self):
        baseline = next(row["id"] for row in self.case["guides"]
                        if row["symptom"] == self.case["query"]["symptom"])
        self.assertEqual(baseline, "legacy-preview")
        self.assertEqual(route(self.case), {"version":1,"status":"MATCH","missing_evidence":[],"guide_id":"current-preview"})
        self.case["query"]["runtime_version"] = "2.3.999"
        self.assertEqual(route(self.case)["guide_id"], "legacy-preview")
        self.case["query"]["runtime_version"] = "2.5.0"
        self.assertEqual(route(self.case)["status"], "NO_MATCH")

    def test_numeric_version_does_not_sort_lexically(self):
        self.case["guides"] = [dict(self.case["guides"][1],min_version="2.9.0",max_version="2.11.0")]
        self.case["query"]["runtime_version"] = "2.10.0"
        self.assertEqual(route(self.case)["status"],"MATCH")

    def test_missing_runtime_never_guessed_even_one_candidate(self):
        self.case["guides"] = [self.case["guides"][1]]
        del self.case["query"]["runtime_version"]
        self.assertEqual(route(self.case),{"version":1,"status":"NEEDS_EVIDENCE","missing_evidence":["runtime_version"]})
        self.case["query"]["evidence"].append("runtime_version")
        with self.assertRaisesRegex(ValueError,"typed version"):
            route(self.case)

    def test_requires_only_codes_at_exact_version(self):
        self.case["query"]["evidence"] = []
        r = route(self.case)
        self.assertEqual(r,{"version":1,"status":"NEEDS_EVIDENCE","missing_evidence":["component_flags","reference_change"]})
        self.case["query"]["evidence"] = ["component_flags"]
        self.assertEqual(route(self.case)["missing_evidence"],["reference_change"])

    def test_public_invariants_all_paths(self):
        missing = deepcopy(self.case["query"])
        del missing["runtime_version"]
        for query in [self.case["query"],missing,dict(self.case["query"],runtime_version="3.0.0"),
                      dict(self.case["query"],evidence=[]),dict(self.case["query"],symptom="unknown")]:
            with self.subTest(query=query):
                empty = route(dict(self.case,query=query,guides=self.case["guides"][:-1]))
                sample = route(dict(self.case,query=query))
                malformed_hidden = route(dict(self.case,query=query,guides=self.case["guides"]+[{"audience":"staff","wrong":"private"}]))
                self.assertEqual(empty,sample)
                self.assertEqual(empty,malformed_hidden)
                self.assertNotIn("internal-preview-appendix",json.dumps(sample))

    def test_staff_only_result_does_not_differentiate_public(self):
        staff = self.case["guides"][-1:]
        self.assertEqual(route(dict(self.case,guides=staff)), route(dict(self.case,guides=[])))
        self.case["query"]["audience"] = "staff"
        self.assertEqual(route(dict(self.case,guides=staff))["guide_id"],"internal-preview-appendix")

    def test_overlap_even_if_only_one_row_has_evidence(self):
        self.case["guides"][1]["requires"] = []
        self.case["guides"] += [dict(self.case["guides"][1],id="overlap",requires=["component_flags"])]
        self.case["query"]["evidence"] = []
        self.assertEqual(route(self.case),{"version":1,"status":"AMBIGUOUS","missing_evidence":[]})
        self.case["guides"].reverse()
        self.assertEqual(route(self.case)["status"],"AMBIGUOUS")

    def test_bad_runtime_models_and_codes(self):
        for field,value in [("runtime_version","2.04.0"),("runtime_version","2.4.0-beta"),
                            ("runtime_version",None),("audience","*"),("model","../bad"),
                            ("evidence",["component_flags"]*2),("evidence",["raw_log"])]:
            with self.subTest(field=field,value=value),self.assertRaises(ValueError):
                route(dict(self.case,query=dict(self.case["query"],**{field:value})))

    def test_unknown_false_or_invalid_guide_blocks_visible(self):
        for attrs in [dict(audience="unknown"),dict(min_version="3.0.0"),dict(id="legacy-preview"),
                      dict(unexpected="anything")]:
            change = dict(self.case["guides"][1],**attrs)
            with self.subTest(attrs=attrs),self.assertRaises(ValueError):
                route(dict(self.case,guides=[self.case["guides"][0],change]))

    def test_cli_and_private_projection_byte_invariance(self):
        cmd = [sys.executable,str(HERE/"guide_route.py")]
        good = subprocess.run(cmd+[str(HERE/"demo.json")],capture_output=True,check=True)
        self.assertEqual(json.loads(good.stdout),route(DEMO))
        with tempfile.TemporaryDirectory() as work:
            file = Path(work)/"other.json"
            self.case["guides"].pop()
            file.write_text(json.dumps(self.case),encoding="utf-8")
            less = subprocess.run(cmd+[str(file)],capture_output=True,check=True)
            self.assertEqual(less.stdout,good.stdout)
            self.case["query"]["evidence"] = []
            file.write_text(json.dumps(self.case),encoding="utf-8")
            missing = subprocess.run(cmd+[str(file)],capture_output=True)
            self.assertEqual(missing.returncode,1)
            self.assertEqual(json.loads(missing.stdout)["status"],"NEEDS_EVIDENCE")
            file.write_text('{"version":1,"version":2}',encoding="utf-8")
            bad = subprocess.run(cmd+[str(file)],capture_output=True)
            self.assertEqual(bad.returncode,2)
            self.assertEqual(bad.stdout,b"")


if __name__ == "__main__":
    unittest.main()
