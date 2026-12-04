# UART preparation source handoff

`143d59bd6.patch` exports exactly commit
`143d59bd6955f7a24846a4ac3173cd0f6f544bb1`:
“Implement minimal lazy UART image support and update test documentation”.

This is the source handoff for Task #4124 (Prepare UART evidence for the compact
Lazy test). It includes all 12 files changed by that commit, including the UART
diagnostic builder, milestone parser, console whitespace-preservation fix,
tests, documentation and relevant memory notes.

## Apply in the receiving task

Copy the patch into the receiving workspace. From that workspace's repository
root, with unrelated changes protected, run:

```sh
git apply --check /path/to/143d59bd6.patch
git apply /path/to/143d59bd6.patch
```

Replace the example path with the patch's actual location. If the check fails,
inspect the receiving files for already-applied changes or conflicting work;
do not force the patch, overwrite files or assume the change is absent.

Then run the offline checks specified in the task:

```sh
python3 -m pytest -p no:cacheprovider \
  tests/hardware/test_minimal_lazy_uart.py \
  tests/server/test_genesis_uart_console_fragments.py \
  hardware/test_genesis_uart.py hardware/test_genesis_uart_native.py -q -s
git diff --check
```

## Scope and limits

- This is the exact requested historical commit, not a snapshot of the latest
  physical-test workspace.
- Later optional-SHA-confirmation API changes and the additional regression
  reproducing the failed live console probe are not in this commit.
- Generated image binaries are not included. The retained builder reproduces
  the documented software candidate.
- Physical-state statements inside the exported documentation describe the
  time of that commit. They are not a fresh board query or proof of execution.
- Applying or testing the patch does not authorize deployment, board commands,
  image installation, START, Lazy delivery or FPGA changes.
