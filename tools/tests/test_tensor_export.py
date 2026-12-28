from __future__ import annotations

import json
import sys
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT))
from tools.tensor_export import write_run  # noqa: E402


class TensorExportTests(unittest.TestCase):
    def setUp(self) -> None:
        self.out = Path(sys.argv[1])
        self.out.mkdir(parents=True, exist_ok=True)
        self.path = self.out / "basic.json"

    def test_writes_portable_document_and_preserves_values(self) -> None:
        write_run(
            self.path,
            "portable-check",
            ["sample-1", "sample-2"],
            loss=[1e-100, 2.5],
            outputs={"prediction": [[0.0], [1e100]]},
            gradients={"weight": [[-1e-100], [3.0]]},
        )
        raw = self.path.read_bytes()
        self.assertLessEqual(len(raw), 1024 * 1024)
        doc = json.loads(raw)
        self.assertEqual(doc["schema"], "eshkol.tensor-run/1")
        self.assertEqual(doc["tensors"][0]["values"], [1e-100, 2.5])
        self.assertEqual([t["kind"] for t in doc["tensors"]], ["loss", "output", "gradient"])

    def test_rejects_bad_metadata_and_shapes(self) -> None:
        cases = [["a", "a"], ["a\n"], []]
        for bad_cases in cases:
            with self.assertRaises(ValueError):
                write_run(self.path, "x", bad_cases, loss=[1, 2], outputs={"o": [1, 2]}, gradients={"g": [1, 2]})
        with self.assertRaises(ValueError):
            write_run(self.path, "x", ["a", "b"], loss=[1, 2], outputs={"o": [[1], [2, 3]]}, gradients={"g": [1, 2]})

    def test_no_overwrite_and_labels(self):
        dest = self.path.parent / "no-overwrite.json"
        payload = dict(loss=[0.0], outputs={"o": [0.0]}, gradients={"g": [1e-14]})
        write_run(dest, "trial", ["a"], **payload)
        original = dest.read_bytes()
        with self.assertRaises(FileExistsError):
            write_run(dest, "replacement", ["a"], **payload)
        self.assertEqual(dest.read_bytes(), original)
        for label in ["a ", " ", "a\t"]:
            with self.assertRaises(ValueError):
                write_run(dest, "trial", [label], **payload)
        for value in [[[1]], [float("inf")], [9007199254740992]]:
            with self.assertRaises(ValueError):
                write_run(dest, "trial", ["a"], **{**payload, "loss": value})

    def test_rejects_unsafe_numbers_and_tensor_limits(self) -> None:
        with self.assertRaises(ValueError):
            write_run(self.path, "x", ["a"], loss=[True], outputs={"o": [1]}, gradients={"g": [1]})
        with self.assertRaises(ValueError):
            write_run(self.path, "x", ["a"], loss=[1e-101], outputs={"o": [1]}, gradients={"g": [1]})
        with self.assertRaises(ValueError):
            write_run(self.path, "x", ["a"], loss=[1], outputs={}, gradients={"g": [1]})


if __name__ == "__main__":
    unittest.main(argv=[sys.argv[0]])
