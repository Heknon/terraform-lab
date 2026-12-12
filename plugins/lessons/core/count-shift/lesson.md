---
title: Remove one item, lose two
summary: See why removing the middle item of a `count` list replaces everything after it, then switch to `for_each` with `moved` blocks so only the removed item goes.
kind: config
stage: failure
minutes: 12
concepts: [count-vs-for-each, moved-blocks]
assumes: [core/variables]
sources:
  - target/terraform/internal/terraform/eval_count.go#evaluateCountExpression
  - target/terraform/internal/configs/moved.go#decodeMovedBlock
run: terraform plan -input=false
setup:
  run:
    - terraform init -input=false -no-color
    - terraform apply -auto-approve -input=false -no-color
    - cp out/shop.env .lab/shop.orig && cp out/payments.env .lab/payments.orig
  clean: true
commands:
  - terraform state list
  - terraform apply -auto-approve
checks:
  - id: legacy-gone
    type: files
    title: Legacy's credentials file is gone
    path: out/legacy.env
    absent: true
    hint: Remove "legacy" from the list and apply. Read the plan first.
  - id: two-passwords
    type: state
    title: Only two passwords are left
    where: {type: random_password}
    count: 2
    hint: State still holds legacy's password. Apply after removing "legacy".
  - id: passwords-kept
    type: probe
    title: Shop and payments keep their passwords
    run: cmp -s out/shop.env ../shop.orig && cmp -s out/payments.env ../payments.orig
    fail: "A password changed: Terraform replaced a resource it should have kept. Run Reset to start again, and read the plan before you apply."
  - id: by-name
    type: state
    title: Resources are keyed by team name
    where: {address: 'random_password.db["*"]'}
    count: 2
    hint: "Use `for_each = toset(var.teams)` (or a `set(string)` variable). Then the address is `random_password.db[\"shop\"]`, not `random_password.db[0]`."
  - id: clean
    type: plan
    title: Nothing left to do
    no_changes: true
hints:
  - "Run plans only. Remove \"legacy\" from the default list and press Run: how many passwords would be replaced, and why?"
  - "With `count`, an instance's identity is its index. Remove index 1 and index 2 becomes index 1: Terraform sees new content at 1 and a deleted 2."
  - "A `moved` block renames an address in state without touching the object: `moved { from = random_password.db[0]  to = random_password.db[\"shop\"] }`."
  - "Apply once, when `terraform plan` shows exactly two destroys (legacy's password and file) and no replacements."
---

`count` makes N copies of a resource and names them by **position**:
`random_password.db[0]`, `[1]`, `[2]`. Positions shift when the list changes.
Remove "legacy" from `["shop", "legacy", "payments"]`. "payments" moves from
index 2 to index 1. Terraform matches state to configuration by address, so
it sees `[1]` change from legacy's values to payments' values, and `[2]`
disappear. For a password, "change" means **replace**. Payments gets a new
password, and everything still holding the old one is locked out.

`for_each` names instances by **key**: `random_password.db["payments"]`.
Removing "legacy" removes `["legacy"]`, and nothing else moves.

Switching an existing resource from `count` to `for_each` changes every
address. Without help, Terraform plans to destroy `[0]` and create `["shop"]`.
**`moved` blocks** tell it the two addresses are the same object:

```hcl
moved {
  from = random_password.db[0]
  to   = random_password.db["shop"]
}
```

The plan then shows `random_password.db[0] has moved to random_password.db["shop"]`
with no change. Keep the `moved` blocks while anyone might still apply an old
state. Shared modules keep them for a release or two.

`count` is still right for "zero or one" (`count = var.enabled ? 1 : 0`) and
for truly identical copies. When items have names, use `for_each`.

## Do it

The workspace is already applied with three teams. Press **Run** for a plan.
Retire "legacy" so that shop and payments keep their passwords. Apply from the
console, after reading the plan. If a password changes, Reset puts the original
state back.
