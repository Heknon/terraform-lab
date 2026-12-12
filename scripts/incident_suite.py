"""Incident suite: run each incident's (and the experiment's) faults against the kestrel scenario,
then check every evidence question with a reference command, the way a learner would answer.

Run with the lab's environment and the API server stopped (it shares the scenario directory):

    cd server && . lab.env && python ../scripts/incident_suite.py [lesson ids]

Timelines are compressed: steps run in order with short waits, not at their random times.
"""

from __future__ import annotations

import asyncio
import re
import sys
import time
from pathlib import Path
from types import SimpleNamespace

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "server"))

from tf_lab.cluster import Cluster  # noqa: E402
from tf_lab.config import Settings  # noqa: E402
from tf_lab.lessons import Registry  # noqa: E402
from tf_lab.scenario import Scenario  # noqa: E402

# Reference answers: evidence question id -> (command, seconds to wait after the faults).
REFERENCE: dict[str, dict[str, str]] = {
    "incidents/payments-permission-denied": {"evidence": "grep -rn uid-range ci/runs"},
    "incidents/capacity-dips": {"evidence": "terraform plan -no-color -var-file=prod.tfvars"},
    "incidents/stuck-lock": {"evidence": "oc get lease -n tf-state lock-tfstate-default-kestrel -o yaml"},
    "incidents/legacy-cleanup": {"evidence": "grep -rn must ci/runs"},
    "incidents/staging-in-prod": {"evidence": "grep -rn -A1 'workspace:  default' ci/runs"},
    "incidents/hardening-503": {"evidence": "oc get networkpolicy -n kestrel-shop"},
    "incidents/config-not-live": {"reached": "oc get configmap web-config -n kestrel-shop -o yaml"},
}
# Extra checks on the live system after the faults: (description, console command, regex).
SYMPTOMS: dict[str, list[tuple[str, str, str]]] = {
    "incidents/payments-permission-denied": [("payments crashes", "oc logs -n kestrel-payments deploy/web --tail=5", r"Permission denied")],
    "incidents/capacity-dips": [("an HPA outside the repo", "oc get hpa -n kestrel-shop", r"\bweb\b")],
    "incidents/stuck-lock": [("CI now fails on the lock", "grep -rln 'Error acquiring the state lock' ci/runs", r"ci/runs/")],
    "incidents/legacy-cleanup": [("shop namespace recreated", "oc get ns kestrel-shop", r"kestrel-shop")],
    "incidents/staging-in-prod": [("prod runs 2.0", "oc get deployment web -n kestrel-shop -o jsonpath={.spec.template.spec.containers[0].image}", r":2\.0$")],
    "incidents/hardening-503": [("default deny exists", "oc get networkpolicy default-deny -n kestrel-shop", r"default-deny")],
    "incidents/config-not-live": [("pods kept the old env", "oc get pods -n kestrel-shop -l app=web -o jsonpath={.items[0].metadata.name}", r"web-")],
    "openshift/replace-downtime": [("storefront replaced web", "oc get deployment -n kestrel-shop", r"storefront")],
}
WAIT_AFTER = {"incidents/capacity-dips": 30, "incidents/payments-permission-denied": 25, "incidents/stuck-lock": 30,
              "incidents/legacy-cleanup": 10, "openshift/replace-downtime": 10}


async def run_one(sc: Scenario, lesson) -> list[str]:
    fails: list[str] = []
    spec = lesson.meta.get(lesson.kind) or {}
    print(f"== {lesson.id}")
    started = time.time()
    if lesson.kind == "experiment":
        steps = [{"set": spec.get("inject") or {}}] + list(spec.get("steps") or [])
    else:
        steps = spec.get("timeline") or []
    for step in steps:
        if step.get("set"):
            print(f"   fault {list(step['set'])}")
            await sc.apply(step["set"])
            await asyncio.sleep(3)
    await asyncio.sleep(WAIT_AFTER.get(lesson.id, 5))
    if lesson.kind == "experiment":
        dips = [r for r in sc.samples["shop"] if r[0] >= started and not (200 <= r[1] < 400)]
        print(f"   shop non-2xx samples during the releases: {len(dips)}")
        if not dips:
            fails.append(f"{lesson.id}: no downtime observed (the experiment's point)")
    for desc, cmd, rx in SYMPTOMS.get(lesson.id, []):
        r = await sc.console(cmd)
        ok = r["code"] == 0 and re.search(rx, r["output"], re.M)
        print(f"   {'ok ' if ok else 'X  '} symptom: {desc}")
        if not ok:
            fails.append(f"{lesson.id}: symptom '{desc}' not seen: {r['output'][-300:]}")
    questions = (lesson.meta.get("quiz") or {}).get("questions") or []
    for q in questions:
        if q.get("kind") != "evidence":
            continue
        cmd = REFERENCE.get(lesson.id, {}).get(q["id"])
        if not cmd:
            fails.append(f"{lesson.id}: no reference command for evidence question {q['id']}")
            continue
        if q.get("must_match") and not re.search(q["must_match"], cmd):
            fails.append(f"{lesson.id}: reference command doesn't match must_match")
        ok, why = False, ""
        for _ in range(4):  # a plan can collide with a CI run's lock
            ok, why = await sc.evidence(q, cmd)
            if ok:
                break
            await asyncio.sleep(8)
        print(f"   {'ok ' if ok else 'X  '} evidence {q['id']}: {cmd}")
        if not ok:
            fails.append(f"{lesson.id}: evidence {q['id']} failed: {why}")
    for t in sc.loops:
        t.cancel()
    t0 = time.time()
    await sc.reset()
    print(f"   reset: {sc.detail} in {time.time() - t0:.0f}s")
    if not sc.ready:
        fails.append(f"{lesson.id}: reset failed: {sc.detail}")
    return fails


async def main(ids: list[str]) -> int:
    settings = Settings()
    cluster = Cluster(settings)
    lab = SimpleNamespace(settings=settings, cluster=cluster)
    registry = Registry(settings.plugins_dir)
    registry.load()
    sc = Scenario(lab, settings.plugins_dir / "scenarios" / "kestrel")
    await sc.start()
    while not sc.ready and "failed" not in sc.detail:
        await asyncio.sleep(2)
    if not sc.ready:
        print("scenario didn't start:", sc.detail)
        return 1
    lessons = [l for l in registry.lessons.values() if l.kind in ("incident", "experiment")]
    if ids:
        lessons = [l for l in lessons if l.id in ids]
    fails: list[str] = []
    for lesson in lessons:
        fails += await run_one(sc, lesson)
    print()
    for f in fails:
        print("FAIL", f)
    print(f"{len(lessons)} drills, {len(fails)} failures")
    return 1 if fails else 0


if __name__ == "__main__":
    sys.exit(asyncio.run(main(sys.argv[1:])))
