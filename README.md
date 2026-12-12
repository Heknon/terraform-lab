# Terraform Lab

An interactive, auto-graded course that takes you from your first
`terraform apply` to running Terraform for a team on OpenShift: the plan/apply
loop, state and refactoring, modules and tests, the kubernetes and helm
providers on OpenShift (Routes, SCCs, quotas, CRDs, Helm), and incidents where
something has already gone wrong. Every exercise runs real Terraform against a
real single-node OpenShift cluster (MicroShift 4.20, OKD build). Grading checks
what Terraform planned, what it recorded in state, and what the cluster holds.

It is built with the [interactive-course-builder](https://github.com/heknon/signal-lab/tree/master/skills/interactive-course-builder)
method and reuses the RabbitMQ Lab platform.

## Start

```bash
./lab up                      # build, start MicroShift, prepare it, start the lab (3–5 min the first time)
open http://localhost:8000    # the course
```

You need Docker with privileged containers (MicroShift runs systemd and
CRI-O), about 4 CPUs and 8 GB of memory. While you learn, nothing is
downloaded: Terraform installs providers from a mirror inside the image.

| Command | What |
|---|---|
| `./lab up` / `down` / `reset` | start; stop and keep data; stop and wipe everything |
| `./lab status`, `./lab logs [svc]` | what's running |
| `./lab oc <args>` | `oc` as cluster admin, e.g. `./lab oc get pods -A` |
| `./lab test [lesson...]` | check that every starter fails and every solution passes |

Behind a TLS-intercepting proxy: `LAB_EXTRA_CA=/path/ca.pem ./lab up`.
If Docker Hub rate-limits you: `LAB_REGISTRY=mirror.gcr.io/ ./lab up`.

## The course

| Track | Lessons |
|---|---|
| Terraform from zero | plan/read/apply, variables and expressions, dependencies, provider locks, `for_each` and `moved`, conditions, replacement order, modules, `terraform test` |
| State, refactoring and teams | state surgery, drift, lost state and `import`, `removed`, state in the cluster, stuck locks, plans in CI |
| Terraform on OpenShift | provider auth, project annotations, apps behind Routes, quotas, SCCs, rollouts, config changes, secrets, HPAs, `kubernetes_manifest`, CRDs, network policy, volumes, Helm |
| Judgment | one module for two environments; what Terraform should and shouldn't own |
| Incidents | 7 investigations on the kestrel platform, with a fault injected at a random time |

## How it works

You edit `.tf` files in the browser, then run `terraform` and `oc` in a
console. Commands run in your own workspace: a directory, plus the OpenShift
projects named `<workspace>-*`. Your workspace has its own ServiceAccount,
which can't touch anything outside those projects. **Check** runs the lesson's
checks:

- a fresh `terraform plan`;
- your state and outputs;
- objects in the cluster;
- an HTTPS request through the OpenShift router;
- hidden `terraform test` variants, so a hard-coded answer fails.

Each check explains what it saw.

Incidents run on **kestrel**, a simulated platform team: a Terraform
repository with a CI bot that applies every merge. A fault (someone's commit,
a killed CI job, an `oc` change) lands at a random time; you investigate in a
read-only console with `git`, `terraform` and `oc`, and prove the cause with a
command's output.

## Repository

| Path | What it is |
|---|---|
| `course/` | the design: environment, concept map, outline, adapter, platform |
| `plugins/lessons/` | lessons: `lesson.md` (text, checks, hints), starter and solution files |
| `plugins/scenarios/kestrel/` | the scenario incidents run on |
| `server/tf_lab/` | the API: runner, workspaces, grader, cluster access |
| `web/` | the UI (React, Vite, CodeMirror) |
| `deploy/` | cluster bootstrap (RBAC, admission policy), MicroShift config, the provider pins |
| `scripts/verify_lessons.py` | the lesson test suite: each starter fails, each solution passes |
| `scripts/incident_suite.py` | the drill suite: injects each incident's faults and checks every evidence question |

## Accounts

By default there is no login: one person, one workspace. To host the lab for
several people, set `TF_LAB_AUTH=accounts` and a `TF_LAB_DATABASE_URL`
(PostgreSQL). Each person then gets their own workspace and progress. Read
the limitations in `course/platform.md` first. In short, workspaces can read
each other's objects.
