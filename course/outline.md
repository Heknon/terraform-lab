# Course outline: Terraform on OpenShift

## Tracks

| Track id | Title | For whom | Requires |
|---|---|---|---|
| core | Terraform from zero | anyone new to Terraform, or self-taught and unsure of the model | none (generic providers only) |
| state | State, refactoring and teams | people who apply Terraform for a team and must change live infrastructure without breaking it | the cluster, for the `kubernetes` backend and import lessons |
| openshift | Terraform on OpenShift | engineers managing projects, apps, RBAC and Helm releases on OpenShift with Terraform | the cluster |
| design | Judgment | people deciding how a team should structure and run Terraform on OpenShift | the cluster |
| incidents | Incidents | anyone who has finished the openshift track, or already runs Terraform in production | the cluster and the `acme` scenario |

## Lessons

### Module: core/basics: The plan and apply loop

- **Assumes:** a terminal, reading HCL or JSON
- **Skip if:** you have written and applied Terraform configurations before

| id | Title | Kind | Stage | Min | Concepts | Assumes | Sources | Learner produces | Checks observe |
|---|---|---|---|---|---|---|---|---|---|
| core/first-apply | Your first apply | config | happy | 6 | core-workflow, provider-requirements | nothing | `target/terraform/internal/command/apply.go#ApplyCommand` | `main.tf` with `random_pet` and `local_file` | state holds both resources; the file exists with the pet name |
| core/reading-plans | Read a plan before you apply it | task | happy | 8 | core-workflow, saved-plans | Your first apply | `target/terraform/internal/command/jsonplan/plan.go:220` | commands: `plan -out`, `show -json` | console ran `plan -out` before `apply tfplan`; state matches the saved plan |
| core/variables | Variables, tfvars and outputs | config | options | 8 | variables-outputs | Your first apply | `target/terraform/internal/command/arguments/vars.go:25` | `variables.tf`, `terraform.tfvars`, `outputs.tf` | outputs equal expected values; a probe with `-var` overrides tfvars |
| core/expressions | Build a map with `for` expressions | config | options | 10 | expressions, dynamic-blocks | Variables, tfvars and outputs | `target/terraform/internal/lang/langrefs/references.go` | locals that reshape a team list into a map | `terraform output -json` equals the expected map |
| core/dependencies | Order without `depends_on` | config | failure | 8 | dependency-graph | Your first apply | `target/terraform/internal/command/graph.go#GraphCommand` | references instead of a hard-coded name | a probe destroys and re-applies from empty with `-parallelism=10` and succeeds |
| core/providers-and-locks | Provider versions and the lock file | task | failure | 8 | provider-requirements, lock-file | Your first apply | `target/terraform/internal/depsfile/locks.go#Locks`, `target/terraform/internal/command/providers_lock.go#ProvidersLockCommand` | commands and a version constraint | lock file pins the expected version and has hashes for `linux_amd64` and `darwin_arm64` |

### Module: core/iteration: Many of a thing

- **Assumes:** variables and expressions
- **Skip if:** you know why `for_each` replaced `count` in most codebases

| id | Title | Kind | Stage | Min | Concepts | Assumes | Sources | Learner produces | Checks observe |
|---|---|---|---|---|---|---|---|---|---|
| core/count | One per item with `count` | config | happy | 6 | count-vs-for-each | Variables, tfvars and outputs | `target/terraform/internal/terraform/eval_count.go#evaluateCountExpression` | `count` over a list | state holds three files at `[0]..[2]` |
| core/count-shift | Remove one item, lose two | config | failure | 10 | count-vs-for-each, moved-blocks | One per item with `count` | `target/terraform/internal/terraform/eval_for_each.go`, `target/terraform/internal/configs/moved.go#decodeMovedBlock` | `for_each` plus `moved` blocks | plan has zero deletes except the removed item; files keep their content |
| core/conditions | Fail early: validation and conditions | config | failure | 10 | conditions, check-blocks | Variables, tfvars and outputs | `target/terraform/internal/configs/checks.go#CheckRule` | `validation`, `precondition`, `postcondition` | probes: bad inputs fail at plan with the learner's message; good inputs pass |

