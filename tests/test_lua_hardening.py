"""Hardened rpc.lua: Fusion script grammar, minimal environment, method denylist."""

import re
import unittest
from pathlib import Path

import test_lua_transport as protocol
from test_lua_transport import LuaRuntime

ROOT = Path(__file__).resolve().parents[1]

VALID_SCRIPT = "\n".join([
    "local aib_ok, aib_error = pcall(function()",
    "local function aib_keys(set, first, values) for i = 1, #values do set(first + i - 1, values[i]) end end",
    'local zoom = comp:FindTool("AIBridgeZoom")',
    'assert(zoom, "Fusion lost AIBridgeZoom")',
    'zoom:ConnectInput("Size", nil)',
    "zoom.Size = 1.5",
    "zoom.Center = {0.5, -1e-07}",
    "zoom.Size = BezierSpline()",
    "aib_keys(function(t, x) zoom.Size[t] = x end, 1010, (function() return {1,1.25,2e+06} end)())",
    "zoom.Center = XYPath()",
    "local zoom_center = zoom.Center:GetConnectedOutput():GetTool()",
    'zoom:ConnectInput("EffectMask", mask)',
    "end)",
    'if not aib_ok then comp:SetData("ResolveAIBridgeLuaError", tostring(aib_error)); return end',
    'comp:SetData("ResolveAIBridgeLua", "nonce123")',
])

FAKE_COMP = r'''
local comp = {executed = 0, data = {}}
local tool = {}
local output = {}
function output:GetTool() return {} end
local center = {}
function center:GetConnectedOutput() return output end
local size = {}
function tool:ConnectInput() return true end
setmetatable(tool, {__index = function(_, k) if k == "Center" then return center end
                                             if k == "Size" then return size end end,
                    __newindex = function() end})
function comp:FindTool(name) return tool end
function comp:SetData(k, v) self.data[k] = v end
function comp:Execute(s) self.executed = self.executed + 1 end
function comp:BezierSpline() return {} end
function comp:XYPath() return {} end
return setmetatable(comp, {__resolve_object = true,
                           __tostring = function() return "Composition (0x1)" end})
'''


@unittest.skipIf(LuaRuntime is None, "optional lupa Lua 5.1 test runtime unavailable")
class LuaHardeningTests(unittest.TestCase):
    setUp = protocol.LuaProtocolTests.setUp
    request = protocol.LuaProtocolTests.request
    process = protocol.LuaProtocolTests.process
    begin = protocol.LuaProtocolTests.begin

    def comp_handle(self):
        self.comp = self.lua.execute(FAKE_COMP)
        return self.ops.mint(self.ops, self.comp, "comp")

    def execute(self, script):
        handle = self.comp_handle()
        if not getattr(self, "_begun", False):
            self.begin()
            self._begun = True
        return self.process(self.request("call", {"target": handle, "method": "Execute", "args": [script]}))

    def test_generated_vocabulary_runs(self):
        reply = self.execute(VALID_SCRIPT)
        self.assertTrue(reply["ok"], reply)
        self.assertIsNone(self.comp.data["ResolveAIBridgeLuaError"], self.comp.data["ResolveAIBridgeLuaError"])
        self.assertEqual(self.comp.data["ResolveAIBridgeLua"], "nonce123")
        self.assertEqual(self.comp.executed, 0, "native Execute must never be reached")

    def test_arbitrary_lua_is_refused_before_running(self):
        attacks = [
            'os.execute("calc.exe")',
            'comp:Execute("os.execute(1)")',
            'local t = comp:FindTool("a")\nos.exit()',
            'local t = comp:FindTool("a"); os.exit()',
            'comp:SetData("k", "v") os.exit()',
            'assert(x, "a\\" .. os.getenv(\\"HOME\\") .. \\"")',
            'zoom.Size = 1\r\nos.exit()',
            'aib_keys(function(t, x) a.B[t] = x end, 1, (function() return {1,os.exit()} end)())',
            'zoom.Size = loadstring("os.exit()")',
            "zoom.Size = 1 --[[\n]] os.exit()",
            'local x = comp:FindTool("a")\nlocal y = x:Execute("1")',
            "",
        ]
        for script in attacks:
            with self.subTest(script=script):
                reply = self.execute(script)
                self.assertFalse(reply["ok"], reply)
                self.assertEqual(reply["error"]["code"], "method_not_allowed", reply)
                self.assertEqual(self.comp.executed, 0)

    def test_environment_has_no_dangerous_globals(self):
        for name in ("os", "io", "loadstring", "load", "dofile", "require", "setfenv", "getfenv",
                     "debug", "package", "bmd", "fusion", "fu", "app", "resolve", "jit", "ffi", "_G"):
            with self.subTest(name=name):
                reply = self.execute('assert(%s, "global %s is absent")' % (name, name))
                self.assertFalse(reply["ok"], reply)
                self.assertEqual(reply["error"]["code"], "resolve_raised", reply)
                self.assertIn("global %s is absent" % name, reply["error"]["message"])

    def test_denied_methods_are_never_invoked(self):
        reached = self.lua.execute('''
            local r = {reached = {}}
            for _, name in ipairs({"Quit", "Fusion", "RunScript", "Execute", "DeleteProject", "ExportProject"}) do
              r[name] = function(self) self.reached[#self.reached + 1] = name; return true end
            end
            return setmetatable(r, {__resolve_object = true})
        ''')
        self.ops.resolve = reached
        self.begin()
        for method in ("Quit", "Fusion", "RunScript", "Execute", "DeleteProject", "ExportProject"):
            with self.subTest(method=method):
                reply = self.process(self.request("call", {"target": "resolve", "method": method, "args": []}))
                self.assertEqual(reply["error"]["code"], "method_not_allowed", reply)
        self.assertEqual(len(reached.reached), 0)

    def test_allowed_methods_still_work(self):
        self.begin()
        reply = self.process(self.request("call", {"target": "resolve", "method": "Increment", "args": [2]}))
        self.assertTrue(reply["ok"], reply)
        self.assertEqual(self.resolve.count, 2)


class DenylistCoverageTests(unittest.TestCase):
    def test_operations_never_call_a_denied_method(self):
        rpc = (ROOT / "agent/lua/rpc.lua").read_text(encoding="utf-8")
        block = rpc.split("M.DENIED_METHODS = {", 1)[1].split("}", 1)[0]
        denied = set(re.findall(r"([A-Za-z]\w*)\s*=\s*true", block))
        self.assertIn("Fusion", denied)
        source = (ROOT / "bridge/operations.py").read_text(encoding="utf-8")
        used = set(re.findall(r'call\(\s*[^,()]+,\s*"([A-Z]\w*)"', source))
        used |= set(re.findall(r"\.([A-Z]\w*)\(", source))
        # Execute is only used on a Composition, which takes the validated path.
        self.assertEqual((used & denied) - {"Execute"}, set())


if __name__ == "__main__":
    unittest.main()
