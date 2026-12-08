"""Pruebas de la CLI y de los órganos recuperados."""
import contextlib
import io
import json
import os
import unittest

from micelio.cli import main
from tests.helpers import fresh_repo


class TestCLI(unittest.TestCase):
    def _run(self, argv):
        buffer = io.StringIO()
        with contextlib.redirect_stdout(buffer):
            code = main(argv)
        return code, buffer.getvalue()

    def test_verify_y_status(self):
        repo = fresh_repo("cli-verify-")
        code, _ = self._run(["run", "--repo", repo, "--cycles", "2"])
        self.assertEqual(code, 0)
        code, output = self._run(["verify", "--repo", repo])
        self.assertEqual(code, 0, output)
        payload = json.loads(output)
        self.assertTrue(payload["ok"])
        self.assertTrue(all(item["ok"] for item in payload["checks"]))
        code, output = self._run(["status", "--repo", repo])
        self.assertEqual(code, 0)
        status = json.loads(output)
        self.assertEqual(status["engine_version"], "3.0")
        self.assertGreaterEqual(status["cycles"], 2)

    def test_bench_genera_evidencia(self):
        repo = fresh_repo("cli-bench-")
        code, output = self._run(["bench", "--workdir", repo, "--generations", "3"])
        self.assertEqual(code, 0, output)
        verdict = json.loads(output)["verdict"]
        self.assertTrue(verdict["improved"])
        self.assertGreater(verdict["improvement"], 0)
        self.assertTrue(verdict["best_sequence"])
        self.assertGreater(verdict["lineage"]["nodes"], 0)
        self.assertTrue(verdict["economy"]["records"] > 0)

    def test_lineage_y_economia(self):
        repo = fresh_repo("cli-linaje-")
        self._run(["run", "--repo", repo, "--cycles", "2"])
        code, output = self._run(["lineage", "--repo", repo])
        self.assertEqual(code, 0)
        self.assertIn("stats", json.loads(output))
        code, output = self._run(["economy", "--repo", repo])
        self.assertEqual(code, 0)
        self.assertIn("summary", json.loads(output))

    def test_organos_recuperados(self):
        repo = fresh_repo("cli-organos-")
        self._run(["run", "--repo", repo, "--cycles", "1"])
        code, output = self._run(["organism", "--repo", repo])
        self.assertEqual(code, 0, output)
        payload = json.loads(output)
        self.assertIn("senses", payload)
        self.assertGreaterEqual(payload["construction_options"], 0)
        for name in ("senses_report.json", "autocoder_plan.json", "construction_options.json"):
            self.assertTrue(os.path.exists(os.path.join(repo, "output", name)), name)


if __name__ == "__main__":
    unittest.main()
