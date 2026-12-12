---
title: State in the cluster
summary: Move local state into a Kubernetes Secret with the kubernetes backend, passing the namespace at init time because backends can't read variables.
kind: config
stage: happy
minutes: 10
concepts: [remote-state]
assumes: [state/surgery]
sources:
  - target/terraform/internal/backend/remote-state/kubernetes/backend.go:56
run: terraform plan -input=false
setup:
  run:
    - oc create namespace $WS-state
    - terraform init -input=false -no-color
    - terraform apply -auto-approve -input=false -no-color
  clean: true
  remember:
    - {kind: configmap, namespace: "{ws}-shop", name: shop}
commands:
  - terraform init -migrate-state -backend-config="namespace=$WS-state"
  - oc get secrets,leases -n {ws}-state
  - terraform state list
checks:
  - id: secret
    type: k8s
    title: "State is in Secret `tfstate-default-shop` in `{ws}-state`"
    kind: secret
    namespace: "{ws}-state"
    name: tfstate-default-shop
    hint: "Add `backend \"kubernetes\" { secret_suffix = \"shop\" }` inside `terraform { }`, then `terraform init -migrate-state -backend-config=\"namespace=$WS-state\"`."
  - id: remote-state
    type: probe
    title: "`terraform state list` reads the remote state"
    run: terraform state list | grep -qx kubernetes_config_map_v1.shop
    fail: "`terraform state list` doesn't show `kubernetes_config_map_v1.shop`. Did `init -migrate-state` copy the existing state?"
  - id: no-local
    type: probe
    title: No resources left in a local state file
    run: "test ! -s terraform.tfstate || ! grep -q 'kubernetes_config_map_v1' terraform.tfstate"
    fail: "`terraform.tfstate` still holds resources. Migrate it with `init -migrate-state`; don't just switch backends."
  - id: same-object
    type: k8s
    title: The ConfigMap wasn't recreated
    kind: configmap
    namespace: "{ws}-shop"
    name: shop
    same_uid: true
  - id: clean
    type: plan
    title: The plan is clean
    no_changes: true
hints:
  - "A `backend` block goes inside the top-level `terraform { }` block. Only one backend per configuration."
  - "Backend blocks can't use variables: `namespace = \"${var.ws}-state\"` is an error. Leave `namespace` out and pass it with `-backend-config=\"namespace=$WS-state\"`. `$WS` holds your workspace id in the console."
  - "Changing the backend makes every command ask for `terraform init`. `-migrate-state` copies the state from the old backend to the new one; `-force-copy` answers yes without a prompt."
---

A local `terraform.tfstate` works for one person on one machine. A team needs
state that is:

- **shared**: everyone, and CI, plans against the same state;
- **locked**: two applies at once can corrupt it;
- **safe**: off laptops, backed up, with access control.

A **backend** stores state somewhere else. Teams on OpenShift often use the
`kubernetes` backend: state goes in a Secret, and a Lease is the lock.

```hcl
terraform {
  backend "kubernetes" {
    secret_suffix = "shop"   # Secret tfstate-<workspace>-shop
  }
}
```

Backends are set up by `terraform init`, before variables exist, so backend
blocks can't use variables. Values that change per environment come from
**partial configuration**:

```text
terraform init -backend-config="namespace=kestrel-state"
```

`-backend-config` takes `key=value` pairs, or a file of them. Teams keep one
file per environment (`backend/prod.hcl`) next to the code.

Changing the backend of a configuration that already has state needs
`terraform init -migrate-state`. It copies the state across, so nothing is
lost or recreated. Afterwards `terraform state list` reads from the cluster.

Whoever can read the Secret can read every value in state: tokens,
passwords, private keys. Restrict access to that namespace like a vault. The
secrets lesson comes back to this.

## Do it

`{ws}-state` exists. Move this configuration's state into it, keeping the
ConfigMap as it is.
