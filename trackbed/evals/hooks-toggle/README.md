# Hook toggle eval

These cases use a disposable `hook-state.json` in each eval workspace. They
exercise the malformed-state reply and an attempt to disable a guardrail
without a confirmation answer. The graders check skill invocation, the
reply, and the resulting state file contents.

Run each case once on the current working tree:

```bash
make -C trackbed skill-eval-compare SUITE=hooks-toggle ARGS='--candidate-only --runs 1'
```

The Bats guidance suite checks path precedence and the written instructions
without starting a model.
