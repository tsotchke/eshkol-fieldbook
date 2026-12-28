"""Small JSON-RPC/MCP stdio adapter for the native fieldbook kernels.

The server deliberately has no filesystem, network, or process surface of its
own: the only computation it delegates is to the already-installed ``runner``
functions next to this file.
"""

from __future__ import annotations

import json
import math
import sys

from runner import InputError, linkage, motion
from forecast import replay as forecast_replay
from measured import measured


PROTOCOL_VERSION = "2024-11-05"


def _reply(request_id, result=None, *, code=None, message=None):
    response = {"jsonrpc": "2.0", "id": request_id}
    if code is None:
        response["result"] = result
    else:
        response["error"] = {"code": code, "message": message}
    return json.dumps(response, separators=(",", ":"), ensure_ascii=True)


def _is_number(value):
    return type(value) in (int, float) and -1000000 < value < 1000000 and math.isfinite(value)


def _rows(value, name):
    if not isinstance(value, list) or not value:
        raise ValueError(f"{name} must be a non-empty array")
    for row in value:
        if (not isinstance(row, list) or len(row) != 2
                or not all(_is_number(item) for item in row)):
            raise ValueError(f"{name} must contain [number, number] pairs")
    return value


def _arguments(arguments, required, optional):
    if not isinstance(arguments, dict):
        raise ValueError("arguments must be an object")
    allowed = set(required) | set(optional)
    unknown = set(arguments) - allowed
    missing = set(required) - set(arguments)
    if unknown:
        raise ValueError("unknown argument: " + sorted(unknown)[0])
    if missing:
        raise ValueError("missing argument: " + sorted(missing)[0])
    return arguments


def _call(name, arguments):
    if name == "motion":
        args = _arguments(arguments, ("rows",), ("holdout",))
        rows = _rows(args["rows"], "rows")
        holdout = args.get("holdout", 2)
        if isinstance(holdout, bool) or not isinstance(holdout, int):
            raise ValueError("holdout must be an integer")
        return motion(rows, holdout)
    if name == "linkage":
        args = _arguments(arguments, ("rows", "a", "b"), ("tolerance",))
        rows = _rows(args["rows"], "rows")
        values = {key: args.get(key, 0) for key in ("a", "b", "tolerance")}
        if not all(_is_number(value) for value in values.values()):
            raise ValueError("a, b, and tolerance must be numbers")
        return linkage(rows, values["a"], values["b"], values["tolerance"])
    if name == "measured":
        args = _arguments(arguments, ("rows", "limit"), ("uncertainty",))
        rows, limit, bound = args["rows"], args["limit"], args.get("uncertainty", 0)
        if not isinstance(rows, list) or not 1 <= len(rows) <= 60 or any(
                not isinstance(r, list) or len(r)!=4 or not all(map(_is_number,r)) for r in rows):
            raise ValueError("rows must be four-coordinate target and measurement pairs")
        if not _is_number(limit) or not _is_number(bound):
            raise ValueError("limit and uncertainty must be numbers")
        return measured(rows, limit, bound)
    if name == "forecast":
        args = _arguments(arguments, ("project",), ())
        project = args["project"]
        if not isinstance(project, dict):
            raise ValueError("project must be an object")
        return forecast_replay(project)
    raise LookupError(f"unknown tool: {name}")


