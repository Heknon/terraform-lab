---
title: Sensitive is not secret
summary: Get a generated password out of state and plan files, with an ephemeral resource and a write-only Secret attribute.
kind: config
stage: failure
minutes: 12
concepts: [secrets-config, sensitive-values]
assumes: [openshift/deploy-app]
sources:
  - target/terraform-provider-kubernetes/kubernetes/resource_kubernetes_secret_v1.go#resourceKubernetesSecretV1
  - target/terraform/internal/configs/named_values.go:39
  - target/terraform/internal/lang/marks/marks.go#Sensitive
commands:
  - terraform state pull | grep -n -i password
  - terraform output -raw db_password
  - oc get secret db -n {ws}-shop -o jsonpath='{.data.password}' | base64 -d
checks:
  - id: secret
    type: k8s
    title: The `db` Secret holds a password
    kind: secret
    namespace: "{ws}-shop"
    name: db
    expect: {data.password: {absent: false}}
    hint: Keep `kubernetes_secret_v1.db`; only the way the value gets there changes.
  - id: not-in-state
    type: probe
    title: The password is nowhere in state
    run: |
      pw=$(oc get secret db -n $WS-shop -o jsonpath='{.data.password}' | base64 -d)
      [ ${#pw} -ge 16 ] || { echo "the password is only ${#pw} characters"; exit 1; }
      b64=$(printf %s "$pw" | base64 -w0)
      if terraform state pull | grep -q -F -e "$pw" -e "$b64"; then echo "FOUND IN STATE"; exit 1; fi
      echo "not in state"
    fail: The Secret's password appears in `terraform state pull`. `sensitive` hides a value from output; it is still stored.
  - id: not-in-plan
    type: probe
    title: The password is nowhere in a saved plan
    run: |
      pw=$(oc get secret db -n $WS-shop -o jsonpath='{.data.password}' | base64 -d)
      terraform plan -input=false -no-color -out=../p.tfplan >/dev/null
      if terraform show -json ../p.tfplan | grep -q -F "$pw"; then echo "FOUND IN PLAN"; exit 1; fi
      echo "not in plan"
    fail: The password appears in the saved plan's JSON.
  - id: clean
    type: plan
    title: The plan is clean
    no_changes: true
    hint: An ephemeral value is new on every run. If the plan wants to change the Secret every time, the value is going somewhere it's compared.
hints:
  - "Run `terraform state pull | grep -n -i password`. `random_password.db` stores `result`; `kubernetes_secret_v1.db` stores `data`; the output stores it a third time."
  - "`ephemeral \"random_password\" \"db\"` generates a value that exists only during the run. A managed resource can't keep it in a normal attribute, or it would be stored."
  - "`kubernetes_secret_v1` has `data_wo` (write-only) and `data_wo_revision`. Delete the output: an output can't hold an ephemeral value."
---

`sensitive = true` does one thing: it hides a value from CLI output (`(sensitive value)`).
It is still **stored in plain text** in state and in saved plans, and anyone
who can read the state bucket, or the `tfstate-...` Secret from the backend
lesson, can read it.

Since Terraform 1.10/1.11 there's a way to keep a value out entirely:

- **Ephemeral values** exist only while a command runs. They come from
  `ephemeral` resources (`ephemeral "random_password"`, a vault lookup), or
  from input variables declared `ephemeral = true`. Terraform refuses to put
  them anywhere that persists: a resource's normal attributes, an output, a
  saved plan.
- **Write-only attributes** (`data_wo` on `kubernetes_secret_v1`) accept an
  ephemeral value. The provider sends it to the API server and stores
  nothing. Terraform can't tell when it changed, because it never kept it,
  so a **revision** number (`data_wo_revision`) says "send it again".

The password then lives in one place, the cluster Secret, which is where the
app reads it. Rotate it by bumping the revision.

| | In plan output | In state / saved plan |
|---|---|---|
| plain value | yes | yes |
| `sensitive` | no | **yes** |
| ephemeral + write-only | no | no |

One cost: Terraform can no longer detect drift in the value. If someone edits
the Secret by hand, the plan won't notice.

## Do it

Keep the `db` Secret, and get the password out of state and plans.
