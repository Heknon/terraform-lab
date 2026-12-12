---
title: Variables, expressions and outputs
summary: Declare typed inputs with defaults, reshape a list into a map with a `for` expression, and expose the result as outputs.
kind: config
stage: options
minutes: 10
concepts: [variables-outputs, expressions, dynamic-blocks]
assumes: [core/first-apply]
sources:
  - target/terraform/internal/command/arguments/vars.go:25
  - target/terraform/internal/lang/langrefs/references.go
commands:
  - terraform output
  - terraform output -json by_name
  - terraform console
checks:
  - id: map
    type: outputs
    title: "`by_name` maps each team to its size and tier"
    equals:
      by_name:
        payments: {size: 2, tier: gold}
        search: {size: 1, tier: standard}
        shop: {size: 3, tier: standard}
    hint: "`{ for t in var.teams : t.name => { size = length(t.members), tier = t.tier } }`. A missing `tier` comes from `optional(string, \"standard\")` in the type."
  - id: not-hardcoded
    type: probe
    title: The map is computed from the input, not typed in
    run: terraform apply -auto-approve -input=false -var 'teams=[{name="x",members=["a","b"]}]' >/dev/null && test "$(terraform output -json by_name | jq -c .)" = '{"x":{"size":2,"tier":"standard"}}'
    fail: With `-var 'teams=[{name="x",members=["a","b"]}]'` the output should be `{"x":{"size":2,"tier":"standard"}}`. Build `by_name` from `var.teams`.
  - id: precedence
    type: probe
    title: "`-var env=prod` overrides terraform.tfvars"
    run: terraform apply -auto-approve -input=false -var env=prod >/dev/null && test "$(terraform output -raw prefix)" = prod-kestrel
    fail: With `-var env=prod`, the `prefix` output should be `prod-kestrel`. Build it from `var.env`.
  - id: clean
    type: plan
    title: Nothing left to do
    no_changes: true
hints:
  - "A `for` expression in braces builds a map: `{ for item in list : key => value }`. In brackets it builds a list."
  - "`terraform console` evaluates expressions against your configuration: try `[for t in var.teams : t.name]`."
  - "Outputs show in `terraform output` after an apply. Run applies, so press Run again after editing."
---

A configuration takes **input variables**, computes **local values**, and
reports **outputs**.

```hcl
variable "teams" {
  type = list(object({
    name    = string
    members = list(string)
    tier    = optional(string, "standard")
  }))
}
```

The **type** is a contract: Terraform rejects a value that doesn't fit before it
plans anything, and `optional(type, default)` fills in missing attributes.
A variable without a `default` must be given a value.

Values come from several places. Later ones win:

1. `default` in the declaration
2. `TF_VAR_<name>` environment variables
3. `terraform.tfvars`, then `*.auto.tfvars` files
4. `-var-file=...` and `-var name=value` on the command line, in order

So `-var env=prod` beats `env = "dev"` in `terraform.tfvars`.

**Expressions** reshape data. A `for` expression turns a list into a map:

```hcl
{ for t in var.teams : t.name => length(t.members) }
```

Keying by name rather than by position matters later: it is how `for_each`
keeps resources stable when a list changes.

A **dynamic block** is the same idea for nested blocks: `dynamic "port" { for_each = ... }`
generates one `port { }` block per item. Resources with nested blocks, like a
Kubernetes container's `port` or `env`, use it. The local providers here have no
nested blocks, so you'll meet it on OpenShift.

**Outputs** are the configuration's return values. `terraform output -json`
prints them for scripts, and a module's outputs are how its caller reads it.

## Do it

`terraform.tfvars` already holds three teams. Declare `teams`, compute
`by_name`, add the two outputs, then press **Run**.
