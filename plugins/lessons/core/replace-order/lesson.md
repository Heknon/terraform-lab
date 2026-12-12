---
title: Why replacement order matters
summary: Make a replacement create the new object before deleting the old one, and see why that needs a unique name.
kind: config
stage: failure
minutes: 10
concepts: [create-before-destroy, forced-replacement]
assumes: [core/first-apply]
sources:
  - target/terraform/internal/configs/resource.go:63
commands:
  - terraform plan -var app_version=2.0
  - ls out/
checks:
  - id: order
    type: plan
    title: A new version is created before the old one is deleted
    vars: {app_version: "2.0"}
    where: {address: local_file.release, action: replace, replace_order: create-first}
    count: 1
    hint: "`terraform plan -var app_version=2.0` shows `-/+` (delete, then create). Add `lifecycle { create_before_destroy = true }`: the plan then shows `+/-`."
  - id: survives
    type: probe
    title: After the upgrade, exactly one release file, with 2.0 in it
    run: terraform apply -auto-approve -input=false -no-color -var app_version=2.0 >/dev/null && ls out/ && test "$(ls out | grep -c '^release.*\.conf$')" = 1 && grep -q 'version=2.0' out/release*.conf
    fail: "After applying 2.0 there should be exactly one release file, holding version=2.0. With the same filename, create-before-destroy writes the new file and then deletes the old object, which is the same path."
  - id: name-pattern
    type: probe
    title: The file still matches what the server reads (release-*.conf)
    run: ls out/release-*.conf
    fail: "The server only reads `out/release-*.conf`. Keep that pattern and put the version in the name: `release-${var.app_version}.conf`."
  - id: clean
    type: plan
    title: Nothing left to do
    no_changes: true
hints:
  - "Every argument of `local_file` forces replacement. A change of content is a delete and a create."
  - "`create_before_destroy` alone, with the same filename, writes the new file and then deletes the old resource, whose file is at the same path."
  - "Two objects existing at the same time need two names. Put the version in the filename."
---

Some changes can't be made in place. A Kubernetes PVC's storage class, a
`local_file`'s content, a TLS certificate's subject all force
**replacement**. The plan marks them `-/+` and says *"forces replacement"*
next to the argument.

By default Terraform **deletes first, then creates**. Between the two steps
the thing doesn't exist. For a release file the server reads, that gap is an
outage.

```hcl
lifecycle {
  create_before_destroy = true
}
```

reverses the order (`+/-` in the plan): create the replacement, switch
anything that refers to it, then delete the old one.

The catch: during that window, **both objects exist**. If they need the same
unique name, a few things can happen:

- The create fails: a namespace named `shop` already exists.
- Or worse, the create "succeeds" by overwriting, and deleting the old object
  then removes the new one. That is what happens to a file at the same path.

So create-before-destroy needs a name that differs between the two: a version,
a hash, or a `random_id` with `keepers`. Or let the API generate the name, the
way Kubernetes does with `generate_name`.

`create_before_destroy` spreads. Terraform also turns it on for everything the
resource depends on, because they must stay alive until the new object exists.

## Do it

Make an upgrade from 1.0 to 2.0 leave exactly one release file, with no moment
without one. The checks plan and apply `-var app_version=2.0`.