### Module: core/lifecycle: Replacement, protection and ownership

- **Assumes:** the plan and apply loop
- **Skip if:** you use `create_before_destroy` and `ignore_changes` deliberately

| id | Title | Kind | Stage | Min | Concepts | Assumes | Sources | Learner produces | Checks observe |
|---|---|---|---|---|---|---|---|---|---|
| core/replace-order | Why replacement order matters | config | failure | 10 | create-before-destroy, forced-replacement | Your first apply | `target/terraform/internal/configs/resource.go:63` | `create_before_destroy` with a unique name | plan replaces with `create` before `delete`; apply succeeds |
| core/prevent-destroy | Guard what you cannot recreate | config | options | 6 | prevent-destroy | Your first apply | `target/terraform/internal/configs/resource.go:64` | `prevent_destroy` | a destroy probe fails with "Instance cannot be destroyed"; normal apply works |
| core/ignore-changes | Fields someone else owns | config | options | 8 | ignore-changes | Your first apply | `target/terraform/internal/configs/resource.go:66` | `ignore_changes` on one attribute | after the lab edits the object, plan shows no change for that field and still detects another |
| core/provisioners | Provisioners are a last resort | quiz | failure | 6 | provisioners | Your first apply | `target/terraform/internal/builtin/provisioners/local-exec/resource_provisioner.go`, `target/terraform/internal/builtin/providers/terraform/provider.go:38` | answers | answer key, each answer reproduced in the lab |

### Module: core/modules: Modules and tests

- **Assumes:** the plan and apply loop, variables
- **Skip if:** you write versioned modules with tests

| id | Title | Kind | Stage | Min | Concepts | Assumes | Sources | Learner produces | Checks observe |
|---|---|---|---|---|---|---|---|---|---|
| core/first-module | Extract a module | config | happy | 10 | modules, moved-blocks | Variables, tfvars and outputs | `target/terraform/internal/configs/module_merge.go` | `modules/team/` and two calls | state addresses under `module.team["..."]`; zero deletes |
| core/module-versions | Pin module sources | task | failure | 8 | module-sources, modules | Extract a module | `target/terraform/internal/addrs/module_package.go` | a pinned `ref` and `init` | `.terraform/modules/modules.json` resolves the pinned version; plan shows no changes |
| core/sensitive | Sensitive is not secret | config | failure | 8 | sensitive-values | Variables, tfvars and outputs | `target/terraform/internal/lang/marks/marks.go#Sensitive`, `target/terraform/internal/configs/named_values.go:39` | an ephemeral variable feeding a write-only argument | the password never appears in state or plan JSON; output is redacted |
| core/testing | Test a module with `terraform test` | config | options | 12 | terraform-test | Extract a module | `target/terraform/internal/command/test.go#TestCommand`, `target/terraform/internal/configs/mock_provider.go:305` | `tests/team.tftest.hcl` with `mock_provider` | the learner's tests pass on the correct module and fail on three broken versions |

### Module: state/basics: What state is

- **Assumes:** the plan and apply loop
- **Skip if:** you have used `state mv` and `-refresh-only` on purpose

