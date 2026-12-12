---
title: Shop went down during a cleanup PR
summary: "shop was down for minutes this afternoon. The only merge was 'remove legacy project'."
kind: incident
stage: capstone
minutes: 15
concepts: [count-vs-for-each, namespace-destroy]
assumes: [core/count-shift]
sources:
  - target/terraform/internal/terraform/eval_count.go#evaluateCountExpression
incident:
  duration_s: 900
  steady_state: {query: "availability:shop:10", label: "shop availability (10 s)"}
  timeline:
    - {at: {min: 60, max: 150}, fault: true, set: {"ci-apply:remove-legacy": {}}}
    - {after: 200, set: {"ci-apply:docs-only": {every_s: 600}}}
hints:
  - "Read the CI log of the cleanup merge in full, not just its last line."
  - "`git show` the cleanup commit: what was removed, and from where in the list?"
  - "Compare `oc get ns kestrel-shop -o jsonpath='{.metadata.creationTimestamp}'` with the time of that CI run."
quiz:
  questions:
    - id: start
      kind: time
      prompt: When did the outage start? (to the minute)
      tolerance_s: 90
    - id: cause
      prompt: Why did removing an empty project take the shop down?
      options:
        - {id: count, label: "Projects are a `count` list: removing the first entry shifted every later index, so Terraform replaced (destroyed and recreated) the shop and payments namespaces"}
        - {id: dependency, label: "The shop depended on the legacy project's resources"}
        - {id: quota, label: "Removing a project changed the cluster quota"}
      answer: count
      explanation: "`project[0]` was legacy, `[1]` shop, `[2]` payments. Without legacy, `[0]` became shop and `[1]` payments: each name change forces replacement, and deleting a namespace deletes everything in it."
    - id: evidence
      kind: evidence
      prompt: Show where Terraform planned to destroy the shop's namespace.
      expect_regex: 'kubernetes_namespace_v1\.project\[[01]\][^\n]*(must be replaced|will be destroyed)'
      hint: The CI run of the cleanup merge printed its plan.
      explanation: '"must be replaced" on a namespace is the line every reviewer should stop at.'
    - id: duration
      prompt: Why did the shop stay down until a later, unrelated CI run?
      options:
        - {id: failed, label: "The cleanup apply destroyed the shop and payments namespaces, then failed to create their replacements while the old ones were still terminating; nothing recreated them until the next apply"}
        - {id: dns, label: "DNS took minutes to update"}
        - {id: image, label: "The image had to be pulled again"}
      answer: failed
      explanation: "The log ends with `Error creating namespace`: the new `kestrel-shop` collided with the old one, still being deleted. The apps inside were gone too, though still in state. The next CI run, a docs change, refreshed, found everything missing, and created it again."
    - id: fix
      prompt: What would have made the cleanup safe?
      options:
        - {id: foreach, label: "`for_each = toset(local.projects)` keyed by name, with `moved` blocks from `project[1]` to `project[\"shop\"]`, and so on"}
        - {id: last, label: "Always add new projects at the end of the list"}
        - {id: target, label: "Apply with `-target` next time"}
      answer: foreach
      explanation: "With keys, removing one entry touches only that entry. `moved` blocks carry the existing objects over without replacing them."
---

**From the incident channel, 15:31:** *"shop was down for several minutes
this afternoon. Payments too. The only merge was 'remove legacy
project', and kestrel-legacy has been empty for months."*

The chart shows the shop's availability through the router.

The investigation console works in a checkout of `kestrel-platform`, as a read-only identity: `git log`, `cat ci/runs/0003.log`, `grep -rn ... ci/runs`, `terraform plan -var-file=prod.tfvars`, `terraform state list`, `oc get`, `oc describe`, `oc logs`, `jq`. Nothing you type there can change the platform.

Press **Start incident**.
