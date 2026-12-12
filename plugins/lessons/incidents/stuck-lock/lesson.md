---
title: Nobody can apply
summary: "Terraform says 'Error acquiring the state lock' for everyone since lunch."
kind: incident
stage: capstone
minutes: 10
concepts: [state-locking, remote-state]
assumes: [state/locks]
sources:
  - target/terraform/internal/backend/remote-state/kubernetes/backend.go:56
incident:
  duration_s: 900
  timeline:
    - {at: {min: 45, max: 120}, fault: true, set: {"ci-apply-killed": {}}}
    - {after: 20, set: {"ci-apply:docs-only": {every_s: 120}}}
hints:
  - "Try a plan yourself: `terraform plan -var-file=prod.tfvars`. Read the Lock Info."
  - "The kubernetes backend's lock is a Lease in `tf-state`. `oc get lease -n tf-state -o yaml`."
  - "Find the CI run that took it: `git log --oneline`, then `cat` its log. How does it end?"
quiz:
  questions:
    - id: start
      kind: time
      prompt: When was the lock taken? (to the minute)
      tolerance_s: 90
    - id: holder
      prompt: Who holds the lock?
      options:
        - {id: ci, label: "A CI run that was killed mid-apply, so it never released it"}
        - {id: person, label: "Someone running terraform from a laptop right now"}
        - {id: ttl, label: "Nobody: locks expire after 15 minutes, it's a display bug"}
      answer: ci
      explanation: "The Lease's lock info names the operation (apply), when it started, and the run. That run's CI log ends abruptly: the runner was killed, so Terraform never got to release the lock."
    - id: evidence
      kind: evidence
      prompt: "Show the lock: a command whose output shows who holds it and since when."
      expect_regex: '(OperationTypeApply|lock-info|holderIdentity)'
      hint: The lock is a Lease named after the state Secret, in tf-state.
      explanation: "`app.terraform.io/lock-info` on the Lease holds the ID you'd pass to `terraform force-unlock`."
    - id: safe
      prompt: When is `terraform force-unlock <ID>` safe?
      options:
        - {id: dead, label: "Once you've confirmed the run that holds it is dead (its job is gone, its log ends), and then with exactly that ID"}
        - {id: always, label: "Any time: unlocking can't hurt"}
        - {id: never, label: "Never: delete the state Secret and start over"}
      answer: dead
      explanation: "Unlocking a live run gives you two writers. Unlocking a dead one is routine. Afterwards, plan and read it: the killed apply may have changed some objects without recording them."
    - id: partial
      prompt: The killed run was applying "Turn gift cards off in prod". What's true now?
      options:
        - {id: unknown, label: "Some of its changes may be live and not in state, or in state and not live: the next plan, after unlocking, tells you"}
        - {id: rolledback, label: "Terraform rolled everything back when it was killed"}
        - {id: done, label: "The change is fully applied; only the lock is left"}
      answer: unknown
      explanation: Terraform has no transactions. A killed apply leaves whatever happened up to that moment; refresh and plan show the truth.
---

**From #platform, 13:20:** *"Terraform says 'Error acquiring the state lock'
for everyone since lunch. The lock info names a CI runner. Can someone just
force it free?"*

The investigation console works in a checkout of `kestrel-platform`, as a read-only identity: `git log`, `cat ci/runs/0003.log`, `grep -rn ... ci/runs`, `terraform plan -var-file=prod.tfvars`, `terraform state list`, `oc get`, `oc describe`, `oc logs`, `jq`. Nothing you type there can change the platform.

Press **Start incident**. The answer to "can someone just force it free" is in
the evidence, not in a guess.
