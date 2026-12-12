---
title: "`kubernetes_manifest` and field managers"
summary: Adopt a hand-made Route with an import block, then resolve the server-side apply conflict with the tool that last changed it.
kind: config
stage: failure
minutes: 12
concepts: [manifest-field-ownership, typed-vs-manifest]
assumes: [openshift/provider-auth]
sources:
  - target/terraform-provider-kubernetes/manifest/provider/apply.go:105
  - target/terraform-provider-kubernetes/manifest/provider/import.go:175
  - target/terraform-provider-kubernetes/docs/resources/manifest.md
setup:
  run:
    - oc create namespace $WS-shop
    - oc create route edge web --service=web --port=8080 -n $WS-shop
    - oc annotate route web -n $WS-shop haproxy.router.openshift.io/timeout=5s
  remember:
    - {kind: route, namespace: "{ws}-shop", name: web}
commands:
  - oc get route web -n {ws}-shop -o yaml --show-managed-fields
  - terraform plan
checks:
  - id: adopted
    type: state
    title: Terraform manages the Route
    where: {address: kubernetes_manifest.route}
    hint: "`kubernetes_manifest` won't create over an object that exists. Adopt it: `import { to = kubernetes_manifest.route  id = \"apiVersion=route.openshift.io/v1,kind=Route,namespace=...,name=web\" }`."
  - id: same
    type: k8s
    title: It's the same Route, with the new timeout
    kind: route
    namespace: "{ws}-shop"
    name: web
    same_uid: true
    expect: {'metadata.annotations["haproxy.router.openshift.io/timeout"]': 30s, spec.tls.termination: edge}
    hint: "Still `5s` after an apply that failed with a conflict? `oc annotate` (field manager `kubectl-annotate`) owns that annotation; take it over on purpose with `field_manager { force_conflicts = true }`."
  - id: owner
    type: probe
    title: Terraform now owns the timeout annotation
    run: |
      oc get route web -n $WS-shop -o json --show-managed-fields | jq -r '.metadata.managedFields[] | "\(.manager)\t\(.fieldsV1."f:metadata"."f:annotations" // {} | keys | join(","))"'
      oc get route web -n $WS-shop -o json --show-managed-fields | jq -e '.metadata.managedFields[] | select(.manager == "Terraform") | .fieldsV1."f:metadata"."f:annotations"."f:haproxy.router.openshift.io/timeout"' >/dev/null
    fail: The Terraform field manager doesn't own the timeout annotation.
  - id: clean
    type: plan
    title: The plan is clean
    no_changes: true
hints:
  - "The first error: *Cannot create resource that already exists*. Adopt the Route with an `import` block."
  - "The next one: *Apply failed with 1 conflict: conflict with \"kubectl-annotate\"*. Server-side apply refuses to take a field another manager set, unless told to. Run the first command to see who owns what."
  - "`field_manager { force_conflicts = true }` takes the field over. Only do it when Terraform should own it from now on."
---

`kubernetes_manifest` doesn't send whole objects. It uses **server-side
apply (SSA)**: it sends the fields in your manifest, and the API server
records, per field, which **field manager** set it, in `metadata.managedFields`.
Terraform's manager is called `Terraform`; `oc create` records `oc`,
`oc annotate` is `kubectl-annotate`, controllers have their own names.

When an apply would change a field that another manager set, SSA refuses:

```
Apply failed with 1 conflict: conflict with "kubectl-annotate" using
route.openshift.io/v1: .metadata.annotations.haproxy.router.openshift.io/timeout
```

That's protection, not a bug: someone or something else set that value. You
decide who owns it. When Terraform should, `force_conflicts = true` takes it
over, and the other manager loses it. When a controller should, leave the
field out of your manifest.

Three more things set `kubernetes_manifest` apart from typed resources:

- It **won't adopt** an existing object on create. Use an `import` block, with
  an ID that names the kind:
  `apiVersion=route.openshift.io/v1,kind=Route,namespace=...,name=web`.
- **`computed_fields`** lists paths the server may change after apply, so they
  aren't drift. The default is `metadata.annotations` and `metadata.labels`.
  Setting it replaces the default.
- It needs the API server **at plan time**, to read the kind's schema.

## Do it

Take over the Route with this spec, without deleting it.
