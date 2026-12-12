---
title: A CRD and its resources
summary: Apply a CustomResourceDefinition and the resources of its kind from two configurations, because kubernetes_manifest needs the kind to exist at plan time.
kind: config
stage: failure
minutes: 10
concepts: [manifest-plan-time, operators-crds]
assumes: [openshift/manifest-ownership]
sources:
  - target/terraform-provider-kubernetes/manifest/provider/plan.go
  - target/terraform-provider-kubernetes/docs/resources/manifest.md
run: |
  (cd crds && terraform init -input=false -no-color && terraform apply -auto-approve -input=false -no-color)
  terraform init -input=false -no-color && terraform apply -auto-approve -input=false -no-color
commands:
  - terraform plan
  - oc get crd promotions.{ws}.lab.example
  - oc get promotions.{ws}.lab.example -n {ws}-shop
checks:
  - id: crd
    type: k8s
    title: The Promotion CRD is installed
    kind: customresourcedefinition
    name: "promotions.{ws}.lab.example"
    expect: {status.acceptedNames.kind: Promotion}
  - id: crd-separate
    type: probe
    title: The CRD is managed by the crds/ configuration
    run: |
      jq -e '[.resources[]? | select(.type == "kubernetes_manifest")] | length > 0' crds/terraform.tfstate >/dev/null &&
        echo "crds/ manages: $(jq -r '[.resources[] | .type + "." + .name] | join(" ")' crds/terraform.tfstate)"
    fail: "`crds/` has no CRD in its state. Move the CRD resource into `crds/main.tf`; the Run button applies that configuration first."
  - id: promotions
    type: k8s
    title: Both promotions exist
    kind: "promotions.{ws}.lab.example"
    namespace: "{ws}-shop"
    count: 2
  - id: no-crd-here
    type: state
    title: The main configuration doesn't also own the CRD
    where: {address: kubernetes_manifest.crd}
    absent: true
    hint: Remove the CRD from `main.tf` once `crds/` owns it. One object, one owner.
  - id: clean
    type: plan
    title: The plan is clean
    no_changes: true
hints:
  - "Read the plan error: *API did not recognize GroupVersionKind from manifest (CRD may not be installed)*. `kubernetes_manifest` asks the API server for the kind's schema at plan time, and the CRD doesn't exist yet."
  - "`depends_on` doesn't help: ordering only applies at apply time, and this fails while planning."
  - "Move the CRD resource into `crds/main.tf`, unchanged. The Run button applies `crds/` first, then the main configuration."
---

A **CustomResourceDefinition** teaches the API server a new kind. Operators
ship them: install the CRD, then create resources of its kind.

The obvious Terraform config puts both in one place. Its plan fails before
anything is created:

```
API did not recognize GroupVersionKind from manifest (CRD may not be installed)
```

`kubernetes_manifest` builds its plan from the kind's **schema**, which it
asks the API server for **at plan time**. During that first plan the CRD
doesn't exist, so the kind is unknown. `depends_on` doesn't help: it orders
the *apply*, and this fails at *plan*.

Real fixes all come down to two stages:

- **Two configurations, applied in order**: one for CRDs (and operators), one
  for the resources. Each has its own state; a pipeline runs them one after
  the other. This is the usual layout for platform repos.
- A first run with `-target` for the CRD, then a full apply. That works once,
  but it's a manual step every new cluster needs, so avoid it.
- Typed resources, or Helm, which don't read schemas at plan time. Neither
  exists for an arbitrary CRD's kind.

Here the Run button applies `crds/` first, then `main.tf`.

## Do it

Move the CRD into `crds/main.tf` so both stages apply.
