---
title: Provider versions and the lock file
summary: Read what `.terraform.lock.hcl` records, see why `init` refuses a new constraint, and upgrade a provider without touching the resources it manages.
kind: task
stage: failure
minutes: 8
concepts: [provider-requirements, lock-file]
assumes: [core/first-apply]
sources:
  - target/terraform/internal/depsfile/locks.go#Locks
  - target/terraform/internal/command/providers_lock.go#ProvidersLockCommand
setup:
  run:
    - terraform init -input=false -no-color
    - terraform apply -auto-approve -input=false -no-color
    - terraform output -raw pet > .lab/pet.orig
  clean: true
commands:
  - cat .terraform.lock.hcl
  - terraform version
  - terraform providers
checks:
  - id: lock
    type: files
    title: The lock file pins random 3.9.1 under the new constraint
    path: .terraform.lock.hcl
    regex: 'provider "registry\.terraform\.io/hashicorp/random" \{\s*version\s*=\s*"3\.9\.1"\s*constraints\s*=\s*"[^"]*3\.9[^"]*"'
    fail: "`.terraform.lock.hcl` still records the old random provider. Change the constraint in `main.tf`, then let `terraform init` pick a new version."
  - id: upgrade
    type: console
    title: You upgraded with `init -upgrade`
    regex: terraform init\b.*-upgrade
    hint: "`terraform init` alone keeps the locked version and fails if it no longer matches the constraint. `terraform init -upgrade` picks the newest version allowed and rewrites the lock."
  - id: same-pet
    type: probe
    title: The pet survived the upgrade
    run: test "$(terraform output -raw pet)" = "$(cat ../pet.orig)"
    fail: The pet's name changed. Upgrading a provider shouldn't replace anything; did you delete the state?
  - id: clean
    type: plan
    title: Nothing left to do
    no_changes: true
hints:
  - "Open `.terraform.lock.hcl`. Each provider block records the exact `version`, the `constraints` it was chosen under, and `hashes` of the package."
  - "Change `~> 3.7.0` to `~> 3.9`, then run `terraform init` and read the error before you fix it."
---

`required_providers` says which versions you **accept**: `~> 3.7.0` means
3.7.x, and `~> 3.9` means 3.9 or later, below 4.0. The **lock file**,
`.terraform.lock.hcl`, records which version `terraform init` actually
**chose**, with hashes of the package. Commit it. Then everyone, CI included,
installs the same bytes. A new release can't sneak into a plan because
someone ran `init` on a different day.

The constraint and the lock must agree. If you tighten or move the constraint,
`terraform init` refuses: *"locked provider ... does not match configured
version constraint"*. It won't upgrade on its own, because an upgrade is a
change someone should review. `terraform init -upgrade` is that decision. It
picks the newest version the constraint allows and rewrites the lock file, and
the lock file's diff is what your reviewer reads.

A provider upgrade changes the code that talks to the API, not your
resources. State stores attribute values, and the new provider reads them. A
plan after the upgrade should show no changes. If it shows some, read them
before you apply: they mean the new version behaves differently.

The hashes cover the platforms that ran `init`. A team on Linux CI and macOS
laptops runs `terraform providers lock -platform=linux_amd64 -platform=darwin_arm64`
once, so the file is valid everywhere. In this lab, the mirror holds Linux
packages only.

## Do it

The workspace is on random 3.7.2. Move it to 3.9 in the console, and keep the pet.
