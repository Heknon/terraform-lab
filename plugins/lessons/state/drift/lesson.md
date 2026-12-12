---
title: "Drift: who changed it?"
summary: Find changes made outside Terraform with a refresh-only plan, accept the one that should stay, and revert the one that shouldn't.
kind: task
stage: failure
minutes: 10
concepts: [drift, core-workflow]
assumes: [state/surgery]
sources:
  - target/terraform/internal/command/jsonformat/diff.go
setup:
  run:
    - terraform init -input=false -no-color
    - terraform apply -auto-approve -input=false -no-color
  lab:
    - oc patch configmap limits -n {ws}-payments --type merge -p '{"data":{"max_connections":"200"}}'
    - oc label namespace {ws}-payments kestrel.io/tier=bronze --overwrite
  clean: true
commands:
  - terraform plan -refresh-only
  - terraform apply -refresh-only
  - oc get configmap limits -n {ws}-payments -o yaml
checks:
  - id: kept
    type: k8s
    title: "`max_connections` stays at 200"
    kind: configmap
    namespace: "{ws}-payments"
    name: limits
    expect: {data.max_connections: "200"}
    hint: "A plain `terraform apply` would set it back to 100. Change the configuration to 200, so code and cluster agree."
  - id: in-code
    type: files
    title: The configuration says 200 too
    path: main.tf
    regex: 'max_connections\s*=\s*"200"'
    fail: "Write the accepted change into `main.tf`, or the next apply undoes it."
  - id: reverted
    type: k8s
    title: The namespace is gold again
    kind: namespace
    name: "{ws}-payments"
    expect: {'metadata.labels["kestrel.io/tier"]': gold}
    hint: The label was a mistake. An apply with the configuration as written puts it back.
  - id: refresh-only
    type: console
    title: You looked at the drift with `-refresh-only`
    regex: terraform (plan|apply)\b.*-refresh-only
    hint: "`terraform plan -refresh-only` shows only what changed outside Terraform, without mixing in changes from your code."
  - id: clean
    type: plan
    title: Code, state and cluster agree
    no_changes: true
hints:
  - "`terraform plan -refresh-only` lists the objects that changed outside Terraform since the last apply."
  - "`terraform apply -refresh-only` writes what it found into state and changes nothing in the cluster. After that, a normal plan compares your code with the cluster as it is."
  - "For each change, decide: keep (put it in the code) or revert (leave the code, apply)."
---

**Drift** is any difference between what Terraform last recorded and what
the cluster holds now: an `oc edit` during an incident, a controller, a
teammate's script. Every plan starts with a **refresh** that reads the real
objects. The plan then mixes two things:

- changes **outside** Terraform (drift), and
- changes **in your code** since the last apply.

Both show as `~ update`, so a normal plan can't tell you who changed what.

`terraform plan -refresh-only` shows only the first kind: "Objects have
changed outside of Terraform", with each attribute's old and new value.
`terraform apply -refresh-only` accepts them into state without touching the
cluster.

Then decide, change by change:

| The change is... | Do |
|---|---|
| right (an incident fix the team agreed to keep) | put it in the code; apply is then a no-op for it |
| wrong | leave the code; the next apply reverts it |

Drift that keeps coming back means something else owns the field: an
autoscaler, an operator, a GitOps tool. That needs a decision about ownership,
not another revert. More on that in the OpenShift track.

## Do it

Two things in `{ws}-payments` changed overnight. Find them without mixing
them up with code changes. Keep the connection limit, revert the label.
