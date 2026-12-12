---
title: The state is gone
summary: Adopt objects that already exist into a fresh state with `import` blocks, and generate configuration for one nobody wrote down.
kind: config
stage: failure
minutes: 12
concepts: [state-basics, import-blocks]
assumes: [state/surgery]
sources:
  - target/terraform/internal/configs/import.go#decodeImportBlock
  - target/terraform/internal/command/arguments/query.go
run: terraform init -input=false && terraform plan -input=false
setup:
  run:
    - terraform init -input=false -no-color
    - terraform apply -auto-approve -input=false -no-color
    - oc create configmap synonyms -n $WS-search --from-literal=sofa=couch,settee --from-literal=tv=television
    - rm -f terraform.tfstate terraform.tfstate.backup
  clean: true
  remember:
    - {kind: namespace, name: "{ws}-search"}
    - {kind: configmap, namespace: "{ws}-search", name: settings}
commands:
  - terraform plan -generate-config-out=generated.tf
  - terraform apply -auto-approve
  - oc get configmap,serviceaccount -n {ws}-search
checks:
  - id: same-namespace
    type: k8s
    title: The namespace was adopted, not recreated
    kind: namespace
    name: "{ws}-search"
    same_uid: true
    hint: "An apply that creates `{ws}-search` fails (\"already exists\"), or worse, deletes and recreates it. Import it: `import { to = kubernetes_namespace_v1.search  id = \"${var.ws}-search\" }`."
  - id: same-settings
    type: k8s
    title: "`settings` was adopted, not recreated"
    kind: configmap
    namespace: "{ws}-search"
    name: settings
    same_uid: true
  - id: all-in-state
    type: state
    title: State holds the namespace, both ConfigMaps and the ServiceAccount
    where: {address: 'kubernetes_*'}
    count: 4
    hint: "Four objects exist. `terraform state list` should show four addresses."
  - id: synonyms
    type: state
    title: "`synonyms` is managed, with its real data"
    where: {type: kubernetes_config_map_v1, values: {'metadata[0].name': synonyms, 'data.tv': television}}
    hint: "Write a resource for it and an `import` block, or let `terraform plan -generate-config-out=generated.tf` write the resource for you, then tidy it."
  - id: clean
    type: plan
    title: The plan is clean
    no_changes: true
hints:
  - "Run plans only: it wants to create everything. That would fail, because the objects exist."
  - "An `import` block says: this address is that existing object. The `id` format is per resource type; for namespaced Kubernetes objects it's `namespace/name`. Expressions like `\"${var.ws}-search\"` are allowed."
  - "With an `import` block for an address that has no `resource` block, `terraform plan -generate-config-out=generated.tf` writes one from the live object."
---

State can be lost: a laptop wiped, a backend misconfigured, a bad
`state rm`. The objects still exist, but Terraform no longer knows they're its
own. A plan wants to **create** everything. For most resource types that
apply fails on "already exists". For some, it creates duplicates.

Since Terraform 1.5, an **`import` block** in code adopts an existing object:

```hcl
import {
  to = kubernetes_config_map_v1.settings
  id = "${var.ws}-search/settings"
}
```

The plan shows `will be imported`, plus any differences between your
configuration and the live object. Apply writes the object into state. After
that, the `import` block does nothing and can be deleted, or kept as a record.
The `id` format belongs to each resource type and is documented under
"Import". For namespaced Kubernetes objects it is `namespace/name`.

For an object nobody wrote down, add only the `import` block and run:

```text
terraform plan -generate-config-out=generated.tf
```

Terraform writes a `resource` block from the live object. It includes every
attribute, defaults too. Tidy it before you commit it.

The older `terraform import ADDR ID` command does the same, one object at a
time, straight into state, without a plan to review. Prefer blocks.

Afterwards, put state somewhere it can't be lost. That's two lessons from now.

## Do it

The state file is gone. Adopt the namespace, `settings`, the `indexer`
ServiceAccount and the hand-made `synonyms` ConfigMap. Recreate nothing. Apply
from the console once the plan shows only imports.
