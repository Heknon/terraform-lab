---
title: Test a module with `terraform test`
summary: Write tests with mock providers that pass on the module and fail on broken versions of it.
kind: config
stage: options
minutes: 12
concepts: [terraform-test]
assumes: [core/modules]
sources:
  - target/terraform/internal/command/test.go#TestCommand
  - target/terraform/internal/configs/mock_provider.go:305
file: tests/team.tftest.hcl
run: terraform init -input=false -no-color && terraform test -no-color
checks:
  - id: own-tests
    type: probe
    title: Your tests pass on this module
    run: terraform test -no-color
    fail: "`terraform test` fails on the module as it is. Fix the test, not the module."
  - id: runs
    type: files
    title: The test file has at least three `run` blocks
    path: tests/team.tftest.hcl
    regex: '(?s)(^run\s+"[^"]+".*){3}'
    fail: Write at least three `run` blocks, one per behaviour.
  - id: catches
    type: test
    title: Your tests catch three broken versions of the module
    variants:
      - {name: good, dir: variants/good, expect: pass}
      - {name: wrong-name, dir: variants/wrong-name, expect: fail, why: "the file is always called team.env"}
      - {name: short-password, dir: variants/short-password, expect: fail, why: "passwords are 8 characters"}
      - {name: no-team-line, dir: variants/no-team-line, expect: fail, why: "the file has no TEAM= line"}
hints:
  - "`run \"name\" { command = plan  assert { condition = ...  error_message = \"...\" } }`. Inside a run, refer to the module's resources as in its own code: `local_file.env.filename`."
  - "`command = plan` is enough for values you set (filename, length). The content includes the generated password, which is unknown until apply: use `command = apply` for that run (a plan only knows the string's literal prefix). With mock providers, apply is free."
  - "`variables { ... }` at the top of the file applies to every run. A run can override it with its own `variables` block."
---

`terraform test` runs `*.tftest.hcl` files from `tests/` against the module
in the current directory. Each `run` block plans or applies the module with
some variables, then checks `assert` conditions. Runs go in order and share
state, so later runs see what earlier runs applied.

```hcl
run "file_is_named_after_the_team" {
  command = plan
  assert {
    condition     = local_file.env.filename == "out/shop.env"
    error_message = "Expected out/shop.env, got ${local_file.env.filename}."
  }
}
```

Real applies are slow and need credentials. **Mock providers** replace a
provider with one that does nothing. `mock_provider "random" {}` makes
`random_password` return generated placeholder values, and
`mock_provider "local" {}` writes no files. Tests then run in seconds,
anywhere, CI included. For values a test cares about, `mock_resource` and
`override_resource` blocks set what the mock returns.

What makes a test worth having is that it **fails when the module is wrong**.
A test that only checks "the plan succeeds" passes on almost any change. Test
behaviour a caller relies on: names, sizes, the shape of outputs.

## Do it

The workspace is the `team` module from the last lesson. Write
`tests/team.tftest.hcl`. The checks run your tests against the module and
against three versions with a bug each. Your tests must pass on the first and
fail on the other three.
