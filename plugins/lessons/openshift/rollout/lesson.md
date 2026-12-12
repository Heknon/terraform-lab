---
title: Green apply, broken app
summary: Make a bad release fail the apply, by waiting for the rollout, judging readiness with a probe, and bounding the wait.
kind: config
stage: failure
minutes: 10
concepts: [rollout-waits, partial-apply]
assumes: [openshift/deploy-app]
sources:
  - target/terraform-provider-kubernetes/kubernetes/resource_kubernetes_deployment_v1.go:214
  - target/terraform/internal/command/apply.go#ApplyCommand
runtime: {timeout: 240}
commands:
  - terraform apply -auto-approve -var image=localhost/kestrel/web:9.9
  - oc get pods -n {ws}-shop
  - oc rollout undo deployment/web -n {ws}-shop
checks:
  - id: readiness
    type: k8s
    title: The pods have a readiness probe
    kind: deployment
    namespace: "{ws}-shop"
    name: web
    expect: {'spec.template.spec.containers[0].readinessProbe': {absent: false}}
    hint: "Without one, a container counts as ready the moment it starts. `readiness_probe { http_get { path = \"/healthz\"  port = 8080 } }` (the app serves `/healthz`)."
  - id: bad-fails
    type: probe
    title: A broken release fails the apply, and a good one then succeeds
    run: |
      if terraform apply -auto-approve -input=false -no-color -var image=localhost/kestrel/web:9.9; then
        echo "BAD RELEASE APPLIED GREEN"; exit 1
      fi
      terraform apply -auto-approve -input=false -no-color && oc rollout status deployment/web -n $WS-shop --timeout=60s
    timeout: 240
    fail: "`terraform apply -var image=localhost/kestrel/web:9.9` (an image that doesn't exist) should fail. Then the default image should apply and roll out."
  - id: clean
    type: plan
    title: The plan is clean
    no_changes: true
hints:
  - "Try it: `terraform apply -auto-approve -var image=localhost/kestrel/web:9.9`. It says complete; `oc get pods` disagrees."
  - "`wait_for_rollout = true` (the default) makes Terraform wait until the new pods are available. Available means ready, so readiness must mean something."
  - "Bound the wait with `timeouts { create = \"60s\"  update = \"60s\" }`; the default is 10 minutes."
---

`terraform apply` succeeding means the **API server accepted** your objects.
For a Deployment that's the start of a rollout, not the end. The new pods
still need to pull an image, start, and pass their checks. If the provider
doesn't wait, a release with a typo in the image tag "applies green", and
nobody finds out until users do.

Three settings make the apply mean something:

- **`wait_for_rollout = true`** (the default on `kubernetes_deployment_v1`):
  Terraform waits until the new ReplicaSet's pods are available.
- **A readiness probe.** Without one, a container is "ready" as soon as its
  process starts. With `readiness_probe { http_get { ... } }`, ready means
  the app answers.
- **`timeouts`**: how long to wait before failing. The default is 10 minutes.

When a rollout times out, the apply fails, **but the Deployment was
updated**. On an update, state now holds the new image; on a create, the
resource is also marked *tainted*, so the next apply replaces it. Meanwhile the cluster
keeps the old pods serving: a rolling update never removes ready pods until
new ones are ready, so users keep the old version.

That's a **partial apply**: Terraform applies resources one by one and never
rolls back what already happened. The fix is the next apply, with a good
image. `oc rollout undo` is the emergency lever, but afterwards the cluster
no longer matches the code: that's drift until the code catches up.

## Do it

The checks apply a nonexistent image (which must fail), then the default
image (which must pass). Make both true.
