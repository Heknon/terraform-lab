---
title: Deploy an app behind a Route
summary: Add the Service and the Route that make a Deployment reachable through the OpenShift router over HTTPS.
kind: config
stage: happy
minutes: 12
concepts: [routes, rollout-waits]
assumes: [openshift/provider-auth, openshift/project-annotations]
sources:
  - target/openshift-api/route/v1/types.go#RouteSpec
  - target/openshift-api/route/v1/types.go:347
checks:
  - id: deployment
    type: k8s
    title: Two web pods are available
    kind: deployment
    namespace: "{ws}-shop"
    name: web
    expect: {status.availableReplicas: 2}
    events: true
  - id: route
    type: k8s
    title: The router admitted the Route
    kind: route
    namespace: "{ws}-shop"
    name: web
    expect:
      "status.ingress[0].conditions[0].status": "True"
      "spec.tls.termination": edge
    hint: Create the Route with `kubernetes_manifest`; give it `spec.to` (the Service) and `spec.tls.termination = "edge"`.
  - id: https
    type: http
    title: HTTPS through the router serves the shop
    scheme: https
    host: "web-{ws}-shop.{apps}"
    contains: Kestrel shop
    retries: 40  # a new Route can take a while to reach the router
    hint: A 503 means the router found no ready endpoint. `spec.port.targetPort` names a port of the Service, by name or number.
  - id: clean
    type: plan
    title: A second plan is clean
    no_changes: true
hints:
  - "A Service maps its own `port` to the pods' `target_port`. The pods listen on 8080; the Service can expose 80."
  - "There is no typed `kubernetes_route` resource: OpenShift kinds go through `kubernetes_manifest`, whose `manifest` is the object as HCL, with camelCase keys exactly as in YAML."
  - "`port = { targetPort = \"http\" }` names the Service port, so the Route keeps working if the numbers change."
---

OpenShift serves HTTP traffic through its **router** (HAProxy). A **Route** tells the
router: requests for this host go to that Service. Without `spec.host`, OpenShift picks
`<route>-<namespace>.<apps domain>`, here `web-{ws}-shop.{apps}`, which the router's
wildcard certificate covers.

Routes are not part of Kubernetes, so the provider has no typed resource for them. Use
`kubernetes_manifest`, which sends any object as server-side apply:

```hcl
resource "kubernetes_manifest" "route" {
  manifest = {
    apiVersion = "route.openshift.io/v1"
    kind       = "Route"
    metadata   = { name = "web", namespace = "..." }
    spec       = { to = { kind = "Service", name = "web" } }
  }
}
```

`kubernetes_manifest` contacts the API server at *plan* time, to read the kind's schema,
so the provider must be able to connect before anything exists. Typed resources like
`kubernetes_deployment_v1` only need the cluster at apply time.

**Edge TLS** means the router terminates HTTPS and forwards plain HTTP to the pods;
`insecureEdgeTerminationPolicy = "Redirect"` sends `http://` visitors to `https://`.

Notice also that `kubernetes_deployment_v1` waits until the rollout finishes
(`wait_for_rollout` defaults to true). A green apply therefore means the pods are
available, not only that the API server accepted the object.

## Do it

Add the Service and the Route, then press **Run**. Open the URL from the `url` output:
`curl` works from the console too, with `--resolve` to the router.
