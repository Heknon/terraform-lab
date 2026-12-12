---
title: Payments can't read its files
summary: "Payments pods crash with Permission denied on /data since this morning. Nobody deployed payments."
kind: incident
stage: capstone
minutes: 15
concepts: [projects-namespaces, controller-owned-fields, scc-admission]
assumes: [openshift/project-annotations]
sources:
  - target/openshift-api/security/v1/consts.go#UIDRangeAnnotation
incident:
  duration_s: 900
  steady_state: {query: "availability:payments:10", label: "payments availability (10 s)"}
  timeline:
    - {at: {min: 60, max: 180}, fault: true, set: {"ci-apply:namespace-labels": {}}}
    - {after: 40, set: {"pod-restart:payments": {}}}
hints:
  - "Start from the pod: `oc logs -n kestrel-payments deploy/web` and `oc get pods -n kestrel-payments -o yaml | grep -i runAsUser`."
  - "Who owns the ledger file, and which UID does the pod run as now? Compare with the namespace's `openshift.io/sa.scc.uid-range` annotation."
  - "Nobody touched payments, but CI ran. Read every CI log since this morning, not only the commit titles."
quiz:
  questions:
    - id: start
      kind: time
      prompt: When did the change that broke payments reach the cluster? (to the minute)
      tolerance_s: 90
      hint: Payments failed when its pod restarted, but the cause landed earlier. Look at when CI applied.
    - id: cause
      prompt: Why does the new payments pod get Permission denied?
      options:
        - {id: uid, label: "It runs as a UID from a new range, and the ledger file belongs to the old UID"}
        - {id: full, label: "The volume is full"}
        - {id: image, label: "A new image runs as a different user"}
        - {id: readonly, label: "The volume was remounted read-only"}
      answer: uid
      explanation: "restricted-v2 runs each pod as the first UID of the namespace's `openshift.io/sa.scc.uid-range`. The range changed, the pod restarted as a new UID, and files written by the old one are read-only to it."
    - id: change
      prompt: Which change made OpenShift assign a new UID range?
      options:
        - {id: labels, label: "\"Label namespaces with their cost center\": its provider tidy-up dropped `ignore_annotations`, so the apply removed OpenShift's SCC annotations from every namespace"}
        - {id: label-only, label: "Adding a label to a namespace always assigns a new range"}
        - {id: person, label: "Someone edited the payments namespace by hand"}
      answer: labels
      explanation: "The namespace config sets `annotations`, so Terraform manages that whole map. Without `ignore_annotations`, the apply removed the `openshift.io/sa.scc.*` annotations, and OpenShift allocated a fresh range. The CI log shows `- \"openshift.io/sa.scc.uid-range\" = ... -> null`."
    - id: evidence
      kind: evidence
      prompt: "Show it: a command whose output proves Terraform removed the UID range annotation."
      expect_regex: 'openshift\.io/sa\.scc\.uid-range"?\s*=\s*"[0-9]+/[0-9]+"\s*->\s*null'
      hint: "The CI logs are in `ci/runs/`: `grep -rn uid-range ci/runs` searches them all (the console doesn't expand `*`)."
      explanation: The CI log of that run shows the annotation removed. That's the line to put in the incident report.
    - id: fix
      prompt: What fixes it, and keeps it fixed?
      options:
        - {id: both, label: "Restore `ignore_annotations` for OpenShift's annotations, then repair the data's ownership (a one-off Job, or an fsGroup the files share)"}
        - {id: revert, label: "Revert the labels commit; the old range comes back"}
        - {id: anyuid, label: "Grant payments the anyuid SCC and run as root"}
      answer: both
      explanation: "Reverting doesn't bring the old range back: OpenShift allocates a new one. Stop Terraform from managing the annotations, then make the files readable by the new UID. Running as root hides the problem and widens every future one."
---

**From the on-call channel, 10:42:** *"payments pods crash with Permission
denied on /data since this morning. Nobody deployed payments. The image
hasn't changed in weeks."*

Payments writes a ledger to a volume before it starts serving. The traffic
chart shows payments' availability through the router.

The investigation console works in a checkout of `kestrel-platform`, as a read-only identity: `git log`, `cat ci/runs/0003.log`, `terraform plan -var-file=prod.tfvars`, `terraform state list`, `oc get`, `oc describe`, `oc logs`, `jq`. Nothing you type there can change the platform.

Press **Start incident**. Everything is healthy at first; the fault arrives
at a random time in the first few minutes. Find out what happened and answer
the questions while it runs.
