"""Self-contained checks for tools/ml_review.py.

Usage: python tools/tests/test_ml_review.py NATIVE OUTDIR
"""
from __future__ import annotations

import csv
import importlib.util
import json
import sys
from pathlib import Path


def load_tool():
    path = Path(__file__).parents[1] / "ml_review.py"
    spec = importlib.util.spec_from_file_location("ml_review", path)
    assert spec and spec.loader
    mod = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(mod)
    return mod


def write_case(folder: Path, prefix: str, values: dict[str, list], coords=("-1", "0", "1")):
    folder.mkdir(parents=True, exist_ok=True)
    for kind, columns in (("loss", ["loss"]), ("outputs", ["output_0", "output_1"]),
                          ("gradients", ["gradient_0"])):
        with (folder / f"{prefix}_{kind}.csv").open("w", newline="", encoding="utf-8") as stream:
            out = csv.writer(stream)
            out.writerow(["x", *columns])
            for i, x in enumerate(coords):
                out.writerow([x, *[values[c][i] for c in columns]])


def main(native: Path, out: Path) -> None:
    tool = load_tool()
    base = {"loss": ["1", "2", "3"], "output_0": ["1", "2", "3"],
            "output_1": ["4", "5", "6"], "gradient_0": [".1", ".2", ".3"]}
    write_case(out, "before", base)
    write_case(out, "after", base)
    good = tool.review(native, out / "before", out / "after")
    assert good["status"] == "pass", good

    flipped = dict(base, gradient_0=["-.1", "-.2", "-.3"])
    write_case(out, "flip", flipped)
    changed = tool.review(native, out / "before", out / "flip")
    assert changed["status"] == "review", changed
    assert changed["metrics"]["loss"]["status"] == "pass"
    assert changed["metrics"]["outputs"]["status"] == "pass"
    assert changed["metrics"]["gradients"]["status"] == "review"

    coords4 = ("-.75", "-.25", ".25", ".75")
    base4 = {"loss": ["1", "2", "3", "4"], "output_0": ["1", "2", "3", "4"],
             "output_1": ["4", "5", "6", "7"], "gradient_0": [".1", ".2", ".3", ".4"]}
    write_case(out, "network_before", base4, coords4)
    defect = dict(base4, gradient_0=[".1", ".2", ".31", ".4"])
    write_case(out, "network_defect", defect, coords4)
    network = tool.review(native, out / "network_before", out / "network_defect")
    assert network["status"] == "review" and network["metrics"]["gradients"]["status"] == "review"
    assert network["metrics"]["gradients"]["offending_coordinates"][0]["coordinate"] == ".25"

    output_defect = dict(base4, output_1=["4", "5", "6.01", "7"])
    write_case(out, "output_defect", output_defect, coords4)
    output_review = tool.review(native, out / "network_before", out / "output_defect")
    assert output_review["status"] == "review" and output_review["metrics"]["outputs"]["status"] == "review"

    write_case(out, "grid", base, coords=("-1", "0", "2"))
    invalid_grid = tool.review(native, out / "before", out / "grid")
    assert invalid_grid["status"] == "invalid" and "coordinates" in invalid_grid["error"]

    write_case(out, "dup", base)
    (out / "dup_loss.csv").write_text("x,loss\n-1,1\n-1,2\n1,3\n", encoding="utf-8")
    duplicate = tool.review(native, out / "before", out / "dup")
    assert duplicate["status"] == "invalid" and "duplicate" in duplicate["error"]

    write_case(out, "bad", base)
    (out / "bad_outputs.csv").write_text("x,output_0,output_1\n-1,1,2\n0,nope,3\n1,4,5\n", encoding="utf-8")
    malformed = tool.review(native, out / "before", out / "bad")
    assert malformed["status"] == "invalid" and "non-numeric" in malformed["error"]
    unordered = ("2", "-1", "0")
    write_case(out, "unsorted", base, unordered)
    write_case(out, "all_changed", dict(base, gradient_0=["-.1", "-.2", "-.3"]), unordered)
    result = tool.review(native, out / "unsorted", out / "all_changed")
    assert result["status"] == "review"
    assert [o["coordinate"] for o in result["metrics"]["gradients"]["offending_coordinates"]] == ["-1", "0", "2"]
    print("PASS ml_review known-good, sign-flip, grid, duplicate and malformed cases")


if __name__ == "__main__":
    if len(sys.argv) != 3:
        raise SystemExit("usage: test_ml_review.py NATIVE OUTDIR")
    main(Path(sys.argv[1]), Path(sys.argv[2]))
