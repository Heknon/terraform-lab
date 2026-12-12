---
title: Hand a project over without deleting it
summary: Stop managing a namespace and its contents with a reviewed `removed` block, so the objects survive and another configuration can adopt them.
kind: config
stage: failure
minutes: 8
concepts: [removed-blocks]
assumes: [state/surgery]
sources:
  - target/terraform/internal/configs/removed.go#decodeRemovedBlock
run: terraform plan -input=false
setup:
  run:
    - terraform init -input=false -no-color
    - terraform apply -auto-approve -input=false -no-color
  clean: true
  remember:
    - {kind: namespace, name: "{ws}-analytics"}
    - {kind: configmap, namespace: "{ws}-analytics", name: dashboards}
commands:
  - terraform apply -auto-approve
  - terraform state list
checks:
  - id: namespace-kept
    type: k8s
    title: "`{ws}-analytics` still exists, the same namespace"
    kind: namespace
    name: "{ws}-analytics"
    same_uid: true
    hint: "Deleting the block makes the next apply destroy the namespace, and everything in it. Use `removed { from = ...  lifecycle { destroy = false } }`."
  - id: configmap-kept
    type: k8s
    title: "`dashboards` still exists"
    kind: configmap
    namespace: "{ws}-analytics"
    name: dashboards
    same_uid: true
    hint: "Each handed-over resource needs its own `removed` block. One you leave out of both the code and the `removed` blocks is planned for destruction."
  - id: forgotten
    type: state
    title: This state no longer holds either
    where: {address: '*analytics*'}
    absent: true
    hint: Apply, once the plan says the objects will be removed from state and not destroyed.
  - id: dashboards-forgotten
    type: state
    title: "`dashboards` is out of state too"
    where: {address: kubernetes_config_map_v1.dashboards}
    absent: true
  - id: in-code
    type: files
    title: The handover is in code, for review
    path: main.tf
    regex: 'removed\s*\{'
    fail: "`terraform state rm` would work, but nobody reviews it, and a teammate with an older checkout would recreate the objects. Write `removed` blocks."
  - id: clean
    type: plan
    title: The plan is clean
    no_changes: true
hints:
  - "Delete the resource blocks and press Run: the plan destroys the namespace. That's what not to apply."
  - "`removed` names the address, not the object: one block per resource, `from = kubernetes_namespace_v1.analytics`."
  - "Removing the namespace from state doesn't cover the ConfigMap inside it; each address needs its own `removed` block."
---

Sometimes an object should outlive your configuration's interest in it. A
team takes over a project, a namespace moves to a GitOps repository, a
database is retired from IaC but kept. Deleting the `resource` block means
**destroy** on the next apply. A namespace destroy takes everything inside it.

Since Terraform 1.7, a **`removed` block** says what to do instead:

```hcl
removed {
  from = kubernetes_namespace_v1.analytics
  lifecycle {
    destroy = false
  }
}
```

The plan shows `will no longer be managed by Terraform` and `will not be
destroyed`. After the apply, the object is out of state and untouched in the
cluster. The new owner adopts it with an `import` block, as in the last
lesson.

`terraform state rm` does the same in one command, but `removed` is better for
shared code: it's in the pull request, a reviewer sees it, and anyone applying
the configuration gets the same result. With `state rm`, a teammate whose
state still lists the resource, but whose code doesn't, would plan a destroy.

`removed` with `destroy = true` (the default) is just an explicit deletion,
useful when a module drops a resource and you want the plan to say so.

## Do it

Hand `{ws}-analytics` and its `dashboards` ConfigMap over. Keep `{ws}-shop`
as it is. **Run** plans; apply from the console when the plan destroys
nothing.
