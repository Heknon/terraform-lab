---
title: Staging changes showed up in prod
summary: "prod shop is running the staging image with one replica."
kind: incident
stage: capstone
minutes: 12
concepts: [workspaces, saved-plans, provider-aliases]
assumes: [design/env-layout]
sources:
  - target/terraform/internal/command/workspace_select.go#WorkspaceSelectCommand
incident:
  duration_s: 900
  steady_state: {query: "replicas:shop", label: "shop ready replicas"}
  timeline:
    - {at: {min: 60, max: 150}, fault: true, set: {"ci-apply:wrong-varfile": {}}}
hints:
  - "`oc get deployment web -n kestrel-shop -o jsonpath='{.spec.template.spec.containers[0].image}'`. Which environment runs that tag?"
  - "No commit changed prod.tfvars. Look at the CI runs, including their headers."
  - "`terraform workspace list` and the state Secrets in `tf-state`: which state did that run write?"
quiz:
  questions:
    - id: start
      kind: time
      prompt: When did prod change? (to the minute)
      tolerance_s: 90
    - id: cause
      prompt: How did staging's settings reach prod?
      options:
        - {id: inputs, label: "A release job ran in the `default` (prod) workspace with `-var-file=staging.tfvars`"}
        - {id: image, label: "The 2.0 image was pushed with the wrong tag"}
        - {id: state, label: "The staging and prod states were swapped"}
      answer: inputs
      explanation: "The environment was chosen by two separate inputs, the workspace and the var file, and they disagreed. Nothing in the config could notice."
    - id: evidence
      kind: evidence
      prompt: Show the run that did it.
      expect_regex: 'workspace:\s+default[\s\S]*var-file:\s+staging\.tfvars'
      hint: Every CI log starts with a header naming the workspace and the var file.
      explanation: The CI log header shows both inputs.
    - id: fix
      prompt: Which change makes this mistake impossible, not just less likely?
      options:
        - {id: one, label: "Derive everything from one input: separate `envs/prod` and `envs/staging` root configurations, or pick the var file from `terraform.workspace` inside the config"}
        - {id: review, label: "Ask people to double-check the job's parameters"}
        - {id: lock, label: "Lock the prod state during releases"}
      answer: one
      explanation: "When one value selects both the state and the settings, they can't disagree. Checklists fail on the day someone is in a hurry."
---

**From #shop-ops, 11:15:** *"prod shop is running the 2.0 image with one
replica. 2.0 is staging's release candidate. Did someone promote it?"*

The chart shows the shop's ready replicas in prod.

The investigation console works in a checkout of `kestrel-platform`, as a read-only identity: `git log`, `cat ci/runs/0003.log`, `grep -rn ... ci/runs`, `terraform plan -var-file=prod.tfvars`, `terraform state list`, `oc get`, `oc describe`, `oc logs`, `jq`. Nothing you type there can change the platform.

Press **Start incident**.
