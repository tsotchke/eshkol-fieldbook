import importlib.util
import unittest
from pathlib import Path
from unittest.mock import patch


PATH = Path(__file__).parents[1] / "runner.py"
SPEC = importlib.util.spec_from_file_location("runner", PATH)
runner = importlib.util.module_from_spec(SPEC)
SPEC.loader.exec_module(runner)


class RunnerTests(unittest.TestCase):
    def setUp(self):
        self.motion_rows = [(float(i), float(i * i)) for i in range(5)]
        self.link_rows = [(10, 20), (30, 40)]

    @patch.object(runner, "_run", return_value={"schema": "eshkol.motion/1", "status": "ok"})
    def test_motion_serializes_headerless_rows(self, invoke):
        result = runner.motion(self.motion_rows, 1)
        self.assertEqual(result["status"], "ok")
        self.assertEqual(invoke.call_args.args[0], "motion")
        self.assertEqual(invoke.call_args.args[1][:2], ["5", "1"])

    @patch.object(runner, "_run", return_value={"schema": "eshkol.linkage/1", "status": "ok"})
    def test_linkage_serializes_rows(self, invoke):
        self.assertEqual(runner.linkage(self.link_rows, 100, 70)["status"], "ok")
        self.assertEqual(invoke.call_args.args[1][:4], ["2", "100", "70", "0"])

    def test_validation(self):
        with self.assertRaises(runner.InputError): runner.motion(self.motion_rows[:4])
        with self.assertRaises(runner.InputError): runner.motion([(0, 1), (0, 2), (1, 3), (2, 4), (3, 5)])
        with self.assertRaises(runner.InputError): runner.motion(self.motion_rows, 2.5)
        with self.assertRaises(runner.InputError): runner.linkage(self.link_rows, 100, 70, 70)
        with self.assertRaises(runner.InputError): runner.linkage([(0, 20)], 0, 70)

    @patch.object(runner, "_run", return_value={})
    def test_origin_signed_and_small(self, invoke):
        runner.linkage([(0, -20), (0.000001, 0)], 100, 70)
        self.assertEqual(invoke.call_args.args[1][4:], ["0", "-20", "0.000001", "0"])


if __name__ == "__main__": unittest.main()
