"""Small atomic rollback test for the 06D-A canonical publication guard."""
import argparse
import json
import pickle
import tempfile
import unittest
from pathlib import Path
from types import SimpleNamespace

import numpy as np

from scripts.publish_06da_pickle import digest, run


class PublicationRollbackTest(unittest.TestCase):
    def test_bad_reopened_schema_restores_original_bytes(self):
        with tempfile.TemporaryDirectory() as directory:
            root = Path(directory)
            stage, destination = root / "stage", root / "pklfiles"
            stage.mkdir()
            destination.mkdir()
            candidate = stage / "ABBY_fake.pkl"
            canonical = destination / candidate.name
            backup = root / "ABBY_original_metadata_only.pkl"
            variables = [f"FIELD_{i}" for i in range(37)]
            baseline = SimpleNamespace(casename="ABBY_fake", output={},
                                       postproc_vars=variables,
                                       output_member_ids=["g00001"],
                                       output_sample_rows=[1])
            broken = SimpleNamespace(casename="ABBY_fake",
                                     output={"taxis": np.asarray([2018.0])},
                                     postproc_vars=variables,
                                     output_member_ids=["g00001"],
                                     output_sample_rows=[1])
            original_bytes = pickle.dumps(baseline, protocol=4)
            backup.write_bytes(original_bytes)
            canonical.write_bytes(original_bytes)
            candidate.write_bytes(pickle.dumps(broken, protocol=4))
            baseline_hash = digest(backup)
            candidate_hash = digest(candidate)
            validation = root / "validation.json"
            validation.write_text(json.dumps({
                "case": "ABBY_fake", "candidate": str(candidate),
                "candidate_sha256": candidate_hash,
                "baseline_sha256": baseline_hash,
                "members": 1024, "hours": 61320, "variable_count": 37,
                "compared_values": 2323292160,
                "time_mode": "legacy-ppe2-shifted",
                "variables": {name: {"exact_mismatches": 0} for name in variables},
            }))
            smoke = root / "smoke.json"
            smoke.write_text(json.dumps({
                "site": "ABBY", "candidate": str(candidate),
                "candidate_sha256": candidate_hash,
                "source_time_mode": "legacy-ppe2-shifted",
                "adapter_result": {"member_count": 1024, "hour_count": 61320,
                                   "model_window": [720, 61320]},
                "targets": {"GPP": {"exact_mismatches": 0},
                            "SR": {"exact_mismatches": 0}},
            }))
            report = root / "publication.json"
            args = argparse.Namespace(site="ABBY", candidate=str(candidate),
                                      candidate_sha256=candidate_hash,
                                      backup=str(backup),
                                      preimage_sha256=baseline_hash,
                                      canonical=str(canonical),
                                      validation=str(validation), smoke=str(smoke),
                                      report=str(report), check_only=True)
            preflight = run(args)
            self.assertEqual(preflight["candidate_sha256"], candidate_hash)
            self.assertEqual(canonical.read_bytes(), original_bytes)
            self.assertFalse(report.exists())
            args.check_only = False
            with self.assertRaisesRegex(ValueError, "promoted pickle schema"):
                run(args)
            self.assertEqual(canonical.read_bytes(), original_bytes)
            self.assertEqual(backup.read_bytes(), original_bytes)
            self.assertEqual(digest(candidate), candidate_hash)
            self.assertFalse(report.exists())
            self.assertEqual(list(destination.iterdir()), [canonical])


if __name__ == "__main__":
    unittest.main()
