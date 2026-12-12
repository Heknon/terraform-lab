---
title: A config change nobody sees
summary: Make a ConfigMap change reach running pods, by putting a hash of the data on the pod template so the Deployment rolls.
kind: config
stage: failure
minutes: 10
concepts: [secrets-config]
assumes: [openshift/deploy-app]
sources:
  - target/terraform-provider-kubernetes/kubernetes/resource_kubernetes_config_map_v1_data.go#resourceKubernetesConfigMapV1Data
runtime: {timeout: 300}
commands:
  - terraform apply -auto-approve -var 'motd=Summer sale'
  - oc exec -n {ws}-shop deploy/web -- cat /var/www/html/motd.txt
  - oc get configmap site -n {ws}-shop -o jsonpath='{.data.motd\.txt}'
checks:
  - id: live
    type: probe
    title: A new message reaches every pod
    run: |
      msg="Probe $(date +%s)"
      terraform apply -auto-approve -input=false -no-color -var "motd=$msg" >/dev/null
      for p in $(oc get pods -n $WS-shop -l app=web --field-selector=status.phase=Running -o name); do
        got=$(oc exec -n $WS-shop $p -- cat /var/www/html/motd.txt)
        echo "$p: $got"
        [ "$got" = "$msg" ] || exit 1
      done
    timeout: 240
    fail: After `terraform apply -var motd=...`, the ConfigMap changed but a running pod still serves the old text.
  - id: back
    type: probe
    title: The default message comes back the same way
    run: |
      terraform apply -auto-approve -input=false -no-color >/dev/null
      for p in $(oc get pods -n $WS-shop -l app=web --field-selector=status.phase=Running -o name); do
        got=$(oc exec -n $WS-shop $p -- cat /var/www/html/motd.txt)
        echo "$p: $got"
        [ "$got" = "Spring sale: free shipping" ] || exit 1
      done
    timeout: 240
  - id: clean
    type: plan
    title: The plan is clean
    no_changes: true
hints:
  - "Try it: apply with `-var 'motd=Summer sale'`, then `cat` the file in a pod. The ConfigMap changed; the file didn't."
  - "A `sub_path` mount is a copy made when the container starts, and it never updates. Plain ConfigMap volumes do update, about a minute later, but only if the app rereads the file. Many apps read config once, at start."
  - "Make the pod template depend on the data: an annotation such as `sha256(jsonencode(kubernetes_config_map_v1.site.data))`. A changed template means a rollout."
---

A Deployment rolls new pods only when its **pod template** changes. A
ConfigMap is a separate object: changing it changes nothing in the template,
so Terraform updates the ConfigMap, the apply is green, and the pods carry on
with what they read when they started.

How stale depends on how the config reaches the container:

| How it's mounted | When the pod sees a change |
|---|---|
| environment variable (`env_from`, `value_from`) | never, until the pod restarts |
| `sub_path` volume mount | never, until the pod restarts |
| whole ConfigMap as a volume | after the kubelet syncs, up to a minute or so, and only if the app rereads the file |

The usual fix makes the template depend on the config: a **hash of the data
as a pod-template annotation**. Terraform computes it at plan time; when the
data changes, the hash changes, the template changes, and the Deployment
rolls. With `wait_for_rollout`, the apply finishes only when every pod runs
with the new config.

```hcl
annotations = {
  "kestrel.io/config-hash" = sha256(jsonencode(kubernetes_config_map_v1.site.data))
}
```

The same works for Secrets. Hash something that changes with the value, not
the value itself, which would end up in the plan.

## Do it

The checks apply a new message, read it in every pod, and then put the
default back.
