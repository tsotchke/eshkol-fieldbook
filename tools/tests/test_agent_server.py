import json
import os
import subprocess
import sys
import unittest
from pathlib import Path


TOOLS = Path(sys.argv.pop(1)).resolve() if len(sys.argv)>1 and not sys.argv[1].startswith("-") else Path(__file__).resolve().parents[1]
SERVER = TOOLS / "agent_server.py"


class AgentServerTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        for stem in ("motion", "linkage"):
            if not (TOOLS / (stem + (".exe" if os.name == "nt" else ""))).is_file():
                raise RuntimeError("Pass the built native directory to this test")
        cls.proc = subprocess.Popen(
            [sys.executable, "-B", str(SERVER)], cwd=TOOLS,
            stdin=subprocess.PIPE, stdout=subprocess.PIPE, stderr=subprocess.PIPE,
            text=True, env=dict(os.environ, PYTHONDONTWRITEBYTECODE="1"),
            bufsize=1,
        )

    @classmethod
    def tearDownClass(cls):
        if getattr(cls, "proc", None) and cls.proc.poll() is None:
            cls.proc.stdin.close()
            cls.proc.wait(timeout=5)
            cls.proc.stdout.close()
            cls.proc.stderr.close()

    @classmethod
    def ask(cls, request):
        cls.proc.stdin.write(request if isinstance(request, str) else json.dumps(request))
        cls.proc.stdin.write("\n")
        cls.proc.stdin.flush()
        return json.loads(cls.proc.stdout.readline())

    def test_subprocess_protocol_and_both_kernels(self):
        self.assertEqual(self.ask("{bad")["error"]["code"], -32700)
        self.assertEqual(self.ask("0" * 65537)["error"]["code"], -32600)
        init = self.ask({"jsonrpc": "2.0", "id": 1, "method": "initialize"})
        self.assertEqual(init["result"]["protocolVersion"], "2024-11-05")
        self.proc.stdin.write('{"jsonrpc":"2.0","method":"notifications/initialized"}\n')
        self.proc.stdin.flush()
        self.assertEqual(self.ask({"jsonrpc": "2.0", "id": 2, "method": "ping"})["result"], {})
        self.assertEqual(len(self.ask({"jsonrpc": "2.0", "id": 3, "method": "tools/list"})["result"]["tools"]), 2)
        unknown = self.ask({"jsonrpc": "2.0", "id": 4, "method": "tools/call", "params": {"name": "x", "arguments": {}}})
        self.assertEqual(unknown["error"]["code"], -32601)

        motion = self.ask({"jsonrpc": "2.0", "id": 5, "method": "tools/call", "params": {
            "name": "motion", "arguments": {"rows": [[0, 0], [1, 1], [2, 4], [3, 9], [4, 16]], "holdout": 1}}})
        self.assertEqual(motion["result"]["structuredContent"]["schema"], "eshkol.motion/1")
        self.assertAlmostEqual(motion["result"]["structuredContent"]["a_m_s2"], 2.0)
        linkage = self.ask({"jsonrpc": "2.0", "id": 6, "method": "tools/call", "params": {
            "name": "linkage", "arguments": {"rows": [[10, 20], [30, 40]], "a": 100, "b": 70}}})
        self.assertEqual(linkage["result"]["structuredContent"]["schema"], "eshkol.linkage/1")
        self.assertEqual(linkage["result"]["structuredContent"]["misses"], 1)
        invalid = self.ask({"jsonrpc": "2.0", "id": 7, "method": "tools/call", "params": {
            "name": "motion", "arguments": {"rows": "bad"}}})
        self.assertTrue(invalid["result"]["isError"])
        self.assertEqual(self.ask({"jsonrpc": "2.0", "id": 8, "method": "ping"})["result"], {})


if __name__ == "__main__":
    unittest.main()
