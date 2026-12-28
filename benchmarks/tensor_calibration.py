"""Rebuild the load-cell examples. Only the fixture generator needs PyTorch."""
import argparse
import csv
import hashlib
import json
from pathlib import Path
import sys

import torch

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "tools" if (ROOT / "tools/tensor_export.py").is_file() else ROOT))
from tensor_export import write_run

torch.set_num_threads(1)


def generate(table, out):
    raw = table.read_bytes()
    rows = list(csv.reader(raw.decode("ascii").splitlines()))
    if len(rows) != 20 or [int(x) for x, _ in rows] != [150000*i for i in range(1,21)]:
        raise ValueError("expected the twenty Pontius paired means")
    out.mkdir(parents=True, exist_ok=False)
    dtype = torch.float64
    x = torch.tensor([int(r[0])/3000000 for r in rows], dtype=dtype)
    y = torch.tensor([float(r[1]) for r in rows], dtype=dtype)
    test = torch.arange(1,21) % 4 == 0
    design = torch.stack([torch.ones_like(x), x, x*x], dim=1)
    fit = design[~test]
    b = torch.linalg.solve(fit.T @ fit, fit.T @ y[~test])
    cases = [f"load-{r[0]}" for i,r in enumerate(rows,1) if i%4==0]
    checks = {}
    for name, target, detach in [("reference",torch.float64,False),("float32",torch.float32,False),
                                  ("detached",torch.float64,True)]:
        t = x[test].to(target).detach().requires_grad_(True)
        c = b.to(target)
        term = t.detach() if detach else t
        prediction = c[0] + c[1]*t + c[2]*term.square()
        loss = (prediction - y[test].to(target)).square()
        slope = torch.autograd.grad(prediction.sum(), t, retain_graph=True)[0]
        grad = torch.autograd.grad(loss.sum(), t)[0]
        expected = torch.full_like(t, c[1]) if detach else c[1] + 2*c[2]*t
        torch.testing.assert_close(slope, expected)
        torch.testing.assert_close(grad, 2*(prediction-y[test].to(target))*expected)
        checks[name] = prediction.detach(), loss.detach(), slope, grad
        write_run(out / f"{name}.json", name, cases, loss=loss,
                  outputs={"deflection": prediction},
                  gradients={"output_slope": slope, "loss_slope": grad})
    assert all(torch.equal(a,b) for a,b in zip(checks["reference"][:2], checks["detached"][:2]))
    assert all(torch.all(a != b) for a,b in zip(checks["reference"][2:], checks["detached"][2:]))
    meta={"fixture":"Pontius paired means", "input_sha256":hashlib.sha256(raw).hexdigest(),
          "torch":str(torch.__version__),"training_rows":15,"held_out_cases":cases,
          "normalized_load_divisor":3000000,"coefficients":b.tolist()}
    (out/"fit.json").write_text(json.dumps(meta,indent=2)+"\n",encoding="utf8")
    print("PASS analytic slopes and loss gradients on float64, float32 and detached models",meta)


if __name__ == "__main__":
    cli=argparse.ArgumentParser(description=__doc__)
    cli.add_argument("out",type=Path)
    args=cli.parse_args()
    generate(ROOT / "examples/pontius.csv", args.out)