| id | Title | Kind | Stage | Min | Concepts | Assumes | Sources | Learner produces | Checks observe |
|---|---|---|---|---|---|---|---|---|---|
| state/inside-state | Look inside the state | quiz | happy | 6 | state-basics | Your first apply | `target/terraform/internal/states/statefile/file.go:23`, `target/terraform/internal/states/statemgr/lineage.go#NewLineage` | answers read from `state list`, `state show`, `show -json` | answers graded against this workspace's live state |
| state/drift | Drift: who changed it? | task | failure | 10 | drift, core-workflow | Your first apply | `target/terraform/internal/command/jsonformat/diff.go` | `plan -refresh-only`, then a decision per change | state accepts one change and the config reverts the other |
| state/surgery | `state mv` and `state rm` | task | failure | 10 | state-surgery | Look inside the state | `target/terraform/internal/command/state_mv.go#StateMvCommand`, `target/terraform/internal/command/state_rm.go#StateRmCommand` | state commands | the object survives; plan shows no changes |
| state/lost-state | The state is gone | task | failure | 12 | state-basics, import-blocks | `state mv` and `state rm` | `target/terraform/internal/configs/import.go#decodeImportBlock` | `import` blocks for existing objects | every live object is in state; plan shows no creates |

### Module: state/refactor: Changing live infrastructure

- **Assumes:** OpenShift namespaces and Deployments
- **Skip if:** you refactor modules with `moved`, `import` and `removed` blocks routinely

| id | Title | Kind | Stage | Min | Concepts | Assumes | Sources | Learner produces | Checks observe |
|---|---|---|---|---|---|---|---|---|---|
| state/moved | Rename and restructure with `moved` | config | happy | 10 | moved-blocks | Extract a module | `target/terraform/internal/refactoring/move_statement.go` | `moved` blocks | plan: zero creates, zero deletes; pod UIDs unchanged |
| state/import | Adopt a project someone made with `oc` | config | options | 12 | import-blocks | Look inside the state | `target/terraform/internal/configs/import.go#decodeImportBlock`, `target/terraform/internal/command/arguments/query.go` | `import` blocks and generated config | state holds the namespace, quota and deployment; plan shows no changes |
| state/removed | Hand a project over without deleting it | config | failure | 8 | removed-blocks | Look inside the state | `target/terraform/internal/configs/removed.go#decodeRemovedBlock` | a `removed` block with `destroy = false` | the namespace still exists; it is gone from state |
| state/partial-apply | An apply that failed halfway | task | failure | 10 | partial-apply, rollout-waits | Deploy an app | `target/terraform/internal/command/apply.go#ApplyCommand` | a fix and a converging apply | Deployment available; plan shows no changes |

### Module: state/team: Terraform for a team

- **Assumes:** what state is
- **Skip if:** you run Terraform from CI with remote state and saved plans

| id | Title | Kind | Stage | Min | Concepts | Assumes | Sources | Learner produces | Checks observe |
|---|---|---|---|---|---|---|---|---|---|
| state/kubernetes-backend | State in the cluster | config | happy | 10 | remote-state | Look inside the state | `target/terraform/internal/backend/remote-state/kubernetes/backend.go:56` | a `backend "kubernetes"` block and `init -migrate-state` | Secret `tfstate-default-<suffix>` holds the resources; no local state left |
| state/locks | A stuck lock | task | failure | 8 | state-locking | State in the cluster | `target/terraform/internal/states/statemgr/locker.go#Locker`, `target/terraform/internal/command/unlock.go#UnlockCommand` | inspect the Lease, `force-unlock <id>` | the Lease is released; an apply succeeds; the console shows the holder was inspected first |
| state/saved-plans | Plans in CI: `-out` and exit codes | task | options | 8 | saved-plans, targeting | Read a plan before you apply it | `target/terraform/internal/plans/plan.go#Plan`, `target/terraform/internal/command/arguments/plan.go:19` | commands | `-detailed-exitcode` run seen with exit 2; stale plan rejected; fresh plan applied |
| state/remote-outputs | The output that was renamed | config | failure | 8 | remote-state-data | State in the cluster | `target/terraform/internal/builtin/providers/terraform/provider.go:35` | a `terraform_remote_state` consumer fixed for the renamed output, with a precondition | the app config reads the platform outputs; a probe with the old name fails at plan |

### Module: openshift/connect: Talking to the cluster

- **Assumes:** `oc` basics
- **Skip if:** you have configured the kubernetes provider for more than one cluster

