---
title: Connect to the cluster, then a second context
summary: Point the kubernetes provider at a kubeconfig context, and add an aliased provider for a second identity that owns a different namespace.
kind: config
stage: failure
minutes: 10
concepts: [k8s-provider-auth, provider-aliases]
assumes: [core/first-apply]
sources:
  - target/terraform-provider-kubernetes/kubernetes/provider.go:97
  - target/terraform-provider-kubernetes/kubernetes/provider.go:104
setup:
  lab:
    - oc delete namespace team-{ws} --ignore-not-found --wait=true --timeout=90s
    - oc create namespace team-{ws} && oc label namespace team-{ws} tf-lab/ws={ws}
    - oc create serviceaccount deployer -n team-{ws}
    - oc create rolebinding deployer-admin --clusterrole=admin --serviceaccount=team-{ws}:deployer -n team-{ws}
    - oc delete clusterrolebinding tf-lab-crd-read-{ws} --ignore-not-found && oc create clusterrolebinding tf-lab-crd-read-{ws} --clusterrole=tf-lab-crd-reader --serviceaccount=team-{ws}:deployer && oc label clusterrolebinding tf-lab-crd-read-{ws} tf-lab/ws={ws}
    - mkdir -p kube && cp .lab/kubeconfig kube/config && chmod 600 kube/config
    - oc config --kubeconfig=kube/config set-credentials team-deployer --token="$(oc create token deployer -n team-{ws} --duration=24h)"
    - oc config --kubeconfig=kube/config set-context team --cluster=lab --user=team-deployer --namespace=team-{ws}
commands:
  - oc config get-contexts --kubeconfig=kube/config
  - oc auth can-i create configmaps -n team-{ws}
  - oc --context=team --kubeconfig=kube/config auth can-i create configmaps -n team-{ws}
checks:
  - id: own
    type: k8s
    title: Your identity created `{ws}-web` and its ConfigMap
    kind: configmap
    namespace: "{ws}-web"
    name: settings
    expect: {data.log_level: info}
    hint: "Only your own identity may create `{ws}-web`. Keep the default provider on context `lab`, and add the deployer as a second configuration with an `alias`."
  - id: release
    type: k8s
    title: The deployer created `release` in `team-{ws}`
    kind: configmap
    namespace: "team-{ws}"
    name: release
    expect: {data.version: 1.4.2}
    hint: "Your identity is forbidden in `team-{ws}`. Add `provider \"kubernetes\" { alias = \"team\" ... config_context = \"team\" }` and set `provider = kubernetes.team` on the resource."
  - id: notes
    type: k8s
    title: The deployer created `notes` with `kubernetes_manifest` too
    kind: configmap
    namespace: "team-{ws}"
    name: notes
    expect: {data.owner: team}
    hint: "`kubernetes_manifest` takes `provider = kubernetes.team` like any resource."
hints:
  - "`oc config get-contexts --kubeconfig=kube/config` lists the contexts. `lab` is you; `team` is the deployer."
  - "Without an `alias`, a second `provider \"kubernetes\"` block is a duplicate. With one, resources choose it by `provider = kubernetes.team`."
  - "Run the `oc auth can-i` commands: one identity can write to `team-{ws}`, the other can't. The apply error says which policy refused."
---

The kubernetes provider needs to know **where** the API server is and **who**
you are. It reads that the same way `oc` does, from a kubeconfig:

```hcl
provider "kubernetes" {
  config_path    = "${path.module}/kube/config"
  config_context = "lab"
}
```

A kubeconfig holds clusters, users (tokens or certificates) and **contexts**,
each pairing a cluster with a user. `config_context` picks one. Without these
arguments, the provider falls back to `KUBE_CONFIG_PATH`. It doesn't read
`KUBECONFIG` the way `oc` does, which surprises people. In CI you often pass
`host`, `token` and `cluster_ca_certificate` directly instead.

One provider block is one identity on one cluster. When a configuration
needs two identities, two clusters, or two regions, give the second block an
**alias** and point resources at it:

```hcl
provider "kubernetes" {
  alias          = "team"
  config_path    = "${path.module}/kube/config"
  config_context = "team"
}

resource "kubernetes_config_map_v1" "release" {
  provider = kubernetes.team
  ...
}
```

Your workspace identity may change namespaces named `{ws}-*` and nothing else.
The lab created `team-{ws}`, owned by a ServiceAccount called `deployer`, and
added a `team` context for it to `kube/config`. Writes to `team-{ws}` with your
identity are refused by an admission policy. Writes with the deployer's are
allowed.

Typed resources such as `kubernetes_config_map_v1` and `kubernetes_manifest`
both go through the same provider configuration. `kubernetes_manifest` asks
more of it:

- It contacts the API server during **plan**, so a broken provider
  configuration fails the plan, not just the apply.
- To find a kind's schema, it lists the cluster's CustomResourceDefinitions,
  even for a plain ConfigMap. An identity that can only use its own
  namespace fails with *"cannot list resource customresourcedefinitions ...
  at the cluster scope"*. Whoever sets up a deploy identity must also grant
  it cluster-wide read access to CRDs. Here the lab has done that for
  `deployer`.

## Do it

Press **Run** and read the error. Then add the `team` provider and use it for
the two resources in `team-{ws}`.

When everything applies, press Run once more and look at the plan for
`{ws}-web`: something wants to change the namespace you just created. That's
the next lesson.
