---
title: The image that wants root
summary: Read why OpenShift refuses a pod that asks for root, and fix it either by running as an arbitrary UID or by granting a ServiceAccount the nonroot-v2 SCC.
kind: config
stage: failure
minutes: 12
concepts: [scc-admission, rbac, data-sources]
assumes: [openshift/deploy-app]
sources:
  - target/openshift-api/security/v1/types.go#SecurityContextConstraints
  - target/terraform-provider-kubernetes/kubernetes/resource_kubernetes_role_binding_v1.go#resourceKubernetesRoleBindingV1
runtime: {timeout: 240}
commands:
  - oc get events -n {ws}-reports --sort-by=.lastTimestamp
  - oc get pods -n {ws}-reports -o custom-columns=NAME:.metadata.name,SCC:.metadata.annotations.openshift\.io/scc,UID:.spec.containers[0].securityContext.runAsUser
  - oc describe scc nonroot-v2
checks:
  - id: running
    type: k8s
    title: Two report pods are available
    kind: deployment
    namespace: "{ws}-reports"
    name: reports
    expect: {status.availableReplicas: 2}
    events: true
    hint: "`oc get events -n {ws}-reports`: *unable to validate against any security context constraint ... runAsUser: Invalid value: 0*."
  - id: not-root
    type: k8s
    title: The pods were admitted by a non-root SCC
    kind: pod
    namespace: "{ws}-reports"
    selector: app=reports
    expect: {'metadata.annotations["openshift.io/scc"]': {in: [restricted-v2, nonroot-v2]}}
    count: {min: 2}
  - id: consistent
    type: probe
    title: The UID matches the SCC
    run: |
      for p in $(oc get pods -n $WS-reports -l app=reports -o name); do
        scc=$(oc get $p -n $WS-reports -o jsonpath='{.metadata.annotations.openshift\.io/scc}')
        uid=$(oc exec -n $WS-reports $p -- id -u)
        echo "$p scc=$scc uid=$uid"
        [ "$uid" != 0 ] || exit 1
        if [ "$scc" = nonroot-v2 ]; then [ "$uid" -lt 1000000000 ] || exit 1; fi
      done
    fail: A pod runs as root, or claims nonroot-v2 while using a project-range UID.
hints:
  - "The pod is never created, so look at the ReplicaSet's events, not the pod's."
  - "`restricted-v2`, the default SCC, runs each pod as a UID from the project's range and refuses `runAsUser: 0`. The httpd image works with any UID, so the simplest fix is to stop asking for root."
  - "If you need a fixed non-root UID, grant a ServiceAccount the ClusterRole `system:openshift:scc:nonroot-v2` with a RoleBinding, set `service_account_name`, and `run_as_user = 1001`."
---

Kubernetes leaves "who may run as root?" to admission plugins. OpenShift
answers with **SecurityContextConstraints (SCCs)**. Every pod is checked
against the SCCs that its ServiceAccount, or the user creating it, may
`use`, and is admitted by the first one that allows it.

| SCC | UID | Who gets it |
|---|---|---|
| `restricted-v2` | a UID from the project's range (the `uid-range` annotation from earlier); no root | every authenticated ServiceAccount |
| `nonroot-v2` | any non-zero UID the pod asks for | only who is granted it |
| `anyuid`, `privileged` | anything, root included | administrators decide |

The pod gets the SCC it was admitted under in its
`openshift.io/scc` annotation.

A pod that asks for `runAsUser: 0` matches no SCC its ServiceAccount may use.
The ReplicaSet's create fails with *"unable to validate against any security
context constraint"*. Terraform sees a rollout that never finishes.

Two honest fixes:

1. **Run as any UID.** Most images that "need root" don't. Images built for
   OpenShift (such as UBI's) only need group-writable directories. Remove
   the `runAsUser` and `restricted-v2` assigns a UID.
2. **A fixed non-root UID.** When files must always belong to UID 1001,
   create a ServiceAccount, bind it to `system:openshift:scc:nonroot-v2` with
   a RoleBinding, and run as 1001.

Granting `anyuid` to make an error go away is the wrong fix: it lets the
pod run as root.

The solution also uses a **data source**, `data "kubernetes_service_account_v1"`,
to read the namespace's `default` ServiceAccount. A data source reads
something Terraform doesn't manage.

## Do it

Get two pods running, admitted by a non-root SCC.