| id | Title | Kind | Stage | Min | Concepts | Assumes | Sources | Learner produces | Checks observe |
|---|---|---|---|---|---|---|---|---|---|
| openshift/provider-auth | Configure the kubernetes provider | config | failure | 8 | k8s-provider-auth | Your first apply | `target/terraform-provider-kubernetes/kubernetes/provider.go:97`, `target/terraform-provider-kubernetes/manifest/provider/provider_config.go` | provider block with `config_path` and `config_context` | typed resources and `kubernetes_manifest` both apply |
| openshift/first-project | A project with a quota | config | happy | 8 | projects-namespaces, quotas-limits | Configure the kubernetes provider | `target/terraform-provider-kubernetes/kubernetes/resource_kubernetes_namespace_v1.go#resourceKubernetesNamespaceV1`, `target/terraform-provider-kubernetes/kubernetes/resource_kubernetes_resource_quota_v1.go#resourceKubernetesResourceQuotaV1` | namespace, ResourceQuota, LimitRange | live objects match; quota enforced by the API |
| openshift/typed-or-manifest | Typed resources or `kubernetes_manifest` | quiz | judgment | 6 | typed-vs-manifest | Configure the kubernetes provider | `target/terraform-provider-kubernetes/docs/resources/manifest.md`, `target/terraform-provider-kubernetes/docs/guides/versioned-resources.md` | answers | answer key, each reproduced in the lab |
| openshift/two-clusters | Two contexts in one configuration | config | failure | 10 | provider-aliases | Configure the kubernetes provider | `target/terraform-provider-kubernetes/kubernetes/provider.go:104` | aliased providers passed to a module | each namespace was created by the right ServiceAccount (`managedFields`) |

### Module: openshift/apps: Running an app

- **Assumes:** Deployments and Services
- **Skip if:** your Terraform already deploys apps that pass OpenShift's SCC admission and are reached through Routes

| id | Title | Kind | Stage | Min | Concepts | Assumes | Sources | Learner produces | Checks observe |
|---|---|---|---|---|---|---|---|---|---|
| openshift/deploy-app | Deploy an app behind a Route | config | happy | 10 | routes, rollout-waits | A project with a quota | `target/openshift-api/route/v1/types.go#RouteSpec`, `target/terraform-provider-kubernetes/kubernetes/resource_kubernetes_deployment_v1.go:214` | Deployment, Service, Route | HTTP 200 through the router at the Route host |
| openshift/route-503 | A Route that answers 503 | config | failure | 8 | routes | Deploy an app behind a Route | `target/openshift-api/route/v1/types.go:347` | a corrected `targetPort` and edge TLS | HTTPS 200 through the router; Route admitted |
| openshift/scc | The image that wants root | config | failure | 10 | scc-admission, rbac, data-sources | Deploy an app behind a Route | `target/openshift-api/security/v1/types.go#SecurityContextConstraints`, `target/openshift-api/security/v1/types.go#RunAsUserStrategyOptions` | a fix that keeps `restricted-v2` | pods Running under `restricted-v2`, uid inside the namespace range |
| openshift/rollout | Green apply, broken app | config | failure | 8 | rollout-waits, partial-apply | Deploy an app behind a Route | `target/terraform-provider-kubernetes/kubernetes/resource_kubernetes_deployment_v1.go:214` | `wait_for_rollout`, timeouts, a readiness probe | a probe apply of a bad image fails; a good image applies; Deployment available |
| openshift/config-rollout | A config change nobody sees | config | failure | 10 | secrets-config | Deploy an app behind a Route | `target/terraform-provider-kubernetes/kubernetes/resource_kubernetes_config_map_v1_data.go#resourceKubernetesConfigMapV1Data` | a checksum annotation on the pod template | after a ConfigMap change, the app serves the new value |
| openshift/secrets | Secrets in state | config | failure | 10 | secrets-config, sensitive-values | Sensitive is not secret | `target/terraform-provider-kubernetes/kubernetes/resource_kubernetes_secret_v1.go#resourceKubernetesSecretV1` | a write-only Secret value from an ephemeral input | the Secret exists in the cluster; the value is nowhere in state |
| openshift/quota-failure | The rollout that never finishes | config | failure | 8 | quotas-limits | A project with a quota | `target/terraform-provider-kubernetes/kubernetes/resource_kubernetes_limit_range_v1.go#resourceKubernetesLimitRangeV1` | requests and limits that fit | Deployment available with 3 replicas inside the quota |
| openshift/replace-downtime | Update or replace: what users see | experiment | judgment | 12 | create-before-destroy, rollout-waits | Deploy an app behind a Route | `target/terraform/internal/configs/resource.go:63` | answers after watching | availability through the router during two applies |

