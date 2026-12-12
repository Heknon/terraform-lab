---
title: Order without `depends_on`
summary: Find why a configuration that works on your machine fails from empty, and fix the ordering with a reference instead of `depends_on`.
kind: config
stage: failure
minutes: 8
concepts: [dependency-graph]
assumes: [core/first-apply]
sources:
  - target/terraform/internal/command/graph.go#GraphCommand
setup:
  run:
    - mkdir -p out && printf 'release=old-build\n' > out/config.txt
commands:
  - cat out/summary.txt out/config.txt
  - terraform graph
checks:
  - id: current
    type: probe
    title: The summary describes the current config
    run: test -s out/summary.txt && test "$(cat out/summary.txt)" = "summary of $(cat out/config.txt)"
    fail: "`out/summary.txt` doesn't match `out/config.txt`. The data source read the file before Terraform rewrote it."
  - id: from-empty
    type: probe
    title: A build from empty works, with 10 operations at a time
    run: rm -rf out terraform.tfstate terraform.tfstate.backup && terraform apply -auto-approve -input=false -parallelism=10 -no-color && test "$(cat out/summary.txt)" = "summary of $(cat out/config.txt)"
    timeout: 120
    fail: "From an empty directory, the apply fails or the summary is wrong. Without `out/config.txt`, the data source has nothing to read at plan time."
  - id: no-depends-on
    type: files
    title: The order comes from a reference, not `depends_on`
    path: main.tf
    not_regex: depends_on
    fail: "`depends_on` works, but it hides why the order matters and makes the data source read at apply time on every plan. Refer to `local_file.config.filename` instead."
  - id: clean
    type: plan
    title: Nothing left to do
    no_changes: true
hints:
  - "Press Run, then compare `out/summary.txt` with `out/config.txt`. Which release does each one name?"
  - "A data source is read during the **plan** whenever its arguments are already known. A hard-coded path is always known."
  - "If an argument refers to a resource that doesn't exist yet, Terraform can't know it at plan time, so it waits and reads the data source during the apply, after that resource."
---

Terraform never asks you to put resources in order. It builds a **dependency
graph** from references: `content = random_pet.release.id` means "the pet
first". `terraform graph` prints that graph.

This workspace has a configuration that "worked yesterday". A file from an earlier
build, `out/config.txt`, is still in the directory. Run it and read what it wrote.

Two things make this go wrong:

- **Data sources read at plan time when they can.** `data "local_file"` with a
  literal `filename` has nothing unknown in it, so Terraform reads the file while
  planning, before any resource has changed. It reads whatever file is there:
  here the stale one.
- **A literal string is not a reference.** Writing the same path twice gives
  Terraform no edge between `local_file.config` and the data source, so it
  doesn't know the read must wait.

From an empty directory it is worse: there is no file, and the plan fails.

You could add `depends_on = [local_file.config]`, and it would work. But
`depends_on` on a data source postpones the read to apply time on *every* plan,
and it tells the next reader nothing about why. Prefer a reference that
carries the dependency: use the resource's own attribute as the argument.

## Do it

Make the summary always describe the config that this run wrote, from any
starting point, without `depends_on`. The checks rebuild from empty with
`-parallelism=10`, so nothing may rely on luck in ordering.
