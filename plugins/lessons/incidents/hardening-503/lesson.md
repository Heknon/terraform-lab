---
title: 503s since the security hardening
summary: "shop returns 503 since the security hardening work. Pods are healthy."
kind: incident
stage: capstone
minutes: 12
concepts: [network-policy, module-sources, modules, routes]
assumes: [openshift/network-policy]
sources:
  - target/terraform-provider-kubernetes/kubernetes/resource_kubernetes_network_policy_v1.go#resourceKubernetesNetworkPolicyV1
incident:
  duration_s: 900
  steady_state: {query: "availability:shop:10", label: "shop availability (10 s)"}
  timeline:
    - {at: {min: 60, max: 150}, fault: true, set: {"ci-apply:module-bump": {}}}
hints:
  - "Pods Ready and endpoints populated, but the router gets nothing: what sits between the router and the pods?"
  - "`oc get networkpolicy -n kestrel-shop`, then find which change created them."
  - "Which namespace do the router's pods run in, and what does each policy allow?"
quiz:
  questions:
    - id: start
      kind: time
      prompt: When did the 503s start? (to the minute)
      tolerance_s: 90
    - id: cause
      prompt: Why does the router get no answer?
      options:
        - {id: deny, label: "A default-deny NetworkPolicy now selects the shop's pods, and the only allow rule admits pods from the same namespace, not the router in openshift-ingress"}
        - {id: route, label: "The Route points at the wrong port"}
        - {id: tls, label: "The router's certificate expired"}
      answer: deny
      explanation: "Policies only add allows. `allow-same-namespace` admits kestrel-shop's own pods; the router runs in `openshift-ingress`, so its connections are dropped and it answers 503."
    - id: change
      prompt: Which change brought the policies in?
      options:
        - {id: module, label: "The `modules/project` v1.3.0 bump (SEC-212), applied by CI to every project using the module"}
        - {id: manual, label: "Someone created them with oc"}
        - {id: openshift, label: "An OpenShift update"}
      answer: module
      explanation: "One module change, applied everywhere. A module's changelog is part of the review of every bump."
    - id: evidence
      kind: evidence
      prompt: Show the policies in the shop's project.
      expect_regex: 'default-deny'
      hint: List the NetworkPolicies in kestrel-shop.
      explanation: "The policy list, next to the router's namespace, is the whole explanation."
    - id: fix
      prompt: What's the fix?
      options:
        - {id: allow, label: "modules/project v1.3.1: also allow ingress from namespaces labelled `policy-group.network.openshift.io/ingress`"}
        - {id: remove, label: "Delete the default-deny policy with oc"}
        - {id: revert, label: "Pin every project to v1.2.0 forever"}
      answer: allow
      explanation: "Keep the hardening, add the one allow it forgot. Deleting with oc is drift the next apply undoes."
---

**From #shop-ops, 16:02:** *"shop returns 503 since the security hardening
work landed. Pods are Running and Ready, the Service has endpoints. Is the
router broken?"*

The chart shows the shop's availability through the router.

> [!NOTE]
> NetworkPolicy is enforced by the cluster's network plugin. If the lab's
> plugin doesn't enforce it, the chart stays green; everything else in this
> incident is real, and the questions can still be answered from the repo
> and the cluster.

The investigation console works in a checkout of `kestrel-platform`, as a read-only identity: `git log`, `cat ci/runs/0003.log`, `grep -rn ... ci/runs`, `terraform plan -var-file=prod.tfvars`, `terraform state list`, `oc get`, `oc describe`, `oc logs`, `jq`. Nothing you type there can change the platform.

Press **Start incident**.