### Module: openshift/ownership: When the cluster writes too

- **Assumes:** deploying an app with Terraform
- **Skip if:** your plans are clean right after an apply, on every cluster

| id | Title | Kind | Stage | Min | Concepts | Assumes | Sources | Learner produces | Checks observe |
|---|---|---|---|---|---|---|---|---|---|
| openshift/project-annotations | The plan that never goes clean | config | failure | 10 | projects-namespaces, controller-owned-fields | A project with a quota | `target/terraform-provider-kubernetes/kubernetes/provider.go:198`, `target/openshift-api/security/v1/consts.go#UIDRangeAnnotation` | `ignore_annotations` for `openshift.io/*` | two plans after apply show no changes; the UID range annotation is unchanged |
| openshift/hpa | Terraform versus the autoscaler | config | failure | 8 | replicas-vs-hpa, ignore-changes | Deploy an app behind a Route | `target/terraform-provider-kubernetes/kubernetes/resource_kubernetes_horizontal_pod_autoscaler_v2.go#resourceKubernetesHorizontalPodAutoscalerV2` | an HPA and `ignore_changes` on replicas | after the lab scales, plan shows no replica change |
| openshift/manifest-ownership | Server-side apply and field managers | config | failure | 10 | manifest-field-ownership | Typed resources or `kubernetes_manifest` | `target/terraform-provider-kubernetes/manifest/provider/apply.go:105`, `target/terraform-provider-kubernetes/manifest/provider/import.go:175` | `kubernetes_manifest` with `computed_fields` and `field_manager` | apply succeeds after the lab's own field manager edits; plan clean |
| openshift/crd-stages | A CRD and its resources | config | failure | 10 | manifest-plan-time, operators-crds | Server-side apply and field managers | `target/terraform-provider-kubernetes/manifest/provider/plan.go`, `target/terraform-provider-kubernetes/docs/resources/manifest.md` | two configurations, applied in order | the CRD exists, the custom resources exist |
| openshift/scc-grant | Grant an SCC to one ServiceAccount | config | options | 10 | rbac, scc-admission | The image that wants root | `target/terraform-provider-kubernetes/kubernetes/resource_kubernetes_role_binding_v1.go#resourceKubernetesRoleBindingV1` | ServiceAccount and RoleBinding to `system:openshift:scc:nonroot-v2` | pod admitted under `nonroot-v2` with a fixed uid; other pods still `restricted-v2` |
| openshift/network-policy | Lock down a project, keep the Route | config | failure | 10 | network-policy | Deploy an app behind a Route | `target/terraform-provider-kubernetes/kubernetes/resource_kubernetes_network_policy_v1.go#resourceKubernetesNetworkPolicyV1` | default deny plus an allow from the router | HTTP 200 through the router; a pod in another namespace is refused |

### Module: openshift/data: Data that must survive

- **Assumes:** deploying an app with Terraform
- **Skip if:** you guard PVCs and namespaces against replacement

