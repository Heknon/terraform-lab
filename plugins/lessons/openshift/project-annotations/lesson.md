---
title: The plan that never goes clean
summary: Find the annotations OpenShift adds to every namespace, see the plan that would delete them, and tell the provider to leave them alone.
kind: config
stage: failure
minutes: 10
concepts: [projects-namespaces, controller-owned-fields]
assumes: [openshift/provider-auth]
sources:
  - target/terraform-provider-kubernetes/kubernetes/provider.go:198
  - target/openshift-api/security/v1/consts.go#UIDRangeAnnotation
run: terraform plan -input=false
setup:
  run:
    - terraform init -input=false -no-color
    - terraform apply -auto-approve -input=false -no-color
    - for i in $(seq 30); do r=$(oc get namespace $WS-payments -o jsonpath='{.metadata.annotations.openshift\.io/sa\.scc\.uid-range}'); [ -n "$r" ] && break; sleep 1; done; echo "$r" > .lab/uid-range.orig; echo "uid range $r"
  clean: true
commands:
  - oc get namespace {ws}-payments -o yaml
  - terraform plan
checks:
  - id: clean
    type: plan
    title: A plan right after apply is clean
    no_changes: true
    hint: "The plan removes `openshift.io/sa.scc.*` and `security.openshift.io/*` annotations. Tell the provider to ignore them: `ignore_annotations` in the `provider` block takes regular expressions."
  - id: still-managed
    type: probe
    title: Terraform still manages the team annotation
    run: sed -i '/kestrel.io\/team/s/"payments"/"payments-v2"/' main.tf && terraform plan -input=false -no-color 2>&1 | grep -q 'kestrel.io/team.*-> "payments-v2"'
    fail: "After changing `kestrel.io/team` in the configuration, the plan doesn't show it. Ignore only OpenShift's annotations, not the whole map (`ignore_changes = [metadata[0].annotations]` gives up on yours too)."
  - id: uid-range
    type: probe
    title: The namespace kept its UID range
    run: test "$(oc get namespace $WS-payments -o jsonpath='{.metadata.annotations.openshift\.io/sa\.scc\.uid-range}')" = "$(cat ../uid-range.orig)"
    fail: "The namespace's `openshift.io/sa.scc.uid-range` changed: an apply removed it and OpenShift assigned a new range. Pods now run as different UIDs, and files they wrote before belong to someone else. Reset, and fix the plan before applying."
hints:
  - "Run `oc get namespace {ws}-payments -o yaml` and compare `metadata.annotations` with the configuration."
  - "`ignore_annotations = [\"^openshift\\\\.io/sa\\\\.scc\\\\.\", \"^security\\\\.openshift\\\\.io/\"]` in `provider \"kubernetes\"`. Remember to escape dots in a regular expression, and double the backslash inside an HCL string."
  - "Don't apply until the plan is clean. Applying the starter strips the SCC annotations, and OpenShift then gives the project a new UID range."
---

Terraform's plan compares three things: the configuration, the state, and
what the API returns. If the API returns fields the configuration doesn't
mention, the provider has to decide whether they matter. For a map like
`metadata.annotations`, the kubernetes provider manages **the whole map**: a
key in the cluster but not in your config is drift, to be removed.

OpenShift adds annotations to every namespace as soon as it exists:

```yaml
openshift.io/sa.scc.mcs: s0:c27,c19
openshift.io/sa.scc.supplemental-groups: 1000730000/10000
openshift.io/sa.scc.uid-range: 1000730000/10000
security.openshift.io/MinimallySufficientPodSecurityStandard: restricted
```

The `uid-range` is where restricted pods get their user IDs. Remove the
annotation and OpenShift allocates a **new** range. Pods restart with
different UIDs, and files they wrote to volumes are no longer theirs. A plan
that is never clean is not cosmetic: someone eventually applies it.

The provider can ignore keys it doesn't own:

```hcl
provider "kubernetes" {
  ignore_annotations = ["^openshift\\.io/sa\\.scc\\.", "^security\\.openshift\\.io/"]
  ignore_labels      = []   # the same, for labels
}
```

These are regular expressions over annotation keys. They apply to every
resource of this provider. Prefer them to
`lifecycle { ignore_changes = [metadata[0].annotations] }`: that also ignores
the annotations you *do* manage, so a change to `kestrel.io/team` would never
be applied.

From here on, every lesson's provider block starts with these two
expressions.

## Do it

The workspace has `{ws}-payments`, applied. **Run** plans; it is not clean.
Make it clean without losing control of `kestrel.io/team`. Don't apply the
starter.
