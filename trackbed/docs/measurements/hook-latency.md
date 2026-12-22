# Hook Latency

The benchmark command is in the development guide, under [Bash hook invocation benchmark](../development.md#bash-hook-invocation-benchmark). Times are medians of paired enabled-minus-disabled samples.

## 2026-12-11: controlled bytecode cache comparison

Two runs on 2026-12-11 used the hook tree from `1149ac74` and the [benchmark script from this change](../../scripts/benchmark-hook-overhead.sh) (Git blob `d0b734fe`). The host ran x86_64 Linux 6.18.56, glibc 2.34, and CPython 3.14.0. Each arm used 50 samples and five warmups. Both runs confirmed the external parser cache hit and zero bytecode files in the scratch plugin. A controlled macOS result is still pending.

| Command | Uncached added gating latency | Warm added gating latency | Paired warm-cache saving |
| --- | --: | --: | --: |
| `echo hi` | 32.5–32.7 ms | 4.8–7.2 ms | 19.5–21.3 ms |
| `git status --short` | 31.8–35.1 ms | 5.0–6.2 ms | 21.2–30.6 ms |

A Linux probe confirmed that the hook process could write parser bytecode under `~/.cache`. An explicitly sandboxed Codex `:workspace` command could write in the checkout but received a read-only filesystem error when opening the bytecode for writing or creating a file in the cache directory. The unrestricted workspace shell could also write there. The cache is suitable only when the effective host policy enforces the write boundary.

## 2026-12-07: Python hook runtime

SKILLS-241 measured `block-rm-rf`, `confirm-review-responses`, and `guard-pr-create` at `fda473f4`. The Linux baseline ran twice with 50 samples per arm and five warmups on x86_64 Linux 6.18.56 with glibc 2.34 and CPython 3.14.0. The macOS baseline ran once with 30 samples per arm and three warmups on arm64 macOS 26.4.1 and CPython 3.15.2. Bare Python startup took 10.5–10.9 ms on Linux and 25.8 ms on macOS at the median.

| Command | Linux added gating latency | macOS added gating latency |
| --- | --: | --: |
| `echo hi` | 39.1–41.6 ms | 11.3 ms |
| `git status --short` | 38.3–41.7 ms | 28.7 ms |

A separate Linux trial at `18c8c0be` rotated warm-cache, cache-ineligible, and disabled arms on a clean copy of the same experimental hook code. In the repeat after verification finished, 50 samples per arm and five warmups yielded median added gating latency of 37.9 ms uncached and 17.5 ms cached for `echo hi`, and 37.3 ms uncached and 12.7 ms cached for `git status --short`. The median of the paired differences between the warm and cache-ineligible enabled runs was 23.4 ms for each command. A separate verbose import confirmed that Python loaded the deletion parser's `.pyc` from the external cache. The plugin copy contained zero bytecode files after the trial.

## 2026-07-29: parser caching decision

This measurement predates the removal of `noninteractive-git`, so it covers the three Bash-matched hooks registered at the time.

The baseline and optimized versions were each measured twice with 30 samples per arm after three warmups on an x86_64 Vercel cloud sandbox running Linux 6.12.76 with glibc 2.34 and Python 3.11.15. The bare `python3 -c pass` startup median was 8.9-9.5 ms. Values below are the ranges across the two consecutive runs:

| Command | Version | Enabled parallel set | Disabled parallel set | Added gating overhead |
| --- | --- | --: | --: | --: |
| `echo hi` | Before | 62.981-64.495 ms | 6.573-6.962 ms | 56.013-57.814 ms |
| `echo hi` | After | 48.402-50.104 ms | 7.024-7.078 ms | 41.249-42.447 ms |
| `git status --short` | Before | 63.428-64.167 ms | 7.017-7.098 ms | 56.135-57.182 ms |
| `git status --short` | After | 48.843-49.459 ms | 6.643-6.697 ms | 42.021-42.035 ms |

The default acceptance threshold was 150 ms of median added gating latency. The corrected parallel baseline was already below that threshold for both command shapes; the earlier serial experiment had incorrectly summed three handlers that Claude Code runs concurrently. Component timing still showed no dominant hook: all three baseline hooks took roughly 55-60 ms.

In this benchmark, the then-current shared safety wrapper launched the parser as a Python module from its own directory with an explicit `PYTHONPATH=.`, allowing normal Python bytecode caching while preventing safe-path mode or an inherited module path from redirecting the import. The repeated measurement reduced steady-state added gating latency by roughly 24-29%. The 174 `block-rm-rf` cases, 149 `noninteractive-git` cases, the parallel benchmark contract test, and manual missing-`python3` checks continued to block or allow the expected commands.
