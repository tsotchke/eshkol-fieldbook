"""Portable JSON export for small Eshkol tensor runs."""

from __future__ import annotations

import json
import math
import numbers
import os
from pathlib import Path
from typing import Any, Mapping


_SCHEMA = "eshkol.tensor-run/1"
_MAX_BYTES = 1024 * 1024


def _text(value: Any, field: str, limit: int) -> str:
    if not isinstance(value, str) or not value or value.strip() != value or len(value) > limit:
        raise ValueError(f"{field} must be a nonempty string of at most {limit} characters")
    if any(ord(char) < 32 or ord(char) > 126 for char in value):
        raise ValueError(f"{field} must contain printable ASCII only")
    return value


def _as_nested(value: Any) -> tuple[Any, str]:
    shape = getattr(value, "shape", None)
    if shape is not None and (len(shape) > 5 or math.prod(shape) > 4096):
        raise ValueError("select a smaller tensor before copying to the CPU")
    dtype = getattr(value, "dtype", None)
    if hasattr(value, "detach"):
        value = value.detach()
    if hasattr(value, "cpu"):
        value = value.cpu()
    if hasattr(value, "tolist"):
        value = value.tolist()
    dtype_name = str(dtype) if dtype is not None else "float64"
    if dtype_name.startswith("torch."):
        dtype_name = dtype_name[6:]
    return value, dtype_name


def _walk(value: Any, path: str = "", depth: int = 0) -> tuple[list[int], list[Any]]:
    if isinstance(value, (list, tuple)):
        if depth >= 5 or len(value) > 4096:
            raise ValueError("tensor exceeds the size or rank bound")
        if not value:
            raise ValueError(f"tensor {path or 'value'} has an empty dimension")
        child_shapes: list[list[int]] = []
        flat: list[Any] = []
        for item in value:
            shape, items = _walk(item, path, depth + 1)
            child_shapes.append(shape)
            flat.extend(items)
            if len(flat) > 4096:
                raise ValueError("tensor exceeds 4096 elements")
        if any(shape != child_shapes[0] for shape in child_shapes[1:]):
            raise ValueError(f"tensor {path or 'value'} is ragged")
        return [len(value), *child_shapes[0]], flat
    return [], [value]


def _tensor(value: Any, name: str, kind: str, sample_count: int) -> dict[str, Any]:
    name = _text(name, "tensor name", 80)
    if kind not in {"loss", "output", "gradient"}:
        raise ValueError("invalid tensor kind")
    nested, dtype = _as_nested(value)
    shape, flat = _walk(nested, name)
    if not 1 <= len(shape) <= 5 or any(not isinstance(dim, int) or dim <= 0 for dim in shape):
        raise ValueError(f"tensor {name!r} must have rank 1..5 and positive dimensions")
    if kind == "loss" and len(shape) != 1:
        raise ValueError("provide exactly one loss per case")
    if shape[0] != sample_count:
        raise ValueError(f"tensor {name!r} first dimension must equal number of cases")
    if not isinstance(dtype, str) or not dtype or dtype.strip() != dtype or len(dtype) > 32:
        raise ValueError(f"tensor {name!r} has an invalid dtype")
    if any(ord(char) < 32 or ord(char) > 126 for char in dtype):
        raise ValueError(f"tensor {name!r} dtype must contain printable ASCII only")
    for number in flat:
        if isinstance(number, bool) or not isinstance(number, numbers.Number):
            raise ValueError(f"tensor {name!r} contains a non-numeric value")
        if isinstance(number, complex) and not isinstance(number, numbers.Real):
            raise ValueError(f"tensor {name!r} contains a complex value")
        if isinstance(number, numbers.Integral) and abs(number) > 9007199254740991:
            raise ValueError("integer cannot be represented exactly in the browser")
        if not math.isfinite(float(number)) or (number != 0 and float(number) == 0):
            raise ValueError(f"tensor {name!r} contains a non-finite value")
        magnitude = abs(float(number))
        if magnitude != 0 and not 1e-100 <= magnitude <= 1e100:
            raise ValueError(f"tensor {name!r} contains a value outside the supported range")
    return {"name": name, "kind": kind, "shape": shape, "dtype": dtype, "values": [float(n) for n in flat]}


def write_run(
    path: str | os.PathLike[str],
    label: str,
    cases: Any,
    *,
    loss: Any,
    outputs: Mapping[str, Any],
    gradients: Mapping[str, Any],
) -> None:
    """Validate and write one portable tensor-run JSON document."""
    label = _text(label, "label", 100)
    if not isinstance(cases, (list, tuple)) or not 1 <= len(cases) <= 64:
        raise ValueError("cases must contain 1..64 entries")
    case_names = [_text(case, "case", 80) for case in cases]
    if len(set(case_names)) != len(case_names):
        raise ValueError("case names must be unique")
    if not isinstance(outputs, Mapping) or not isinstance(gradients, Mapping):
        raise ValueError("outputs and gradients must be mappings")
    if len(outputs) < 1 or len(gradients) < 1 or len(outputs) + len(gradients) + 1 > 16:
        raise ValueError("run must contain 3..16 tensors with at least one output and gradient")
    tensor_specs = [_tensor(loss, "loss", "loss", len(case_names))]
    for name, value in outputs.items():
        tensor_specs.append(_tensor(value, name, "output", len(case_names)))
    for name, value in gradients.items():
        tensor_specs.append(_tensor(value, name, "gradient", len(case_names)))
    names = [spec["name"] for spec in tensor_specs]
    if len(set(names)) != len(names):
        raise ValueError("tensor names must be unique")
    element_count = sum(math.prod(spec["shape"]) for spec in tensor_specs)
    if element_count > 4096:
        raise ValueError("run contains more than 4096 tensor elements")
    document = {"schema": _SCHEMA, "label": label, "cases": case_names, "tensors": tensor_specs}
    encoded = json.dumps(document, ensure_ascii=False, separators=(",", ":"), allow_nan=False).encode("utf-8")
    if len(encoded) > _MAX_BYTES:
        raise ValueError("JSON document exceeds 1 MiB")
    target = Path(path)
    target.parent.mkdir(parents=True, exist_ok=True)
    with target.open("xb") as stream:
        stream.write(encoded)
