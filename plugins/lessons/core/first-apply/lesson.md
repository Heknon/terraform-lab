---
title: Plan, read, apply
summary: Write a two-resource configuration, save a plan, read it, and apply exactly that plan.
kind: config
stage: happy
minutes: 8
concepts: [core-workflow, provider-requirements, saved-plans]
assumes: []
sources:
  - target/terraform/internal/command/apply.go#ApplyCommand
  - target/terraform/internal/command/jsonplan/plan.go:220
run: terraform init -input=false && terraform plan -out=tfplan
commands:
  - terraform show tfplan
  - terraform apply tfplan
  - terraform state list
checks:
  - id: state
    type: state
    title: State holds the pet and the file
    where: {type: local_file, address: local_file.pet}
    hint: Add a `local_file` resource named `pet`, Run (which plans), then apply the saved plan in the console.
  - id: content
    type: probe
    title: pet.txt holds the name Terraform generated
    run: test -s pet.txt && test "$(cat pet.txt)" = "$(terraform output -raw pet_name)"
    fail: pet.txt and the `pet_name` output differ. Write `random_pet.name.id` into the file, and add the `pet_name` output.
  - id: saved-plan
    type: console
    title: You applied the saved plan, not a fresh one
    regex: terraform apply .*tfplan\b
    before: terraform plan .*-out
    hint: In the console, run `terraform apply tfplan`. Applying a saved plan does exactly what you read, nothing else.
  - id: clean
    type: plan
    title: Nothing left to do
    no_changes: true
hints:
  - "`local_file` takes `filename` and `content`. `path.module` is the directory of this configuration: `filename = \"${path.module}/pet.txt\"`."
  - "Referencing `random_pet.name.id` from the file is what tells Terraform to create the pet first. You never write the order down."
  - "Run plans and saves the plan as `tfplan`. Read it with `terraform show tfplan`, then `terraform apply tfplan`."
---

Terraform's loop has three steps, and this lesson does each one by hand.

1. **Write** what you want in `.tf` files. The `terraform` block says which providers you
   need and which versions you accept; `terraform init` downloads them (here from the lab's
   local mirror) and records the exact versions in `.terraform.lock.hcl`.
2. **Plan.** Terraform compares the configuration with its *state* (what it created before)
   and with the real world, and prints the difference: `+` create, `~` update, `-` destroy,
   `-/+` replace. With `-out=tfplan` it saves that plan to a file.
3. **Apply.** `terraform apply tfplan` executes exactly the saved plan. Plain `terraform apply`
   plans again and asks; in CI there is nobody to ask, so pipelines always save the plan they
   reviewed and apply that file.

After the apply, Terraform writes `terraform.tfstate`: the IDs and attributes of everything it
manages. That file, not the `.tf` files, is how it knows `random_pet.name` already exists and
should not get a new name on the next run.

## Do it

The starter declares a `random_pet`. Add a `local_file` that writes the pet's name to
`pet.txt`, and an output `pet_name`. Press **Run** (it runs `init` and `plan -out=tfplan`),
read the plan, then apply it from the console:

```bash
terraform show tfplan
terraform apply tfplan
```

Press **Run** again afterwards: the plan says *No changes*. The pet keeps its name because
state remembers it.
