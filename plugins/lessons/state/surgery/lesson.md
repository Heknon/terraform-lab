---
title: "Inside the state: `list`, `show`, `mv`, `rm`"
summary: Read what the state records, then rename one resource and stop managing another without touching either object in the cluster.
kind: task
stage: failure
minutes: 12
concepts: [state-basics, state-surgery]
assumes: [core/first-apply, openshift/project-annotations]
sources:
  - target/terraform/internal/states/statefile/file.go:23
  - target/terraform/internal/command/state_mv.go#StateMvCommand
  - target/terraform/internal/command/state_rm.go#StateRmCommand
setup:
  run:
    - terraform init -input=false -no-color
    - terraform apply -auto-approve -input=false -no-color
  clean: true
  remember:
    - {kind: configmap, namespace: "{ws}-shop", name: app-config}
    - {kind: configmap, namespace: "{ws}-shop", name: legacy-flags}
commands:
  - terraform plan
  - terraform state list
  - terraform state show kubernetes_config_map_v1.cfg
checks:
  - id: kept-config
    type: k8s
    title: "`app-config` is the same object as before"
    kind: configmap
    namespace: "{ws}-shop"
    name: app-config
    same_uid: true
    hint: "Rename the address in state: `terraform state mv kubernetes_config_map_v1.cfg kubernetes_config_map_v1.settings`."
  - id: kept-flags
    type: k8s
    title: "`legacy-flags` still exists, untouched"
    kind: configmap
    namespace: "{ws}-shop"
    name: legacy-flags
    same_uid: true
    hint: "Another configuration owns it now. Forget it here without deleting it: `terraform state rm kubernetes_config_map_v1.legacy_flags`."
  - id: forgotten
    type: state
    title: This state no longer tracks `legacy-flags`
    where: {address: kubernetes_config_map_v1.legacy_flags}
    absent: true
  - id: looked
    type: console
    title: You read the state before changing it
    regex: terraform state (mv|rm)
    before: terraform (state (list|show)|plan|show)
    hint_order: Look before you cut. Run `terraform state list` or `terraform plan` before `state mv` or `state rm`.
  - id: clean
    type: plan
    title: The plan is clean
    no_changes: true
hints:
  - "`terraform plan` first. It wants to destroy `cfg` and `legacy_flags` and create `settings`. Each of those would delete a live ConfigMap."
  - "`terraform state list` prints every address in state; `terraform state show <address>` prints one object's recorded attributes."
  - "`state mv` and `state rm` change only the state file, never the cluster. Terraform keeps a backup next to it (`terraform.tfstate.backup`)."
---

The **state** is Terraform's memory: for every resource address in your
configuration, the ID and attributes of the real object it manages. It is how
`kubernetes_config_map_v1.cfg` knows it means `{ws}-shop/app-config`. Plans
are a diff between the configuration and what the state says exists, after
refreshing it from the API.

Because it is matched **by address**, renaming a resource in code looks like
"delete the old one, create a new one". Removing a block looks like "delete
it".

| Command | What it does | Touches the cluster? |
|---|---|---|
| `terraform state list` | every address in state | no |
| `terraform state show ADDR` | one object's recorded attributes | no |
| `terraform state mv FROM TO` | rename an address (or move it into a module) | no |
| `terraform state rm ADDR` | forget an object: Terraform stops managing it | no |

Since Terraform 1.1 and 1.7, `moved` and `removed` blocks do the same jobs in
code, reviewed and applied like any change. Prefer them in shared
configurations (you'll use both soon). The commands are still the tool for
one-off repairs, for state you can't change through a pull request, and for
seeing what's there.

`state rm` is how you hand an object to another configuration. Two states
managing one object means two owners fighting: each apply undoes the other.

## Do it

A teammate renamed `cfg` to `settings` and dropped `legacy_flags`, which the
checkout team now manages. Get to a clean plan without deleting or recreating
either ConfigMap. Look first.
