---
title: Extract a module
summary: Turn copy-pasted resources into a module called once per team, and move the existing objects into it without replacing any of them.
kind: config
stage: happy
minutes: 12
concepts: [modules, module-sources, moved-blocks]
assumes: [core/variables, core/count-shift]
sources:
  - target/terraform/internal/configs/module_merge.go
  - target/terraform/internal/addrs/module_package.go
run: terraform init -input=false && terraform plan -input=false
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
  - id: in-module
    type: state
    title: Both teams live under `module.team[...]`
    where: {address: 'module.team["*"].random_password.db'}
    count: 2
    hint: "Call the module with `for_each = toset([\"shop\", \"payments\"])`; state addresses become `module.team[\"shop\"].random_password.db`."
  - id: root-empty
    type: state
    title: No team resources are left in the root module
    where: {address: '*_db'}
    absent: true
    hint: "`random_password.shop_db` is still in state. A `moved` block takes it into the module: `moved { from = random_password.shop_db  to = module.team[\"shop\"].random_password.db }`."
  - id: passwords-kept
    type: probe
    title: Both teams keep their passwords
    run: cmp -s out/shop.env ../shop.orig && cmp -s out/payments.env ../payments.orig
    fail: A team's env file changed, so a password was replaced. Reset, and apply only when the plan shows moves and no replacements.
  - id: output
    type: outputs
    title: "`env_files` lists each team's file"
    keys: {env_files: [payments, shop]}
    hint: "Give the module an output `env_file`, then in the root: `output \"env_files\" { value = { for k, m in module.team : k => m.env_file } }`."
  - id: clean
    type: plan
    title: Nothing left to do
    no_changes: true
hints:
  - "A module is a directory of `.tf` files. Its `variable` blocks are its inputs, its `output` blocks are what the caller can read."
  - "A module has its own `path.module`. Pass the output directory in, or the files end up in `modules/team/`, a different path, which means a replacement."
  - "`terraform init` must run after you add a `module` block, so Run does `init` and then `plan`. Apply from the console."
---

When you copy a block of resources for the second team, it's time for a
**module**. A module is a directory of `.tf` files with inputs (`variable`),
outputs (`output`), and resources inside. The caller passes inputs and reads
outputs:

```hcl
module "team" {
  source   = "./modules/team"
  for_each = toset(["shop", "payments"])
  name     = each.key
}
```

Inside, resources have addresses relative to the module. In state they become
`module.team["shop"].random_password.db`. Nothing outside the module can
refer to its resources directly, only to its outputs. That is what lets you
change the inside later.

**Sources.** A local path (`./modules/team`) is part of the same repository and
needs no version. A shared module comes from a git URL, which you pin to a tag:
`source = "git::https://git.kestrel.internal/platform/modules.git//team?ref=v1.4.0"`.
From a registry, you write `source` and `version = "~> 1.4"`. Pin shared
modules for the same reason you pin providers. Otherwise a teammate's
`terraform init` can pick up someone else's change. `terraform init` downloads
modules into `.terraform/modules`, so run it again after adding or changing a
`module` block.

**Moving live resources into a module** changes their addresses. Without help,
Terraform plans to destroy the old addresses and create new ones. For
passwords, that locks people out. `moved` blocks fix it, exactly as they did
for `count` → `for_each`:

```hcl
moved {
  from = random_password.shop_db
  to   = module.team["shop"].random_password.db
}
```

## Do it

The workspace holds two teams' resources, applied. Write `modules/team`, call
it for both teams, add `moved` blocks and the `env_files` output. Apply from
the console once the plan shows moves only.
