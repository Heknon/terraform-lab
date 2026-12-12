---
title: Capacity drops every time CI runs
summary: "Every pipeline run, shop's latency spikes for a few minutes. CI only changes docs."
kind: incident
stage: capstone
minutes: 12
concepts: [replicas-vs-hpa, drift, gitops-boundary]
assumes: [openshift/hpa]
sources:
  - target/terraform-provider-kubernetes/kubernetes/resource_kubernetes_horizontal_pod_autoscaler_v2.go#resourceKubernetesHorizontalPodAutoscalerV2
incident:
  duration_s: 900
  steady_state: {query: "replicas:shop", label: "shop ready replicas"}
  timeline:
    - {at: {min: 45, max: 120}, set: {"oc-create:hpa-shop": {max: 6, every_s: 20}}}
    - {after: 60, fault: true, set: {"ci-apply:docs-only": {every_s: 100}}}
hints:
  - "The chart shows ready replicas. What's in the shop project besides the Deployment? `oc get hpa,deployment -n kestrel-shop`."
  - "Is that autoscaler in the repository? `git grep -n autoscaler`."
  - "Run `terraform plan -var-file=prod.tfvars` while the shop is scaled up, and read what it would change."
quiz:
  questions:
    - id: start
      kind: time
      prompt: When did the first capacity drop happen? (to the minute)
      tolerance_s: 90
    - id: cause
      prompt: What drops the replica count?
      options:
        - {id: tf, label: "Every CI apply sets `replicas` back to 2, the value in the repo, undoing the autoscaler"}
        - {id: hpa, label: "The autoscaler is misconfigured and scales down by itself"}
        - {id: crash, label: "Pods crash during each deploy"}
      answer: tf
      explanation: "Terraform and the HPA both write `spec.replicas`. Terraform writes on every apply, even a docs-only one, because the plan always includes resources whose live state differs from the code."
    - id: origin
      prompt: Where did the autoscaler come from?
      options:
        - {id: oc, label: "Someone created it with `oc autoscale`; it isn't in the repository"}
        - {id: module, label: "modules/app creates it"}
        - {id: operator, label: "OpenShift creates one for every Deployment"}
      answer: oc
      explanation: "`git grep autoscal` finds nothing, and the HPA's `managedFields` show it wasn't Terraform. An object outside the repo changing a field inside it is the classic two-owner fight."
    - id: evidence
      kind: evidence
      prompt: Show the plan that would cut capacity.
      expect_regex: 'replicas\s*=\s*"?[3-9]"?\s*->\s*"?2"?'
      must_match: 'terraform\s+plan'
      hint: "Run the plan while the shop is scaled up, with prod's var file. If it says the state is locked, CI is running: try again in a few seconds."
      explanation: The plan shows exactly what the next CI run will do.
    - id: fix
      prompt: What's the lasting fix?
      options:
        - {id: ignore, label: "Bring the HPA into the repo and add `ignore_changes = [spec[0].replicas]` to the Deployment"}
        - {id: bump, label: "Set `replicas = 6` in prod.tfvars"}
        - {id: stop, label: "Stop running CI on docs-only changes"}
      answer: ignore
      explanation: "One owner per field: the autoscaler owns the count, Terraform owns everything else. A bigger fixed number wastes capacity at night and still fights the HPA; skipping CI only delays the next reset."
---

**From #shop-ops, 14:05:** *"Every pipeline run, shop's latency spikes for a
few minutes, then recovers. CI only changes docs today. Is the runner
starving the cluster?"*

The chart shows the shop's ready replicas.

The investigation console works in a checkout of `kestrel-platform`, as a read-only identity: `git log`, `cat ci/runs/0003.log`, `grep -rn ... ci/runs`, `terraform plan -var-file=prod.tfvars`, `terraform state list`, `oc get`, `oc describe`, `oc logs`, `jq`. Nothing you type there can change the platform.

Press **Start incident**, watch a while, then investigate.
