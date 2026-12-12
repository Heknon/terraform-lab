---
title: A project with a quota, and the rollout it blocks
summary: Find why a Deployment in a namespace with a ResourceQuota never gets pods, and fix it with a LimitRange and requests that fit.
kind: config
stage: failure
minutes: 10
concepts: [projects-namespaces, quotas-limits]
assumes: [openshift/deploy-app]
sources:
  - target/terraform-provider-kubernetes/kubernetes/resource_kubernetes_resource_quota_v1.go#resourceKubernetesResourceQuotaV1
  - target/terraform-provider-kubernetes/kubernetes/resource_kubernetes_limit_range_v1.go#resourceKubernetesLimitRangeV1
runtime: {timeout: 240}
commands:
  - oc get events -n {ws}-search --sort-by=.lastTimestamp
  - oc describe quota compute -n {ws}-search
  - oc get replicaset -n {ws}-search
checks:
  - id: available
    type: k8s
    title: Three web pods are available
    kind: deployment
    namespace: "{ws}-search"
    name: web
    expect: {status.availableReplicas: 3}
    events: true
    hint: "Read the ReplicaSet's events: `oc get events -n {ws}-search`. With a quota on requests, every container must declare requests, or get them from a LimitRange."
  - id: limitrange
    type: k8s
    title: The project has a LimitRange with container defaults
    kind: limitrange
    namespace: "{ws}-search"
    expect: {'spec.limits[0].defaultRequest.cpu': {absent: false}}
    hint: "`kubernetes_limit_range_v1` with `limit { type = \"Container\"  default_request = {...}  default = {...} }`."
  - id: clean
    type: plan
    title: The plan is clean
    no_changes: true
hints:
  - "Terraform waits for the Deployment to become available, then times out. The Deployment itself is fine; its pods are never created."
  - "`oc get events` shows `FailedCreate ... must specify requests.cpu`: a quota on `requests.cpu` rejects any pod that doesn't say how much it needs."
  - "Either set `resources { requests = {...}  limits = {...} }` on the container, or add a LimitRange so every container gets defaults. The project rule here wants the LimitRange."
---

An OpenShift **project** is a namespace plus policy. Platform teams put two
objects in every one:

- a **ResourceQuota** caps the project's total: here, 500m CPU and 512Mi of
  memory *requested* across all pods;
- a **LimitRange** sets per-container defaults and bounds.

Once a quota covers `requests.cpu`, the API server rejects any pod that
doesn't declare a CPU request: it can't count what isn't stated. The
Deployment is accepted, but its ReplicaSet can't create pods, and the error is
an **event** on the ReplicaSet (`FailedCreate`), not on anything Terraform
created directly.

From Terraform's side, `kubernetes_deployment_v1` waits for the rollout
(`wait_for_rollout = true` by default) and times out:
*"Waiting for rollout to finish: 0 of 3 updated replicas are available"*. The
starter sets the timeout to 60 s. The default is 10 minutes, which is a long
time to stare at a spinner.

A LimitRange with `default_request` fills in requests for containers that
don't have them, which makes quotas workable for teams that forget. Requests
must still **fit**. Three pods at 200m is 600m, and the third pod is
rejected.

## Do it

Press **Run** and let it time out. Read the events, then make three replicas
fit.
