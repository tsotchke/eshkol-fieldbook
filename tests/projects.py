#!/usr/bin/env python3
"""Black-box contract checks for the Fieldbook project runner.

The fixture directories are deliberately retained: a failing invocation is
then directly inspectable by the caller.
"""

import csv
import os
import threading
import http.client
import json
import subprocess
import sys
import tempfile
import unittest
from unittest.mock import patch
from pathlib import Path

BUILD_ARG = os.environ.get('FIELDBOOK_TEST_BUILD')


class ProjectCLI(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        if BUILD_ARG is None:
            raise RuntimeError("Pass BUILD to tests/projects.py or set FIELDBOOK_TEST_BUILD.")
        cls.build = Path(BUILD_ARG).resolve()
        cls.cli = cls.build / "native" / "fieldbook.py"
        sample = cls.build / "native" / "examples" / "example.csv"
        with sample.open(newline="") as stream:
            cls.points = list(csv.reader(stream))
        if len(cls.points) != 6:
            raise ValueError("Expected the six-row example fixture")

    def project(self, **changes):
        value = {
            "schema": "fieldbook.project/1",
            "title": "CLI contract",
            "calibration": {
                "points": self.points,
                "index": 2,
                "max_mae": "0.3",
            },
            "comparison": {
                "reference": [["0", "1"], ["1", "1"]],
                "candidate": [["0", "1"], ["1", "1.1"]],
                "atol": "0.1",
                "rtol": "0",
            },
        }
        for section, update in changes.items():
            value[section].update(update)
        return value

    def invoke(self, payload, raw=None):
        work = Path(tempfile.mkdtemp(prefix="fieldbook-project-", dir=self.build))
        path = work / "project.json"
        path.write_text(raw if raw is not None else json.dumps(payload), encoding="utf-8")
        proc = subprocess.run(
            [sys.executable, str(self.cli), "run", str(path)],
            cwd=self.build, text=True, capture_output=True, check=False, timeout=60,
        )
        try:
            result = json.loads(proc.stdout)
        except json.JSONDecodeError as exc:
            self.fail(f"non-JSON Fieldbook output ({proc.returncode}): {exc}: {proc.stdout!r}")
        self.assertEqual(result["schema"], "fieldbook.project-result/1")
        self.assertEqual(result["status"], {0:"pass", 1:"review", 2:"invalid"}[proc.returncode])
        if proc.returncode == 2:
            self.assertFalse({"comparison", "calibration"}.intersection(result))
        return proc.returncode, result

    def test_pass_has_both_named_kernel_results_and_boundary_limits(self):
        code, result = self.invoke(self.project())
        self.assertEqual(code, 0)
        self.assertEqual(result.get("schema"), "fieldbook.project-result/1")
        self.assertEqual(result.get("status"), "pass")
        self.assertIn("calibration", result)
        self.assertIn("comparison", result)
        self.assertIsInstance(result["calibration"], dict)
        self.assertIsInstance(result["comparison"], dict)

    def test_review_from_calibration_and_comparison(self):
        code, result = self.invoke(self.project(calibration={"max_mae": "0.000000001"}))
        self.assertEqual(code, 1)
        self.assertEqual(result.get("status"), "review")
        candidate = [["0", "1"], ["1", "1.100001"]]
        code, result = self.invoke(self.project(comparison={"candidate": candidate}))
        self.assertEqual(code, 1)
        self.assertEqual(result.get("status"), "review")

    def test_mismatched_grid_duplicate_key_and_executable_data_are_invalid(self):
        bad_grid = self.project(comparison={"candidate": [["0", "1"], ["2","1"]]})
        self.assertEqual(self.invoke(bad_grid)[0], 2)
        duplicate_point = self.project(calibration={"points": [self.points[0]] + self.points})
        self.assertEqual(self.invoke(duplicate_point)[0], 2)
        duplicate = '{"title":"extra",' + json.dumps(self.project())[1:]
        self.assertEqual(self.invoke({}, raw=duplicate)[0], 2)
        bad = self.project(comparison={"candidate": [["0","1"], ["1","(display 5)"]]})
        self.assertEqual(self.invoke(bad)[0], 2)
        for value in ("NaN","0.0000000001","inf",True,None,"1e-3","-1"):
            self.assertEqual(self.invoke(self.project(calibration={"max_mae":value}))[0],2)
        for value in (0, 5, "1", True, 1.5):
            self.assertEqual(self.invoke(self.project(calibration={"index":value}))[0],2)
        self.assertEqual(self.invoke({},raw="["*1400 + "]"*1400)[0],2)
        self.assertEqual(self.invoke({},raw=" "*33000)[0],2)
        self.assertEqual(self.invoke(self.project(comparison={"candidate": [["0","1"],["1","1.1000001"]]}))[0],2)
        both=self.project(comparison={"atol":"0"}, calibration={"max_mae":"0"})
        code,result=self.invoke(both)
        self.assertEqual(code,1)
        for name in ("comparison","calibration"):
            self.assertEqual(result[name]["status"],"review")

    def test_unknown_keys_schema_missing_component_and_no_partial_pass(self):
        unknown = self.project()
        unknown["extra"] = True
        self.assertEqual(self.invoke(unknown)[0], 2)
        wrong_schema = self.project()
        wrong_schema["schema"] = "other/1"
        self.assertEqual(self.invoke(wrong_schema)[0], 2)
        missing = self.project()
        del missing["comparison"]
        code, result = self.invoke(missing)
        self.assertEqual(code, 2)
        self.assertNotEqual(result.get("status"), "pass")
        missing_calibration = self.project()
        del missing_calibration["calibration"]
        self.assertEqual(self.invoke(missing_calibration)[0], 2)
        missing_limit = self.project()
        del missing_limit["comparison"]["atol"]
        self.assertEqual(self.invoke(missing_limit)[0], 2)


    def test_local_frontend_transports_only_numeric_inputs(self):
        sys.path.insert(0,str(self.cli.parent))
        import fieldbook
        with fieldbook.make_server(diagnostics=True) as server:
            thread=threading.Thread(target=server.serve_forever,daemon=True)
            thread.start()
            def hit(method,body=None,expected=200):
                conn=http.client.HTTPConnection('127.0.0.1',server.server_port,timeout=30)
                try:
                    headers={'X-Fieldbook':'1','Origin':'http://'+server.hostport}
                    conn.request(method,server.route,body=body,headers=headers)
                    reply=conn.getresponse()
                    self.assertEqual(reply.status,expected)
                    return reply.read()
                finally:
                    conn.close()
            try:
                with self.assertLogs("fieldbook.local", level="INFO") as logs:
                    self.assertIn(b'projectMode',hit('GET'))
                self.assertEqual(logs.output, ["INFO:fieldbook.local:GET 200"])
                body='6\n2\n0.30\n'+'\n'.join(x for row in self.points for x in row)+'\n'
                with self.assertLogs("fieldbook.local", level="INFO") as logs:
                    self.assertEqual(json.loads(hit('POST',body))['status'],'pass')
                self.assertEqual(logs.output, ["INFO:fieldbook.local:POST 200"])
                compare='compare\n2\n0\n0\n0\n0\n0\n0\n1\n1\n1\n2\n'
                with self.assertLogs("fieldbook.local", level="INFO") as logs:
                    self.assertEqual(json.loads(hit('POST',compare))['status'],'review')
                self.assertEqual(logs.output, ["INFO:fieldbook.local:POST 200"])
                with patch.object(fieldbook, 'run_request', side_effect=subprocess.TimeoutExpired('engine',15)):
                    self.assertEqual(hit('POST',body,504), b'Native calculation timed out')
                with patch.object(fieldbook, 'run_request', side_effect=FileNotFoundError()):
                    self.assertEqual(hit('POST',body,503), b'Native engine unavailable')
                self.assertEqual(hit('POST','wrong',400),b'Cannot process input')
            finally:
                server.shutdown()
                thread.join(timeout=5)
                self.assertFalse(thread.is_alive())


if __name__ == "__main__":
    BUILD_ARG = sys.argv.pop(1) if len(sys.argv) == 2 else None
    unittest.main()
