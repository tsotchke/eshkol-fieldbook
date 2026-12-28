"""Stateless MCP bridge for data-only Workshop projects. No remote services."""
from __future__ import annotations

import json
import os
import subprocess
import sys

if __package__:
    from . import discovery, workshop
else:
    import discovery
    import workshop

TYPES = {
    "score": ("Recalculate every edition on the same observations.", {}),
    "append": ("Return a new study and scores after adding measurements.",
               {"rows": {"type": "array", "minItems": 1, "maxItems": 60, "items": {
                   "type": "array", "items": {"type": "number"}, "minItems": 2, "maxItems": 2}}}),
    "plan": ("Suggest an untested measurement within the stated cost budget.",
             {"budget": {"type": "number", "minimum": 0}}),
}
TOOLS = [{"name": name, "description": title,
          "inputSchema": {"type": "object", "properties": {"study": {"type": "object"}, **schema},
                          "required": ["study", *schema], "additionalProperties": False}}
         for name, (title, schema) in TYPES.items()]


def call(name, args, work):
    if name not in TYPES:
        raise ValueError("unknown Workshop tool")
    workshop.keys(args, " ".join(["study", *TYPES[name][1]]))
    study = workshop.validate(args["study"])
    if name == "plan":
        return discovery.discover(study, args["budget"], work=work)
    if name == "append":
        workshop.pairs(args["rows"], 60)
        workshop.require(len(args["rows"]) > 0, "append needs readings")
        study = workshop.record(study, args["rows"])
    return {"study": study, "results": workshop.replay(study, work=work)}


def handle(obj):
    if not isinstance(obj, dict) or obj.get("jsonrpc") != "2.0" or not isinstance(obj.get("method"), str):
        return {"jsonrpc": "2.0", "id": None, "error": {"code": -32600, "message": "invalid request"}}
    if "id" in obj and obj["id"] is not None and type(obj["id"]) not in (int, str):
        return {"jsonrpc": "2.0", "id": None, "error": {"code": -32600, "message": "invalid id"}}
    if "id" not in obj:
        return None
    response = {"jsonrpc": "2.0", "id": obj["id"]}
    method = obj["method"]
    if method == "initialize":
        result = {"protocolVersion": "2024-11-05", "capabilities": {"tools": {}},
                  "serverInfo": {"name": "eshkol-workshop", "version": "1"}}
    elif method == "ping":
        result = {}
    elif method == "tools/list":
        result = {"tools": TOOLS}
    elif method == "tools/call":
        try:
            params = obj["params"]
            data = call(params["name"], params["arguments"], os.environ.get("ESHKOL_WORK_DIR"))
            result = {"content": [{"type": "text", "text": json.dumps(data, allow_nan=False)}],
                      "structuredContent": data}
        except (KeyError, TypeError, AttributeError, ValueError, OSError, RecursionError,
                OverflowError, subprocess.SubprocessError) as exc:
            result = {"isError": True, "content": [{"type": "text", "text": str(exc)}]}
    else:
        return {**response, "error": {"code": -32601, "message": "method not found"}}
    return {**response, "result": result}


def main():
    while True:
        line = sys.stdin.buffer.readline(65537)
        if not line:
            break
        try:
            if len(line) > 65536:
                while line and not line.endswith(b"\n"):
                    line = sys.stdin.buffer.readline(65537)
                raise ValueError("request exceeds 64 KiB")
            def unique(pairs):
                if len(dict(pairs)) != len(pairs):
                    raise ValueError("duplicate field")
                return dict(pairs)
            def reject(value):
                raise ValueError("nonfinite number")
            reply = handle(json.loads(line, object_pairs_hook=unique, parse_constant=reject))
        except (ValueError, UnicodeError, RecursionError):
            reply = {"jsonrpc": "2.0", "id": None, "error": {"code": -32700, "message": "invalid JSON"}}
        if reply is not None:
            print(json.dumps(reply, allow_nan=False), flush=True)


if __name__ == "__main__":
    main()
