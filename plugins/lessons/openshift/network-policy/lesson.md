---
title: Lock down a project, keep the Route
summary: Add a default-deny NetworkPolicy and the one allow rule that keeps the OpenShift router able to reach the app.
kind: config
stage: failure
minutes: 10
concepts: [network-policy]
assumes: [openshift/deploy-app]
sources:
  - target/terraform-provider-kubernetes/kubernetes/resource_kubernetes_network_policy_v1.go#resourceKubernetesNetworkPolicyV1
runtime: {timeout: 240}
commands:
  - oc get networkpolicy -n {ws}-shop
  - oc get namespace openshift-ingress --show-labels
  - oc run -n {ws}-batch probe --rm -i --restart=Never --image=localhost/kestrel/web:1.0 --command -- curl -s -m 4 -o /dev/null -w '%{http_code}\n' http://web.{ws}-shop/
checks:
  - id: deny
    type: k8s
    title: The shop project denies ingress by default
    kind: networkpolicy
    namespace: "{ws}-shop"
    expect:
      spec.podSelector.matchLabels: {absent: true}
      spec.podSelector.matchExpressions: {absent: true}
      spec.ingress: {absent: true}
      spec.policyTypes: [Ingress]
    hint: "A policy with an empty `pod_selector {}`, `policy_types = [\"Ingress\"]` and no `ingress` rules selects every pod and allows nothing."
  - id: router
    type: http
    title: HTTPS through the router still serves the shop
    scheme: https
    host: "web-{ws}-shop.{apps}"
    contains: Kestrel shop
    retries: 40  # a new Route can take a while to reach the router
    hint: "A 503 after adding the deny policy means the router can't reach the pods. The router runs in `openshift-ingress`; allow from that namespace, on the pods' port (8080, not the Service's 80)."
  - id: neighbours
    type: probe
    title: A pod in the batch project is refused
    run: |
      call() { oc run -n $WS-batch "probe-$RANDOM" --rm -i --restart=Never --image=localhost/kestrel/web:1.0 \
                 --command -- curl -s -m 4 -o /dev/null -w '%{http_code}' "$1" 2>/dev/null | grep -o '^[0-9][0-9][0-9]' | head -1; }
      if [ "$(call http://web.tf-lab-canary:8080/)" = 200 ]; then
        echo "Note: this cluster's network plugin doesn't enforce NetworkPolicy (the lab's deny-all canary answered), so only the policies' content is checked."
        exit 0
      fi
      got=$(call http://web.$WS-shop/)
      echo "batch -> shop: ${got:-no answer}"
      [ "$got" != 200 ]
    timeout: 120
    fail: A pod in `{ws}-batch` reached the shop. An allow rule is wider than it looks; an empty `namespace_selector {}` means *every* namespace.
  - id: scope
    type: probe
    title: No allow rule admits every namespace
    run: |
      oc get networkpolicy -n $WS-shop -o json | jq -e '
        [.items[] | .metadata.name as $n | .spec.ingress[]? |
         select((has("from") | not) or (.from | length == 0) or any(.from[]; . == {} or (.namespaceSelector == {} and (has("podSelector") | not)))) | $n]
        | if length == 0 then true else ("too wide: " + join(", ") | halt_error) end' >/dev/null
    fail: An ingress rule has no `from`, or a `from` with an empty `namespace_selector {}`. Both mean *every* namespace, so the deny-all no longer denies anything. Select the router's namespace by its label.
  - id: pod-port
    type: probe
    title: Allow rules name the pods' port, not the Service's
    run: |
      oc get networkpolicy -n $WS-shop -o json | jq -e '[.items[].spec.ingress[]?.ports[]?.port | tostring] | all(. != "80")' >/dev/null
    fail: A rule allows port 80, the Service's port. NetworkPolicy sees the packet after the Service translated it, on the pod's port (8080), so the router is still refused.
  - id: clean
    type: plan
    title: The plan is clean
    no_changes: true
hints:
  - "Start with the deny-all policy and press **Run**: the Route answers 503. That's the rule doing its job, on the router too."
  - "`oc get namespace openshift-ingress --show-labels`: OpenShift labels it `policy-group.network.openshift.io/ingress`. A `namespace_selector` on that label admits the router and nothing else."
  - "NetworkPolicy ports are the **pod's** port (8080). The Service's port 80 is translated before the policy sees the packet."
---

Without a NetworkPolicy, every pod in the cluster can open a connection to
every other pod. A **NetworkPolicy** selects pods (`pod_selector`). Once any
policy of a type (`Ingress`) selects a pod, that pod accepts only what some
policy allows. Policies only ever add allows; there is no "deny" rule. The
usual baseline is two policies:

1. **deny-all**: `pod_selector {}` (every pod), `policy_types = ["Ingress"]`,
   no rules;
2. **allow** rules for the traffic you actually want.

On OpenShift the traffic you want includes the **router**: its pods run in
`openshift-ingress`, so a deny-all policy also cuts off every Route, and
users get a **503**. OpenShift labels that namespace
`policy-group.network.openshift.io/ingress` so policies can select it. On
clusters where the router uses the host network, the label to allow is
`policy-group.network.openshift.io/host-network`.

```hcl
ingress {
  from {
    namespace_selector {
      match_labels = { "policy-group.network.openshift.io/ingress" = "" }
    }
  }
}
```

Two traps: `namespace_selector {}` (empty) matches **every** namespace, and
`ports` refers to the pod's port, not the Service's.

> [!NOTE]
> NetworkPolicy is enforced by the cluster's network plugin. If the lab's
> plugin doesn't enforce it, the last check says so and grades the policies'
> content instead.

## Do it

Lock down `{ws}-shop`, keep the Route working, and keep `{ws}-batch` out.
