# Calls to methods that will be supplied later

A declared dependency can be called by method name even when its implementation
does not exist yet:

```text
abstraction ide.Caller {
    capabilities { SELF E, ide.threads E }
    method Run() {
        CALL ide.threads.runNext
        RETURN
    }
}
```

The explicit C-list spelling is also supported:

```text
CALL CR6[ide.threads], runNext
```

These forms do not use parentheses. The compiler still rejects missing
capability declarations, malformed calls, and calls without an explicit method.
If the selected target API is already known, invalid methods remain compile
errors and valid methods retain their normal indexed CALL encoding.

When the method API is unavailable, compilation succeeds with an **unresolved
until binding** warning. The portable LUMP retains the exact dependency, method,
C-list row, source line, and execution condition in its integrity-covered
symbolic binding contract. No method selector or capability authority is guessed.

An unresolved site contains the existing conditional fault encoding, not a
CALL to an invented destination. Explicit binding resolves it in a private
destination copy using the selected target's authorized method table. Missing,
ambiguous, private, or unauthorized methods remain unresolved and appear in
the binding report; portable saved bytes are not rewritten.

An unused unresolved call does not prohibit loading or unrelated execution.
Actually executing it before resolution HardFaults. A false conditional call
does not fault. This change adds no ISA instruction, automatic runtime binding,
or requirement that every declared dependency be resident.

Focused checks:

```sh
node simulator/test_forward_named_calls.js
node simulator/test_unresolved_call_compile_error.js
node simulator/test_symbolic_call_binding.js
python3 -m pytest -p no:cacheprovider tests/server/test_symbolic_binding.py tests/server/test_symbolic_save_flow.py -q
```
