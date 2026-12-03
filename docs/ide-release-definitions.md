# Approved Namespace reference for the official IDE

The release input `server/ide-release-definitions.json` carries the approved
permissionless `Boot.Services` import for the already provisioned `ide` node.
It is tracked and must be included in the published application. It is not a
replacement for the instance-local `server/ide-hierarchy.json`.

The configuration reader adds this exact import in memory. It preserves the
instance node, aliases, other definitions and extra settings, and does not
write configuration, saved Namespace designs, LUMPs, or library snapshots.
Both the settings GET endpoint and server compiler use that effective
configuration. Private test configuration overrides do not inherit it.

An existing, different permission definition or conflicting alias produces an
explicit error instead of being overwritten. Another IDE node receives no
automatic import. A missing instance configuration remains unprovisioned:
this release does not assign ownership or invent a default node.

An explicit node save still uses the effective configuration for comparison
and preserves foreign definitions under the existing save contract.

## Verification

Before publication:

```sh
python3 -m pytest -p no:cacheprovider \
  tests/server/test_ide_release_definitions.py \
  tests/server/test_ide_hierarchy_isolation.py \
  tests/server/test_ide_leaf_ownership.py::test_boot_services_namespace_reference_compiles_with_exact_definition -q
node simulator/test_fixed_capability_permissions.js
node simulator/test_sr_switch_encoding.js
```

After an independently authorized publication, inspect
https://lab.cloomc.org/api/ide-hierarchy. The existing node and aliases must be
unchanged, and `definitions` must contain `"Boot.Services": []` in addition to
any other existing definitions. Then compile ActorManager without saving or
running it. Compilation is not binding or execution evidence.

This narrow update does not implement general saved-state publication parity,
authorize publication, or approve replacing any saved design or library.