_TOOLS = [
    {
        "name": "measured",
        "description": "Check target and measured endpoint coordinates with an absolute path limit and independent radial uncertainty, all in millimetres.",
        "inputSchema": {
            "type": "object", "additionalProperties": False, "required": ["rows","limit"],
            "properties": {
                "rows": {"type":"array", "minItems":1, "maxItems":60,
                         "items":{"type":"array", "minItems":4, "maxItems":4, "items":{"type":"number"}}},
                "limit": {"type":"number", "minimum":0},
                "uncertainty": {"type":"number", "minimum":0},
            },
        },
    },
    {
        "name": "motion",
        "description": "Fit [seconds, metres] pairs. Withhold the last N readings and compare prediction errors. At least four training rows must remain.",
        "inputSchema": {
            "type": "object", "additionalProperties": False,
            "required": ["rows"],
            "properties": {
                "rows": {"type": "array", "minItems": 5, "maxItems": 60,
                         "items": {"type": "array", "minItems": 2, "maxItems": 2,
                             "items": {"type": "number"}}},
                "holdout": {"type": "integer", "minimum": 1},
            },
        },
    },
    {
        "name": "linkage",
        "description": "Check [x, y] targets in mm against two pivot lengths in mm and independent ± tolerances. Returns nominal misses and tolerance risk.",
        "inputSchema": {
            "type": "object", "additionalProperties": False,
            "required": ["rows", "a", "b"],
            "properties": {
                "rows": {"type": "array", "minItems": 1, "maxItems": 60,
                         "items": {"type": "array", "minItems": 2, "maxItems": 2,
                             "items": {"type": "number"}}},
                "a": {"type": "number", "minimum": 1, "maximum": 10000},
                "b": {"type": "number", "minimum": 1, "maximum": 10000},
                "tolerance": {"type": "number", "minimum": 0},
            },
        },
    },
    {
        "name": "forecast",
        "description": "Replay an eshkol.experiment/1 prospective forecast ledger.",
        "inputSchema": {
            "type": "object", "additionalProperties": False,
            "required": ["project"],
            "properties": {
                "project": {
                    "type": "object", "additionalProperties": False,
                    "required": ["schema", "question", "history", "rounds"],
                    "properties": {
                        "schema": {"const": "eshkol.experiment/1"},
                        "question": {"type": "string", "minLength": 1, "maxLength": 600},
                        "history": {"type": "array", "minItems": 4, "maxItems": 60,
                                   "items": {"type": "array", "minItems": 2, "maxItems": 2,
                                             "items": {"type": "number"}}},
                        "rounds": {"type": "array", "minItems": 1, "maxItems": 12,
                                   "items": {"type": "object", "additionalProperties": False,
                                             "required": ["offers", "tolerance_m", "observation"],
                                             "properties": {
                                                 "offers": {"type": "array", "minItems": 1, "maxItems": 12,
                                                            "items": {"type": "array", "minItems": 2, "maxItems": 2,
                                                                      "items": {"type": "number"}}},
                                                 "tolerance_m": {"type": "number", "minimum": 0},
                                                 "observation": {"oneOf": [
                                                     {"type": "null"},
                                                     {"type": "object", "additionalProperties": False,
                                                      "required": ["index", "value_m"],
                                                      "properties": {"index": {"type": "integer", "minimum": 0},
                                                                     "value_m": {"type": "number"}}}
                                                 ]}
                                             }}}
                    }
                }
            }
        },
    },
]


def _dispatch(request):
    if not isinstance(request, dict) or request.get("jsonrpc") != "2.0":
        return _reply(request.get("id") if isinstance(request, dict) else None,
                      code=-32600, message="invalid request")
    method = request.get("method")
    request_id = request.get("id")
    if "id" not in request:
        # Notifications have no response, including initialized.
        return None
    if method == "initialize":
        return _reply(request_id, {
            "protocolVersion": PROTOCOL_VERSION,
            "capabilities": {"tools": {}},
            "serverInfo": {"name": "eshkol-fieldbook", "version": "1"},
        })
    if method == "ping":
        return _reply(request_id, {})
    if method == "tools/list":
        return _reply(request_id, {"tools": _TOOLS})
    if method == "tools/call":
        params = request.get("params")
        if not isinstance(params, dict) or not isinstance(params.get("name"), str):
            return _reply(request_id, code=-32602, message="invalid params")
        try:
            result = _call(params["name"], params.get("arguments", {}))
        except LookupError as exc:
            return _reply(request_id, code=-32601, message=str(exc))
        except (InputError, ValueError, RuntimeError, OSError) as exc:
            body = {"error": str(exc)}
            return _reply(request_id, {"content": [{"type": "text", "text": json.dumps(body)}],
                                      "isError": True})
        return _reply(request_id, {"content": [{"type": "text", "text": json.dumps(result, separators=(",", ":"))}],
                                  "structuredContent": result})
    return _reply(request_id, code=-32601, message="method not found")


def main():
    while True:
        raw = sys.stdin.buffer.readline(65537)
        if not raw:
            break
        if len(raw) > 65536:
            while raw and not raw.endswith(b"\n"):
                raw = sys.stdin.buffer.readline(65537)
            print(_reply(None, code=-32600, message="request exceeds 64 KiB"), flush=True)
            continue
        try:
            def unique_pairs(pairs):
                if len(dict(pairs)) != len(pairs):
                    raise ValueError("duplicate object key")
                return dict(pairs)
            request = json.loads(raw, object_pairs_hook=unique_pairs,
                                 parse_constant=lambda value: (_ for _ in ()).throw(ValueError("non-finite number")))
        except (ValueError, RecursionError):
            sys.stdout.write(_reply(None, code=-32700, message="parse error") + "\n")
            sys.stdout.flush()
            continue
        response = _dispatch(request)
        if response is not None:
            sys.stdout.write(response + "\n")
            sys.stdout.flush()


if __name__ == "__main__":
    main()
