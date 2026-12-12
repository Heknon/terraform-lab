---
title: A stuck lock
summary: Diagnose "Error acquiring the state lock" left by a killed apply, check that nobody is still running, and release the lock safely.
kind: task
stage: failure
minutes: 8
concepts: [state-locking]
assumes: [state/kubernetes-backend]
sources:
  - target/terraform/internal/states/statemgr/locker.go#Locker
  - target/terraform/internal/command/unlock.go#UnlockCommand
setup:
  run:
    - oc create namespace $WS-state
    - terraform init -input=false -no-color -backend-config="namespace=$WS-state"
    - terraform apply -auto-approve -input=false -no-color
    - echo "CI job 4711 starts an apply, and the runner is killed 8 seconds in"; timeout -s KILL 8 terraform apply -auto-approve -input=false -no-color -var slow=true || true
  clean: true
commands:
  - terraform plan
  - oc get lease -n {ws}-state -o yaml
  - terraform force-unlock <ID>
checks:
  - id: released
    type: k8s
    title: The lock Lease has no holder
    kind: lease
    namespace: "{ws}-state"
    name: lock-tfstate-default-shop
    expect: {spec.holderIdentity: {absent: true}}
    hint: "`terraform force-unlock <ID>` releases it. The ID is in the error message, and in the Lease's `spec.holderIdentity`."
  - id: looked
    type: console
    title: You read the lock's owner before releasing it
    regex: terraform force-unlock
    before: (oc|kubectl) (get|describe) lease|terraform (plan|apply)
    hint_order: "Before releasing a lock, read who holds it and since when: `oc get lease -n {ws}-state -o yaml` (the `lock-info` annotation), or the error from `terraform plan`."
  - id: shipped
    type: k8s
    title: "The `release` ConfigMap is applied"
    kind: configmap
    namespace: "{ws}-shop"
    name: release
    expect: {data.version: 2.3.0}
    hint: "Releasing the lock is half the job: apply, so `release` ships."
  - id: clean
    type: plan
    title: The plan is clean
    no_changes: true
hints:
  - "Run `terraform plan` and read the whole error: Lock Info has an ID, who took it, when, and for which operation."
  - "The kubernetes backend locks with a Lease named `lock-tfstate-default-shop`. Its `app.terraform.io/lock-info` annotation holds the same details."
  - "The lock is from a CI job that was killed: it can't still be running. Only then is `terraform force-unlock` safe."
---

With a remote backend, every command that writes state takes a **lock**
first. Two applies at once would each read the state, change different things,
and write back. The second write would erase the first one's record.

Terraform releases the lock when the command ends, including on Ctrl-C. It
can't release it when the process dies outright: `kill -9`, an OOM kill, a CI
runner that vanishes. The lock then stays, and everyone else gets:

```text
Error: Error acquiring the state lock
Lock Info:
  ID:        b6e47a33-...
  Operation: OperationTypeApply
  Who:       runner@ci-4711
  Created:   2026-12-12 08:44:04 UTC
```

This command removes it:

```
terraform force-unlock <ID>
```

**Never as a reflex.** If that apply is still running somewhere, you now have
two writers. Check first:

1. **Who and when.** Does the `Who` and `Created` match a run you can find?
2. **Is it still running?** The CI job's status, the person's terminal. A
   lock minutes old on a long apply is probably just someone working.
3. Only for a run that is certainly dead: release it, with that exact ID.

A run killed mid-apply may have changed some objects without recording them.
Plan after releasing the lock and read it before you apply.

`-lock=false` skips locking for one command. It's fine for a read-only plan
nobody will apply, and dangerous for anything that writes.

## Do it

CI job 4711 was killed in the middle of an apply. You need to ship the
`release` ConfigMap.
