---
title: What Terraform should own
summary: Decide where Terraform stops and GitOps, Helm, operators and the installer take over, with two of the failures reproduced in your workspace.
kind: quiz
stage: failure
minutes: 10
concepts: [gitops-boundary, helm-drift, cluster-install, workspaces]
assumes: [design/env-layout]
sources:
  - target/terraform-provider-kubernetes/docs/guides/getting-started.html.md
  - target/openshift-api/config/v1/types_infrastructure.go
setup:
  run:
    - oc create namespace $WS-state
    - terraform init -input=false -no-color -backend-config="namespace=$WS-state"
    - terraform apply -auto-approve -input=false -no-color
    - terraform workspace new prod
    - terraform apply -auto-approve -input=false -no-color
    - terraform workspace select default
    - terraform -chdir=cluster init -input=false -no-color
commands:
  - terraform -chdir=cluster plan
  - terraform workspace list
  - oc get secrets -n {ws}-state
quiz:
  questions:
    - id: install
      prompt: "Run `terraform -chdir=cluster plan`. Why does it fail?"
      options:
        - {id: order, label: "Providers are configured before any resource is created, so the kubeconfig a resource will write can't configure a provider in the same run"}
        - {id: perms, label: "The workspace's ServiceAccount isn't allowed to create namespaces"}
        - {id: depends, label: "`kubernetes_manifest.team` is missing `depends_on = [local_file.kubeconfig]`"}
      answer: order
      explanation: "Terraform configures every provider when it plans, from values it knows then. A cluster created in the same run doesn't exist yet: here the file is missing; with a real installer the host and token are unknown, and `kubernetes_manifest` can't read schemas. Install the cluster in one configuration (or with the OpenShift installer) and configure it in another, applied afterwards. `depends_on` orders applies; it can't delay provider configuration."
    - id: secret
      kind: live
      prompt: "This workspace's config uses the kubernetes backend and has a CLI workspace called `prod`. What's the name of the Secret that holds `prod`'s state? (`oc get secrets -n {ws}-state`)"
      live:
        command: oc get secrets -n {ws}-state -o name
        regex: 'secret/(tfstate-prod-[a-z0-9-]+)'
      explanation: "`tfstate-<workspace>-<secret_suffix>`. Every CLI workspace is a separate state in the same backend, selected by a setting that isn't in the code. That's fine for identical copies, and why separate `envs/*` directories are safer for environments that differ."
      hint: List the Secrets in your `-state` namespace. The backend names them after the workspace and its `secret_suffix`.
    - id: gitops
      prompt: "The platform team runs Argo CD, which syncs each app's manifests from Git. Which split works?"
      options:
        - {id: split, label: "Terraform creates the namespaces, quotas, RBAC and Argo CD's `Application` objects; Argo CD owns the Deployments, Services and Routes"}
        - {id: both, label: "Both manage the Deployments, so either can fix the other's drift"}
        - {id: tf, label: "Terraform manages everything, including the apps; Argo CD only reports"}
      answer: split
      explanation: "One owner per object. Two tools reconciling the same Deployment fight on every sync: Argo reverts Terraform's apply and Terraform's plan shows Argo's changes. Terraform is good at the slow-changing frame (projects, quotas, access); GitOps at frequent app releases."
    - id: helm-drift
      prompt: "A Deployment from `helm_release.shop` is changed with `oc edit` (memory limit raised). What does the next `terraform plan` show?"
      options:
        - {id: nothing, label: "No changes: Terraform tracks the release's values and chart, not the objects the chart rendered"}
        - {id: diff, label: "A diff on the Deployment's memory limit"}
        - {id: replace, label: "A replacement of the release"}
      answer: nothing
      explanation: "`helm_release` compares the release (chart, version, values, revision metadata). Edits to rendered objects are invisible to it, and Helm's next upgrade may or may not overwrite them, depending on the three-way merge. Detect that kind of drift with `helm diff`, or put the objects under a tool that compares them."
    - id: operator
      prompt: "An operator installed through OLM creates and updates a `ConfigMap` in your project. Should Terraform manage that ConfigMap?"
      options:
        - {id: leave, label: "No: configure the operator through its custom resource, and leave what it creates to it"}
        - {id: force, label: "Yes, with `force_conflicts = true` so Terraform always wins"}
        - {id: ignore, label: "Yes, with `ignore_changes = all`"}
      answer: leave
      explanation: "The operator reconciles its objects continuously; taking them over starts a loop of conflicts. Terraform's job is the input the operator reads: the subscription and the custom resource."
---

The `kubernetes` and `helm` providers can manage anything the API server
accepts. That doesn't mean they should. Each object needs **one owner**, and
Terraform is a good owner for things that change slowly, need review, and
depend on other infrastructure:

| Layer | Usually owned by |
|---|---|
| The cluster itself | the OpenShift installer (IPI/UPI), or Terraform for the cloud underneath, in a separate configuration |
| Projects, quotas, LimitRanges, RBAC, NetworkPolicy baselines | Terraform |
| Operators and their custom resources | Terraform (the subscription and the CR); the operator owns what it creates |
| App releases: Deployments, Services, Routes | GitOps (Argo CD) or Helm via CI; Terraform only when releases are rare |
| Replica counts, generated Secrets, controller-written fields | controllers |

The boundary questions in practice:

- **Install versus configure.** Providers are configured at plan time, so one
  run can't create a cluster and then talk to it.
- **Two reconcilers.** Terraform and Argo CD both correcting the same object
  never converge.
- **Helm inside Terraform.** `helm_release` tracks the release, not the
  objects in it.
- **Environments.** CLI workspaces versus separate root configurations.

Your workspace reproduces the first and the last. Use the command buttons.
