---
title: "Update or replace: what users see"
summary: Watch the shop's availability through two releases, an image bump and a rename, and see which one Terraform does by destroying first.
kind: experiment
stage: judgment
minutes: 12
concepts: [create-before-destroy, rollout-waits]
assumes: [openshift/deploy-app]
sources:
  - target/terraform/internal/configs/resource.go:63
experiment:
  hypothesis: "The shop stays available (at least 99% of requests in every 10 s window) through both of today's releases."
  steady_state: {backend: traffic, query: "availability:shop:10", label: "shop availability (10 s)", threshold: 0.99, direction: below, interval_s: 2}
  baseline_s: 30
  inject: {"ci-apply:image-bump": {}}
  duration_s: 150
  steps:
    - {at: 110, set: {"ci-apply:rename-deployment": {}}}
  recovery_s: 40
quiz:
  questions:
    - id: outcome
      kind: outcome
      prompt: Did the hypothesis hold?
      options:
        - {id: held, label: "Yes, availability stayed above 99%"}
        - {id: rejected, label: "No, it dropped"}
        - {id: aborted, label: "The experiment was aborted"}
      explanation: The chart is the evidence. Now find out which release did it.
    - id: which
      prompt: Which release caused the drop? The investigation console has the CI logs.
      options:
        - {id: rename, label: "Renaming the Deployment to `storefront`"}
        - {id: image, label: "The 2.0 image release"}
        - {id: both, label: "Both, equally"}
      answer: rename
      explanation: "The image release was an in-place update: a rolling update that waits for new pods to be ready before removing old ones."
    - id: why
      prompt: Why did the rename cause downtime?
      options:
        - {id: replace, label: "A Deployment's name can't change in place, so Terraform replaced it, and by default it destroys the old object before creating the new one"}
        - {id: route, label: "The Route had to be recreated"}
        - {id: pull, label: "The new name needed a new image pull"}
      answer: replace
      explanation: "The CI log shows `-/+ destroy and then create replacement` with `# forces replacement` on `metadata[0].name`. Between the destroy and the new pods becoming ready, the Service had no endpoints."
    - id: fix
      prompt: How would you ship the rename without downtime?
      options:
        - {id: cbd, label: "`lifecycle { create_before_destroy = true }` on the Deployment: the new name can exist alongside the old one, and the Service selects both"}
        - {id: moved, label: "A `moved` block from the old name to the new one"}
        - {id: target, label: "Apply the rename with `-target`"}
      answer: cbd
      explanation: "Create-before-destroy works here because the names differ. `moved` only renames the Terraform address; the Kubernetes object's name still changes, so it's still a replacement."
---

Some changes update an object in place; others need a new object, because
the API won't change that field. Terraform marks those `# forces replacement`
and, by default, **destroys first, then creates**. For a Deployment that
means a window with no pods behind the Service.

This experiment runs two releases on kestrel's production shop through the
CI bot, while the lab requests the shop's Route every second:

1. **baseline** (30 s), then the **2.0 image release**;
2. 80 s later, a **rename** of the shop's Deployment to `storefront`, for a
   naming standard;
3. **recovery** (40 s).

**Hypothesis:** the shop stays available through both.

Press **Start experiment** and watch the chart. Afterwards, read the two CI
logs in the investigation console (`git log --oneline`, then
`cat ci/runs/NNNN.log`).