| id | Title | Kind | Stage | Min | Concepts | Assumes | Sources | Learner produces | Checks observe |
|---|---|---|---|---|---|---|---|---|---|
| openshift/pvc-replace | The change that empties a volume | config | failure | 10 | persistent-data, prevent-destroy | Guard what you cannot recreate | `target/terraform-provider-kubernetes/kubernetes/resource_kubernetes_persistent_volume_claim_v1.go#resourceKubernetesPersistentVolumeClaimV1` | `prevent_destroy` and a change that updates in place | the PVC UID is unchanged and the data file is still there |
| openshift/namespace-blast | What destroying a project takes with it | quiz | failure | 6 | namespace-destroy | A project with a quota | `target/terraform-provider-kubernetes/kubernetes/resource_kubernetes_namespace_v1.go:37` | answers after running `plan -destroy` | answers graded against this workspace's plan and the live namespace |

### Module: openshift/helm: Helm releases

- **Assumes:** Helm charts
- **Skip if:** you manage Helm releases with Terraform and handle failed upgrades

| id | Title | Kind | Stage | Min | Concepts | Assumes | Sources | Learner produces | Checks observe |
|---|---|---|---|---|---|---|---|---|---|
| openshift/helm-release | Install a chart | config | happy | 8 | helm-release | Configure the kubernetes provider | `target/terraform-provider-helm/helm/resource_helm_release.go:123` | `helm_release` with values | release `deployed`, app answers through its Route |
| openshift/helm-failed-upgrade | A failed upgrade | config | failure | 10 | helm-release | Install a chart | `target/terraform-provider-helm/helm/resource_helm_release.go:123` | `atomic`, `wait`, `timeout`, a working value | a probe with a bad value rolls back; release `deployed` at the good revision |
| openshift/helm-drift | What Terraform doesn't see in a release | task | failure | 8 | helm-drift | Install a chart | `target/terraform-provider-helm/helm/resource_helm_release.go:624` | commands that find and repair the drift | the live object matches the chart again |

### Module: design/structure: Structuring Terraform for OpenShift

- **Assumes:** the openshift track
- **Skip if:** you already maintain Terraform for several teams and clusters

| id | Title | Kind | Stage | Min | Concepts | Assumes | Sources | Learner produces | Checks observe |
|---|---|---|---|---|---|---|---|---|---|
| design/env-layout | One module, two environments | config | happy | 10 | modules, workspaces | Extract a module | `target/terraform/internal/configs/module_merge.go` | `envs/staging` and `envs/prod` calling `modules/app` | `staging-shop` and `prod-shop` exist with each environment's replicas and image |
| design/environments | Workspaces, directories or modules | quiz | judgment | 8 | workspaces, remote-state | State in the cluster | `target/terraform/internal/command/workspace_select.go#WorkspaceSelectCommand`, `target/terraform/internal/backend/remote-state/kubernetes/backend.go:56` | answers | answer key; the Secret names quoted are checked in the lab |
| design/workspace-mixup | The apply that went to the wrong environment | task | failure | 10 | workspaces, saved-plans | Workspaces, directories or modules | `target/terraform/internal/command/workspace_select.go#WorkspaceSelectCommand` | commands that find and undo it, and a guard | prod restored; a precondition refuses a staging tfvars in the prod workspace |
| design/gitops-boundary | What Terraform should own | quiz | judgment | 8 | gitops-boundary, helm-drift | Install a chart | `target/terraform-provider-kubernetes/docs/guides/getting-started.html.md` | answers | answer key |
| design/cluster-and-workloads | One state for the cluster and its workloads | quiz | failure | 8 | cluster-install, k8s-provider-auth | Configure the kubernetes provider | `target/openshift-api/config/v1/types_infrastructure.go`, `target/terraform-provider-kubernetes/kubernetes/provider.go:97` | answers | answer key, the provider-configuration failure reproduced in the lab |
| design/targeting | After a targeted apply | task | failure | 8 | targeting | Plans in CI: `-out` and exit codes | `target/terraform/internal/command/arguments/extended.go:83` | a full plan, then a converging apply | plan shows no changes; the dependent object matches the config |

