---
title: "Plans in CI: `-out`, exit codes, `-target`"
summary: Save a plan for review, read its exit code, see a stale plan rejected after a targeted hotfix, and converge what `-target` left behind.
kind: task
stage: failure
minutes: 10
concepts: [saved-plans, targeting]
assumes: [core/first-apply]
sources:
  - target/terraform/internal/plans/plan.go#Plan
  - target/terraform/internal/command/arguments/plan.go:19
  - target/terraform/internal/command/arguments/extended.go:83
setup:
  run:
    - terraform init -input=false -no-color
    - terraform apply -auto-approve -input=false -no-color
  clean: true
commands:
  - terraform plan -detailed-exitcode -out=ci.tfplan
  - terraform apply -target=kubernetes_config_map_v1.flags
  - terraform apply ci.tfplan
checks:
  - id: exit-code
    type: console
    title: "`plan -detailed-exitcode` told CI there are changes (exit 2)"
    regex: terraform plan\b.*-detailed-exitcode
    exit: 2
    hint: "`terraform plan -detailed-exitcode -out=ci.tfplan`: exit 0 means no changes, 2 means changes, 1 means an error."
  - id: hotfix
    type: console
    title: The hotfix shipped only `flags`
    regex: terraform apply\b.*-target=?\s*kubernetes_config_map_v1\.flags
    hint: "Ship the hotfix alone: `terraform apply -target=kubernetes_config_map_v1.flags`, so `prices` waits for its review."
  - id: stale
    type: console
    title: Applying the reviewed plan after the hotfix was refused
    regex: terraform apply\b.*\bci\.tfplan
    succeeded: false
    output_regex: (?i)stale
    hint: "After the hotfix, run `terraform apply ci.tfplan` (the plan saved before it) and read why it's refused."
  - id: flags
    type: k8s
    title: "`flags` has the new checkout on"
    kind: configmap
    namespace: "{ws}-shop"
    name: flags
    expect: {data.new_checkout: "true"}
  - id: prices
    type: k8s
    title: "`prices` is in USD"
    kind: configmap
    namespace: "{ws}-shop"
    name: prices
    expect: {data.currency: USD}
    hint: "`-target` applied only `flags`. A fresh plan shows what's left; apply that."
  - id: clean
    type: plan
    title: The plan is clean
    no_changes: true
hints:
  - "CI scripts branch on `-detailed-exitcode`: exit 2 posts the plan for review, exit 0 says nothing to do."
  - "A saved plan records the state it was made from. If the state changes (any apply), Terraform refuses the old plan: it was reviewed against a world that no longer exists."
  - "`-target` applies only the named resources (and what they depend on). Everything else stays planned but unapplied until a full apply."
---

In CI, Terraform runs in two stages with a human in between:

1. **Plan** on the pull request: `terraform plan -out=ci.tfplan`. The plan
   is posted for review and the file kept as an artifact.
2. **Apply** after approval: `terraform apply ci.tfplan`. This applies
   exactly what was reviewed, not a fresh plan that may differ.

`-detailed-exitcode` makes the plan's result machine-readable: **0** no
changes, **1** error, **2** changes present. Without it, "changes" and "no
changes" both exit 0.

A saved plan is tied to the state it was computed from. If anything changes
the state in between, the plan is **stale** and Terraform refuses it: *"Saved
plan is stale"*. That's protection, not a bug. The reviewer approved a diff
against a state that no longer exists. Re-plan and review again.

`-target=ADDRESS` limits a plan or apply to some resources and their
dependencies. It's an escape hatch for emergencies, and Terraform warns every
time. Everything outside the target stays as it was, so code and cluster
disagree until someone runs a full apply. A config that "only works with
-target" is a design problem.

## Do it

The code in `main.tf` is a pull request that changes both ConfigMaps. Play it
through in the console:

1. plan for review, saved, with an exit code CI can use;
2. ship the urgent `flags` hotfix alone;
3. try the reviewed plan;
4. converge.
