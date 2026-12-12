---
title: Helm releases and a failed upgrade
summary: Deploy a local chart with helm_release, and make a bad upgrade roll itself back with atomic, wait and a short timeout.
kind: config
stage: failure
minutes: 12
concepts: [helm-release]
assumes: [openshift/provider-auth]
sources:
  - target/terraform-provider-helm/helm/resource_helm_release.go:123
  - target/terraform-provider-helm/helm/resource_helm_release.go:624
runtime: {timeout: 300}
commands:
  - terraform apply -auto-approve -var image_tag=9.9
  - oc get secrets -n {ws}-shop -l owner=helm -L version,status
  - oc get pods -n {ws}-shop
checks:
  - id: deployed
    type: k8s
    title: The `shop` release is deployed
    kind: secret
    namespace: "{ws}-shop"
    selector: owner=helm,name=shop,status=deployed
    count: 1
    hint: Helm keeps each revision as a Secret labelled `owner=helm`, `name`, `version` and `status`.
  - id: route
    type: http
    title: The chart's Route serves the app
    scheme: https
    host: "shop-{ws}-shop.{apps}"
    contains: Kestrel web 1.1
  - id: rollback
    type: probe
    title: A bad tag fails the apply and leaves the release on a good revision
    run: |
      if terraform apply -auto-approve -input=false -no-color -var image_tag=9.9 >/tmp/bad.txt 2>&1; then
        echo "the bad upgrade applied green"; exit 1
      fi
      latest=$(oc get secrets -n $WS-shop -l owner=helm,name=shop -o json | jq -r '.items | max_by(.metadata.labels.version | tonumber) | .metadata.labels.version + " " + .metadata.labels.status')
      image=$(oc get deployment shop -n $WS-shop -o jsonpath='{.spec.template.spec.containers[0].image}')
      echo "latest revision: $latest; image: $image"
      terraform apply -auto-approve -input=false -no-color >/dev/null 2>&1
      case "$latest" in *" deployed") ;; *) exit 1 ;; esac
      [ "$image" = "localhost/kestrel/web:1.1" ]
    timeout: 280
    fail: "After `-var image_tag=9.9`, the newest revision isn't `deployed`, or the Deployment still points at the bad tag. Without `atomic`, a failed upgrade stays failed."
  - id: clean
    type: plan
    title: The plan is clean
    no_changes: true
hints:
  - "Try the bad tag: `terraform apply -auto-approve -var image_tag=9.9`, then list the release Secrets. The newest revision is `failed`, and the Deployment points at `9.9`."
  - "`wait = true` makes Helm wait until resources are ready, up to `timeout` seconds. On its own, a timeout only marks the release failed."
  - "`atomic = true` rolls back to the last good revision when the upgrade fails; `cleanup_on_fail = true` deletes resources the failed upgrade created."
---

`helm_release` installs or upgrades a chart, the way `helm upgrade --install`
does. Terraform tracks the release; Helm tracks its revisions, as Secrets in
the release's namespace (`sh.helm.release.v1.shop.v3`), labelled with the
revision number and a `status`.

What happens to a bad upgrade depends on three arguments:

| Arguments | Upgrade with a tag that doesn't exist |
|---|---|
| `wait = false` | applies green at once; pods fail to pull afterwards |
| `wait = true` (the default), `timeout` | waits up to `timeout` seconds, fails; the revision is `failed` and the Deployment is left on the bad tag |
| `+ atomic = true` | fails, then **rolls back**: a new revision with the previous values, `deployed` |

Without `atomic`, the Deployment's rolling update usually keeps the old pods
serving, but the release is `failed` and the cluster no longer matches any
revision you'd choose. `atomic` puts it back. `cleanup_on_fail` also deletes
objects that only the failed revision created. The default `timeout` is 300
seconds; set one that matches how long your app takes to become ready.

After a rolled-back apply, Terraform's state may hold the bad value. The next
plan shows the difference, and an apply with the good value converges.

A chart can live next to the config (`chart = "${path.module}/chart"`), as
here, or in a repository (`repository` plus `chart` and `version`). Pin
`version` for a repository chart.

## Do it

Make a failed upgrade roll back on its own. The checks try tag `9.9`, then
the good one.