### Module: incidents/acme: Incidents on acme's platform

- **Assumes:** the openshift track
- **Skip if:** never; these are the capstones

| id | Title | Kind | Stage | Min | Concepts | Assumes | Sources | Learner produces | Checks observe |
|---|---|---|---|---|---|---|---|---|---|
| incidents/payments-permission-denied | Payments can't read its files | incident | capstone | 15 | projects-namespaces, controller-owned-fields, scc-admission | The plan that never goes clean | `target/openshift-api/security/v1/consts.go#UIDRangeAnnotation` | answers and an evidence command | live cluster and scenario repo |
| incidents/capacity-dips | Capacity drops every time CI runs | incident | capstone | 12 | replicas-vs-hpa, drift, gitops-boundary | Terraform versus the autoscaler | `target/terraform-provider-kubernetes/kubernetes/resource_kubernetes_horizontal_pod_autoscaler_v2.go#resourceKubernetesHorizontalPodAutoscalerV2` | answers and an evidence command | live cluster and scenario repo |
| incidents/stuck-lock | Nobody can apply | incident | capstone | 10 | state-locking, remote-state | A stuck lock | `target/terraform/internal/backend/remote-state/kubernetes/backend.go:56` | answers and an evidence command | the Lease and the scenario's CI log |
| incidents/legacy-cleanup | Shop went down during a cleanup PR | incident | capstone | 15 | count-vs-for-each, namespace-destroy | Remove one item, lose two | `target/terraform/internal/terraform/eval_count.go#evaluateCountExpression` | answers and an evidence command | scenario repo history, state serials, namespace events |
| incidents/staging-in-prod | Staging changes showed up in prod | incident | capstone | 12 | workspaces, saved-plans | The apply that went to the wrong environment | `target/terraform/internal/command/workspace_select.go#WorkspaceSelectCommand` | answers and an evidence command | state Secrets and live objects |
| incidents/hardening-503 | 503s since the security hardening | incident | capstone | 12 | network-policy, module-sources | Lock down a project, keep the Route | `target/terraform-provider-kubernetes/kubernetes/resource_kubernetes_network_policy_v1.go#resourceKubernetesNetworkPolicyV1` | answers and an evidence command | live cluster, router responses, repo history |
| incidents/config-not-live | Yesterday's config change isn't live | incident | capstone | 10 | secrets-config, helm-drift | A config change nobody sees | `target/terraform-provider-kubernetes/kubernetes/resource_kubernetes_config_map_v1_data.go#resourceKubernetesConfigMapV1Data` | answers and an evidence command | live pods and ConfigMap |

## Capstone incidents

