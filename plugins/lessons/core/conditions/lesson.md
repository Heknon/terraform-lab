---
title: "Fail early: validation and conditions"
summary: Reject bad inputs at plan time with your own messages, using variable validation, preconditions, postconditions and `check` blocks.
kind: config
stage: failure
minutes: 10
concepts: [conditions, check-blocks]
assumes: [core/variables]
sources:
  - target/terraform/internal/configs/checks.go#CheckRule
commands:
  - terraform plan -var env=qa
  - terraform plan -var env=prod -var replicas=1
  - terraform plan -var env=prod -var replicas=4
checks:
  - id: bad-env
    type: probe
    title: "`env=qa` is rejected at plan time"
    run: terraform plan -input=false -no-color -var env=qa
    exit: nonzero
    output_regex: Invalid value for variable
    fail: "`terraform plan -var env=qa` should fail with your validation message. Add a `validation` block to `env`."
  - id: bad-replicas
    type: probe
    title: "`replicas=0` and `replicas=11` are rejected"
    run: "! terraform plan -input=false -no-color -var replicas=0 >/dev/null 2>&1 && ! terraform plan -input=false -no-color -var replicas=11 2>&1 | tee /dev/stderr | grep -q 'No changes\\|will be created'"
    fail: "Both `-var replicas=0` and `-var replicas=11` should fail the plan. Add a `validation` block to `replicas`."
  - id: prod-two
    type: probe
    title: Prod with one replica is stopped before anything is written
    run: terraform plan -input=false -no-color -var env=prod -var replicas=1
    exit: nonzero
    output_regex: (Resource precondition failed|Invalid value for variable)
    fail: "`-var env=prod -var replicas=1` should fail the plan. Use a `precondition` on the resource (or a validation that reads both variables)."
  - id: prod-ok
    type: probe
    title: Prod with three replicas plans fine
    run: terraform plan -input=false -no-color -var env=prod -var replicas=3
    fail: "`-var env=prod -var replicas=3` should plan without errors."
  - id: clean
    type: plan
    title: The defaults apply and nothing is left to do
    no_changes: true
hints:
  - "`validation { condition = contains([\"dev\", \"staging\", \"prod\"], var.env)  error_message = \"...\" }` goes inside the `variable` block."
  - "A condition about two variables fits best on the resource that uses them: `lifecycle { precondition { condition = var.env != \"prod\" || var.replicas >= 2 ... } }`."
  - "`check` blocks report a warning and never stop the run: use them for things worth knowing, not things worth blocking."
---

The cheapest place to catch a mistake is the plan, before anything changes.
Terraform has four tools for it, from strict to gentle:

| Where | Block | When it runs | On failure |
|---|---|---|---|
| a `variable` | `validation` | before planning | error, nothing planned |
| a resource or data source | `lifecycle { precondition }` | when planning that object | error |
| a resource or data source | `lifecycle { postcondition }` | after the object is planned or applied; can read `self` | error |
| top level | `check { assert }` | at the end of plan and apply | **warning** only |

Each condition has an `error_message`, and that message is what your teammate
sees at 2 a.m. Say what's wrong and what to do: *"prod needs at least 2
replicas, got 1"* beats *"invalid input"*.

A `validation` block should check only its own variable. Terraform 1.9 and
later let it read other variables too. Still, a rule like "prod needs two
replicas" belongs on the resource that cares, as a precondition. Then the
error points at the right place.

Postconditions check what you got: the API's answer, a data source's result.
`check` blocks are for health ("is the endpoint answering?"), where a failure
should be reported but shouldn't block a deploy.

## Do it

Add the validations, a precondition for prod, and, if you like, a `check`.
The checks run plans with bad and good inputs.
