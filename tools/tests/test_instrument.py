"""Exercise the converter as a separate process. Preserve fixtures in OUT_DIR."""
import json
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path

CLI = Path(__file__).resolve().parents[1] / "instrument.py"


class InstrumentTests(unittest.TestCase):
    def invoke(self, data, *args, code=0):
        path = OUT / (self._testMethodName + "-" + str(len(list(OUT.glob("*.csv")))) + ".csv")
        with path.open("xb") as stream:
            stream.write(data.encode("utf-8") if isinstance(data, str) else data)
        result = subprocess.run([sys.executable, "-B", str(CLI), str(path), *args],
                                capture_output=True, timeout=90)
        self.assertEqual(result.returncode, code, result.stderr[:200])
        meta = json.loads(result.stderr)
        if code:
            self.assertFalse(result.stdout)
            self.assertIn("error", meta)
        return result.stdout.decode("ascii"), meta

    def explicit(self, data, *extra, code=0):
        return self.invoke(data, "--time", "t", "--position", "p", "--time-unit", "ns",
                           "--position-unit", "mm", "--count", "4", *extra, code=code)

    def test_exact_clock_and_ties(self):
        stamp = 999999999999999999990000
        data = "t,p,unused\n" + "".join(
            f"{stamp + delta}.123456789012,{length},\n"
            for delta, length in [(0, "-.0005"), (1500, ".0015"), (3500, "1.0025"), (6500, "-.0035")])
        csv, meta = self.explicit(data)
        self.assertEqual(csv, "time_s,position_m\n0,0\n0.000002,0.000002\n0.000004,0.001002\n0.000006,-0.000004\n")
        self.assertEqual(meta["time_origin"], str(stamp) + ".123456789012")
        self.assertEqual((meta["rounded_positions"], meta["rounded_times"]), (4, 3))

    def test_selection_and_tab_quotes(self):
        data = '\ufeff"t"\t"p"\t"tag"\rignore\tignored\t"x""y"\r1\t10\ta\r2\t20\ta\r3\t30\ta\r4\t40\ta\r'
        csv, _ = self.invoke(data, "--time", "t", "--position", "p", "--time-unit", "s",
                             "--position-unit", "cm", "--separator", "tab", "--start", "2", "--count", "4")
        self.assertEqual(csv, "time_s,position_m\n0,0.1\n1,0.2\n2,0.3\n3,0.4\n")

    def test_bad_or_lossy(self):
        base = "t,p\n0,0\n1000,1\n2000,2\n3000,3\n"
        for bad in [base.replace("1000", "0020"), base.replace("3000,3", "3000,999999999.9999"),
                    base.replace(",2\n", ",NaN\n"), base.replace(",2\n", ",\n"),
                    base.replace("t,p", "t,t"), base.replace("1000,1", '10"00,1'),
                    base + "\n", base + "bad\n", b"\xff", base + "\0", "t,p\n0,0\n1,1"]:
            self.explicit(bad, code=2)
        self.invoke(base, "--time", "t", "--position", "t", "--time-unit", "ns",
                    "--position-unit", "mm", "--count", "4", code=2)

    def test_saved_map(self):
        example = "t;p\r\n0;1\r\n1;2\r\n2;3\r\n3;4\r\n4;5\r\n"
        settings = dict(schema="eshkol.instrument-map/1", time="t", position="p",
                        time_unit="ms", position_unit="mm", start=1, count=5,
                        separator="semicolon", reserved=1, tolerance_m=0.02)
        path = OUT / "settings.json"
        path.write_text(json.dumps(settings), encoding="utf-8")
        csv, meta = self.invoke(example, "--settings", str(path))
        self.assertEqual(meta["reserved"], 1)
        self.assertTrue(csv.endswith("0.004,0.005\n"))
        self.invoke(example, "--settings", str(path), "--start", "1", code=2)
        for bad in [{"reserved": 2}, {"time": "missing"}, {"separator": ""}, {"other": 2}]:
            invalid = OUT / ("bad-" + next(iter(bad)) + ".json")
            invalid.write_text(json.dumps({**settings, **bad}), encoding="utf-8")
            self.invoke(example, "--settings", str(invalid), code=2)


if __name__ == "__main__":
    if len(sys.argv) != 2:
        raise SystemExit("usage: test_instrument.py OUT_DIR")
    root = Path(sys.argv.pop())
    root.mkdir(parents=True, exist_ok=True)
    OUT = Path(tempfile.mkdtemp(prefix="import-", dir=root))
    unittest.main()