| id | Symptom brief | Hidden fault | Fault | Misleading symptom | Signals | When / where / what | Evidence |
|---|---|---|---|---|---|---|---|
| incidents/payments-permission-denied | "payments pods crash with Permission denied on /data since this morning. Nobody deployed payments." | a CI apply of an unrelated change rewrote the `payments` namespace's annotations; OpenShift assigned a new UID range; the next pod restart ran as a uid that doesn't own the volume's files | `ci-apply:namespace-labels`, `pod-restart:payments` | the only change merged was a label on a different namespace | namespace annotation `openshift.io/sa.scc.uid-range`; pod `runAsUser`; file owner on the PVC | when: the CI apply; where: `kubernetes_namespace_v1.payments`; what: annotations managed by Terraform, so SCC annotations stripped | `oc get ns payments -o jsonpath='{.metadata.annotations.openshift\.io/sa\.scc\.uid-range}'` differs from `ls -n /data` owner |
| incidents/capacity-dips | "Every pipeline run, shop's latency spikes for a few minutes. CI only changes docs." | the app team added an HPA with `oc`; every apply resets `replicas` to 2 | `oc-create:hpa-shop`, `ci-apply:docs-only` | the HPA looks broken | Deployment `replicas` history; plan JSON `update` on `spec.0.replicas`; router latency | when: first CI apply after the HPA; where: `kubernetes_deployment_v1.shop` `replicas`; what: Terraform and the HPA both own replicas | `terraform plan` shows `replicas = 6 -> 2` |
| incidents/stuck-lock | "Terraform says 'Error acquiring the state lock' for everyone since lunch." | a CI job was killed mid-apply; its Lease still holds the lock | `ci-apply-killed` | the error names a user who is on holiday | Lease `lock-tfstate-default-acme`; CI log | when: the killed job; where: the Lease in `tf-state`; what: lock not released by a killed process; safe to unlock only after confirming no run is active | `oc get lease -n tf-state -o yaml` shows the holder and acquire time |
| incidents/legacy-cleanup | "shop was down for four minutes this afternoon. The only merge was 'remove legacy project'." | the projects list used `count`; removing an earlier entry shifted indexes, so later projects were destroyed and recreated | `ci-apply:remove-legacy` | the removed project was empty, so the PR looked harmless | plan JSON / CI log with `delete` on `kubernetes_namespace_v1.project[1]`; namespace creation timestamps | when: the CI apply; where: `kubernetes_namespace_v1.project`; what: `count` index shift | namespace `shop` `creationTimestamp` equals the CI apply time; CI log lists the destroy |
| incidents/staging-in-prod | "prod shop is running the staging image with one replica." | the release job ran with `TF_WORKSPACE=prod` but `-var-file=staging.tfvars` | `ci-apply:wrong-varfile` | the image tag looks like a bad image build | state Secret serials; Deployment image and replicas; `managedFields` time | when: the release job; where: workspace `prod`; what: environment selected by two inputs that disagreed | `oc get secret -n tf-state` serials; Deployment image tag `staging` |
| incidents/hardening-503 | "shop returns 503 since the security hardening work. Pods are healthy." | a module version bump added a default-deny NetworkPolicy without an allow for the router namespace | `ci-apply:module-bump` | pods Ready and Service endpoints populated | router 503s; NetworkPolicies in `shop`; module version in `modules.json` | when: the module bump apply; where: `module.project_shop`; what: default deny blocks the router | `oc get networkpolicy -n shop` lists `default-deny` and no router allow |
| incidents/config-not-live | "We changed shop's FEATURE_FLAGS yesterday; the app still serves the old value." | the ConfigMap changed but the pod template didn't, so pods kept the old env | `ci-apply:configmap-only` | the apply reported success | ConfigMap data vs pod env; pod start time | when: the apply; where: `kubernetes_config_map_v1.shop`; what: env from a ConfigMap is read at pod start | pod start time is older than the ConfigMap's `managedFields` time |

## Decisions

- **OpenShift through MicroShift.** The course needs real Route and SCC behaviour; MicroShift 4.20 (OKD) provides both in one container. Lessons that would need Projects, BuildConfigs, ImageStreams or OAuth are deliberate gaps (concept map).
- **Generic providers first.** The core track uses `random`, `local`, `null` and `time` so the language is learned without a cluster, and so it is useful to people who will use Terraform elsewhere. Every other track uses the cluster.
- **Kinds.** `config` (edit `.tf` files, press Run: the lesson's command sequence runs in a persistent workspace), `task` (console commands), `quiz`, `experiment`, `incident`. There are no code lessons in a general-purpose language: Terraform configuration is the code.
- **Incidents are driven by a CI bot.** Faults are real changes committed to the scenario's Terraform repository and applied by a simulated CI job, or real `oc` changes, at a random time. The learner investigates with `terraform`, `oc` and `git`, exactly as on a real platform team.
- **The lab names objects per workspace.** Each workspace gets its own namespaces (`<ws>-...`) and Route hosts (`*.<ws>.apps.lab`), so lessons that create projects are isolated without per-learner clusters.
- **Two experiments only** (`replace-downtime` plus the incident runs): Terraform's interesting behaviour is in plans and state, which `config` and `task` lessons grade directly.
