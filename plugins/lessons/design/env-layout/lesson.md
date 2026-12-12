---
title: One module, two environments
summary: Turn a copied staging config into a module with inputs, and call it from separate staging and prod root configurations, each with its own state.
kind: config
stage: happy
minutes: 12
concepts: [modules, workspaces]
assumes: [core/modules]
file: modules/app/main.tf
sources:
  - target/terraform/internal/configs/module_merge.go
  - target/terraform/internal/command/workspace_select.go#WorkspaceSelectCommand
run: |
  for env in staging prod; do
    echo "== envs/$env"
    (cd envs/$env && terraform init -input=false -no-color >/dev/null && terraform apply -auto-approve -input=false -no-color) || exit 1
  done
commands:
  - terraform -chdir=envs/prod plan
  - terraform -chdir=envs/staging state list
  - oc get deployments -A -l app=web
checks:
  - id: staging
    type: k8s
    title: Staging runs one replica of 2.0
    kind: deployment
    namespace: "{ws}-staging-shop"
    name: web
    expect: {spec.replicas: 1, 'spec.template.spec.containers[0].image': "localhost/kestrel/web:2.0"}
  - id: prod
    type: k8s
    title: Prod runs three replicas of 1.1
    kind: deployment
    namespace: "{ws}-prod-shop"
    name: web
    expect: {spec.replicas: 3, 'spec.template.spec.containers[0].image': "localhost/kestrel/web:1.1"}
    hint: "`envs/prod/main.tf` needs a `module \"app\"` block with `source = \"../../modules/app\"` and prod's values."
  - id: separate
    type: probe
    title: Each environment has its own state, holding only the module
    run: |
      for env in staging prod; do
        f=envs/$env/terraform.tfstate
        [ -s "$f" ] || { echo "no state in envs/$env"; exit 1; }
        echo "$env: $(jq -r '[.resources[] | (.module // "root") + "." + .type] | unique | join(" ")' $f)"
        jq -e '[.resources[] | select((.module // "") != "module.app")] | length == 0' $f >/dev/null || exit 1
      done
    fail: An environment's state holds resources outside `module.app`. Keep the resources in the module and the environments thin.
  - id: clean
    type: probe
    title: Both environments plan clean
    run: |
      for env in staging prod; do
        terraform -chdir=envs/$env plan -input=false -no-color -detailed-exitcode >/dev/null || { echo "envs/$env has changes"; exit 1; }
      done
hints:
  - "Start in this file: replace the hard-coded `staging`, `1` and `2.0` with `var.env`, `var.replicas` and `var.image_tag`."
  - "Then `envs/staging/main.tf` passes `env = \"staging\"`, `replicas = 1`, `image_tag = \"2.0\"`, and `envs/prod/main.tf` gets the same block with prod's values."
  - "Each `envs/*` directory is a root configuration: its own `terraform init`, its own state, its own provider settings."
---

Two environments of the same app need the same resources with different
numbers. The usual layout:

```
modules/app/        the resources, with inputs: env, replicas, image_tag
envs/staging/       a root configuration: providers + module "app" { ... staging values }
envs/prod/          the same, with prod's values
```

Each `envs/*` directory is a separate **root configuration** with its own
state. A mistake in staging's plan can't touch prod's state, and prod can
point at another cluster, use other credentials, and need other approvals in
CI. The module keeps them identical where they should be.

Terraform also has **CLI workspaces** (`terraform workspace new prod`): one
configuration, several states, chosen with `terraform workspace select`.
They suit identical copies, such as one per developer or per pull request.
For environments they're a trap: same code, same backend, same provider
settings, and the only difference is a hidden setting you have to remember
to switch. With the kubernetes backend, each workspace is a separate Secret
(`tfstate-<workspace>-<suffix>`).

Keep environments **thin**: a module call and its values. The moment
`envs/prod` has resources of its own, prod is no longer what staging
tested.

## Do it

This file is `modules/app/main.tf`. Give it inputs, then call it from
`envs/prod/main.tf` (and pass the values from `envs/staging/main.tf`). The
Run button applies staging, then prod.
