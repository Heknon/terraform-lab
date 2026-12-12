---
title: Terraform versus the autoscaler
summary: Stop every apply from resetting the replica count an autoscaler chose, with ignore_changes on one field and nothing more.
kind: config
stage: failure
minutes: 8
concepts: [replicas-vs-hpa, ignore-changes]
assumes: [openshift/deploy-app]
sources:
  - target/terraform-provider-kubernetes/kubernetes/resource_kubernetes_horizontal_pod_autoscaler_v2.go#resourceKubernetesHorizontalPodAutoscalerV2
  - target/terraform/internal/configs/resource.go:66
runtime: {timeout: 240}
commands:
  - oc scale deployment web -n {ws}-shop --replicas=4
  - terraform plan
  - oc get hpa,deployment -n {ws}-shop
checks:
  - id: hpa
    type: k8s
    title: The autoscaler targets the Deployment
    kind: horizontalpodautoscaler
    namespace: "{ws}-shop"
    name: web
    expect: {spec.scaleTargetRef.name: web, spec.maxReplicas: 6}
  - id: scaled
    type: probe
    title: After a scale-up, plan is clean and apply keeps 4 pods
    run: |
      oc scale deployment web -n $WS-shop --replicas=4 >/dev/null
      terraform plan -input=false -no-color -detailed-exitcode >/tmp/plan.txt; code=$?
      if [ $code -ne 0 ]; then grep -E 'replicas|~|#' /tmp/plan.txt | head -8; exit 1; fi
      terraform apply -auto-approve -input=false -no-color >/dev/null
      n=$(oc get deployment web -n $WS-shop -o jsonpath='{.spec.replicas}')
      echo "replicas after apply: $n"
      [ "$n" = 4 ]
    timeout: 180
    fail: "With the autoscaler at 4 pods (simulated with `oc scale`), the plan wants `replicas = \"4\" -> \"2\"`, and an apply would undo the scale-up."
  - id: image
    type: plan
    title: An image change is still planned
    vars: {image: "localhost/kestrel/web:2.0"}
    where: {address: kubernetes_deployment_v1.web, action: update}
    count: 1
    hint: Ignore only `spec[0].replicas`. Ignoring all of `spec`, or `all`, hides real changes too.
  - id: clean
    type: plan
    title: The plan is clean
    no_changes: true
hints:
  - "The lab has no metrics server, so the autoscaler won't scale by itself here. `oc scale deployment web --replicas=4` does what it would."
  - "Terraform's `replicas` and the autoscaler both write `spec.replicas`. Whoever writes last wins, and Terraform writes on every apply."
  - "`lifecycle { ignore_changes = [spec[0].replicas] }` keeps the value for creation and stops comparing it afterwards."
---

A **HorizontalPodAutoscaler** watches load and writes the Deployment's
`spec.replicas`. Terraform also writes `spec.replicas`, from the config. Two
owners, one field: every plan sees "drift" (`replicas = "4" -> "2"`) and
every apply scales the app back down, often at the busiest moment, because
that's when the autoscaler had scaled it up.

`lifecycle { ignore_changes = [...] }` tells Terraform to stop comparing
named attributes after creation. The value is still used when the resource is
created.

```hcl
lifecycle {
  ignore_changes = [spec[0].replicas]
}
```

The path follows the provider's schema: `spec` is a block list, so it's
`spec[0]`. Keep it narrow. `ignore_changes = all`, or `[spec]`, would also
hide an image change, and Terraform would stop deploying.

Another option is to leave `replicas` out entirely. On
`kubernetes_deployment_v1` it's optional and computed, so an unset value
isn't compared, but a new Deployment then starts at one replica.

## Do it

Make the autoscaler and Terraform stop fighting. The checks scale to 4 the
way the autoscaler would, then plan and apply.
