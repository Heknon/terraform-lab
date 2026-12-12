---
title: The change that empties a volume
summary: Spot a PVC change that forces replacement, do the part that updates in place, and guard the claim with prevent_destroy.
kind: config
stage: failure
minutes: 10
concepts: [persistent-data, prevent-destroy]
assumes: [openshift/deploy-app]
sources:
  - target/terraform-provider-kubernetes/kubernetes/resource_kubernetes_persistent_volume_claim_v1.go#resourceKubernetesPersistentVolumeClaimV1
  - target/terraform/internal/configs/resource.go:64
runtime: {timeout: 240}
setup:
  run:
    - terraform init -input=false -no-color
    - terraform apply -auto-approve -input=false -no-color
    - >-
      oc run writer -n $WS-orders --restart=Never --image=localhost/kestrel/web:1.0
      --overrides='{"apiVersion":"v1","spec":{"volumes":[{"name":"d","persistentVolumeClaim":{"claimName":"orders"}}],"containers":[{"name":"c","image":"localhost/kestrel/web:1.0","command":["sh","-c","echo 4711 orders > /data/orders.txt"],"volumeMounts":[{"name":"d","mountPath":"/data"}]}]}}'
    - oc wait pod/writer -n $WS-orders --for=jsonpath='{.status.phase}'=Succeeded --timeout=120s
    - oc delete pod writer -n $WS-orders --wait=true
  clean: true
  remember:
    - {kind: persistentvolumeclaim, namespace: "{ws}-orders", name: orders}
commands:
  - terraform plan
  - oc get pvc,pv -n {ws}-orders
checks:
  - id: same-claim
    type: k8s
    title: The orders claim is the original one, now labelled for backup
    kind: persistentvolumeclaim
    namespace: "{ws}-orders"
    name: orders
    same_uid: true
    expect: {'metadata.labels["kestrel.io/backup"]': daily}
    hint: "Read the plan before applying: `must be replaced` next to `metadata.0.name`. A PVC can't be renamed; the new one would get an empty volume."
  - id: data
    type: probe
    title: The orders data is still on the volume
    run: |
      oc delete pod reader -n $WS-orders --ignore-not-found --wait=true >/dev/null
      oc run reader -n $WS-orders --restart=Never --image=localhost/kestrel/web:1.0 --overrides='{"apiVersion":"v1","spec":{"volumes":[{"name":"d","persistentVolumeClaim":{"claimName":"orders"}}],"containers":[{"name":"c","image":"localhost/kestrel/web:1.0","command":["cat","/data/orders.txt"],"volumeMounts":[{"name":"d","mountPath":"/data"}]}]}}' >/dev/null
      oc wait pod/reader -n $WS-orders --for=jsonpath='{.status.phase}'=Succeeded --timeout=90s >/dev/null
      got=$(oc logs reader -n $WS-orders); oc delete pod reader -n $WS-orders --wait=false >/dev/null
      echo "orders.txt: $got"
      [ "$got" = "4711 orders" ]
    timeout: 150
    fail: "`orders.txt` is gone: the claim was replaced, and the new one is on an empty volume."
  - id: guarded
    type: probe
    title: A replacing change is refused at plan time
    run: terraform plan -input=false -no-color -var claim_name=orders-renamed
    exit: nonzero
    output_regex: "Instance cannot be destroyed"
    fail: "`terraform plan -var claim_name=orders-renamed` would replace the claim without complaint. Add `lifecycle { prevent_destroy = true }`."
  - id: clean
    type: plan
    title: The plan is clean
    no_changes: true
hints:
  - "Press **Plan** first. `-/+ destroy and then create replacement`, with `# forces replacement` on the name."
  - "Labels update in place; the name, access modes and storage class force a new claim. Keep `claim_name = \"orders\"` and keep the label."
  - "`lifecycle { prevent_destroy = true }` makes any plan that would destroy the claim fail, including a replacement."
---

Most fields of a PersistentVolumeClaim can't change after creation: the
**name**, `access_modes`, `storage_class_name`, `volume_name`. In the
provider's schema they are `ForceNew`, so Terraform plans a
**replacement**: delete the old claim, create a new one. A new claim binds a
new, empty volume. With a `Delete` reclaim policy the old volume is
destroyed too; with `Retain` it survives as `Released`, unreachable without
an administrator.

```
  # kubernetes_persistent_volume_claim_v1.orders must be replaced
-/+ resource "kubernetes_persistent_volume_claim_v1" "orders" {
      ~ metadata {
          ~ name = "orders" -> "orders-data" # forces replacement
```

That line is easy to miss in a long plan, which is why claims that hold data
get a guard:

```hcl
lifecycle {
  prevent_destroy = true
}
```

Any plan that would destroy the resource, a replacement included, now fails
with *Instance cannot be destroyed*. The guard is in the code, so removing
it is a reviewed change. It doesn't protect against `terraform destroy`
after someone deletes the block, or against deleting the claim with `oc`.

Renaming a claim that holds data is a migration, not an edit: create the new
claim, copy with a Job, switch the app, then retire the old one.

## Do it

Do the safe half of ticket STOR-88, and guard the claim.
