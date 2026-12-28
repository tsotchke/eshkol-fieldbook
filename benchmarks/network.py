"""Deterministic, CPU-only nonlinear network fixture with input gradients."""

from __future__ import annotations

import csv
import sys
from pathlib import Path

import torch


torch.set_num_threads(1)
torch.set_num_interop_threads(1)

XS = torch.tensor([[-0.75], [-0.25], [0.25], [0.75]], dtype=torch.float64)
TARGET = torch.tensor([[0.2, -0.3], [0.0, 0.4], [0.5, 0.1], [0.9, -0.2]], dtype=torch.float64)
W1 = torch.tensor([[0.8, -0.6, 0.35]], dtype=torch.float64)
B1 = torch.tensor([0.1, -0.2, 0.05], dtype=torch.float64)
W2 = torch.tensor([[0.7, -0.4, 0.25], [-0.3, 0.5, 0.6]], dtype=torch.float64)
B2 = torch.tensor([0.05, -0.1], dtype=torch.float64)


def _model(dtype):
    def run(x):
        hidden = torch.tanh(x @ W1.to(dtype) + B1.to(dtype))
        return hidden @ W2.to(dtype).T + B2.to(dtype)
    return run


def evaluate(dtype):
    x = XS.to(dtype).detach().requires_grad_(True)
    target = TARGET.to(dtype)
    outputs = _model(dtype)(x)
    losses = ((outputs - target) ** 2).mean(dim=1)
    gradients = []
    for loss in losses:
        gradients.append(torch.autograd.grad(loss, x, retain_graph=True)[0][len(gradients), 0])
    return x.detach(), losses.detach(), outputs.detach(), torch.stack(gradients).detach()


def _fmt(value):
    # Six-place decimal text is the documented fixture quantization.
    return f"{float(value):.6f}"


def _write(path, header, rows):
    with path.open("w", encoding="utf-8", newline="") as stream:
        writer = csv.writer(stream, lineterminator="\n")
        writer.writerow(header)
        writer.writerows(rows)


def generate(output):
    output = Path(output)
    output.mkdir(parents=True, exist_ok=True)
    for label, dtype in (("float64", torch.float64), ("float32", torch.float32)):
        x, losses, outputs, gradients = evaluate(dtype)
        xs = [_fmt(v) for v in x[:, 0]]
        _write(output / f"{label}_loss.csv", ["x", "loss"],
               [[xs[i], _fmt(losses[i])] for i in range(len(xs))])
        _write(output / f"{label}_outputs.csv", ["x", "output_0", "output_1"],
               [[xs[i], _fmt(outputs[i, 0]), _fmt(outputs[i, 1])] for i in range(len(xs))])
        _write(output / f"{label}_gradients.csv", ["x", "gradient_0"],
               [[xs[i], _fmt(gradients[i])] for i in range(len(xs))])
        if dtype is torch.float64:
            defect = gradients.clone()
            defect[2] += 0.01
            _write(output / "float64_gradients_defect.csv", ["x", "gradient_0"],
                   [[xs[i], _fmt(defect[i])] for i in range(len(xs))])
    return output


def main(argv=None):
    args = sys.argv[1:] if argv is None else argv
    if len(args) != 1:
        print("usage: network.py OUTPUT_DIR", file=sys.stderr)
        return 2
    generate(args[0])
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
