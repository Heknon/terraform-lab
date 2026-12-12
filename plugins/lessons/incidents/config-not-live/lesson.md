---
title: Yesterday's config change isn't live
summary: "We changed shop's FEATURE_FLAGS yesterday; the app still serves the old value."
kind: incident
stage: capstone
minutes: 10
concepts: [secrets-config, helm-drift]
assumes: [openshift/config-rollout]
sources:
  - target/terraform-provider-kubernetes/kubernetes/resource_kubernetes_config_map_v1_data.go#resourceKubernetesConfigMapV1Data
incident:
  duration_s: 600
  timeline:
    - {at: {min: 45, max: 120}, fault: true, set: {"ci-apply:configmap-only": {}}}
hints:
  - "Did the change reach the cluster? `oc get configmap web-config -n kestrel-shop -o yaml`."
  - "How do the pods get FEATURE_FLAGS? Read the Deployment's container spec."
  - "When did the running pods start, compared with the CI run? `oc get pods -n kestrel-shop -o wide` and `.status.startTime`."
quiz:
  questions:
    - id: start
      kind: time
      prompt: When did the ConfigMap change? (to the minute)
      tolerance_s: 90
    - id: reached
      kind: evidence
      prompt: Show that the new value is in the cluster.
      expect_regex: 'checkout-v2=on'
      hint: The value is in the ConfigMap the Deployment reads.
      explanation: The ConfigMap has the new value. The apply worked.
    - id: cause
      prompt: Why do the pods still use the old value?
      options:
        - {id: env, label: "FEATURE_FLAGS comes in through `env_from`, read once when a container starts; the ConfigMap changed but the pod template didn't, so nothing restarted"}
        - {id: cache, label: "The router caches responses"}
        - {id: failed, label: "The apply failed half-way"}
      answer: env
      explanation: "Environment variables are fixed at container start. A ConfigMap change doesn't touch the Deployment's template, so no rollout happens."
    - id: proof
      prompt: Which observation proves it?
      options:
        - {id: start, label: "The pods' `startTime` is earlier than the CI run that changed the ConfigMap"}
        - {id: events, label: "There are no events in the namespace"}
        - {id: image, label: "The image tag is unchanged"}
      answer: start
      explanation: A pod that started before the change can't have read it.
    - id: fix
      prompt: What makes the next config change go live by itself?
      options:
        - {id: hash, label: "A pod-template annotation with a hash of the ConfigMap's data, so a data change rolls the Deployment"}
        - {id: restart, label: "`oc rollout restart` after every config change"}
        - {id: volume, label: "Nothing can; config changes always need a manual restart"}
      answer: hash
      explanation: "The hash makes the template depend on the data. A manual restart works today and is forgotten next week."
---

**From #shop-ops, 09:30:** *"We turned checkout-v2 on in prod yesterday. The
pipeline was green. The app still behaves as if it's off."*

The investigation console works in a checkout of `kestrel-platform`, as a read-only identity: `git log`, `cat ci/runs/0003.log`, `grep -rn ... ci/runs`, `terraform plan -var-file=prod.tfvars`, `terraform state list`, `oc get`, `oc describe`, `oc logs`, `jq`. Nothing you type there can change the platform.

Press **Start incident**.
