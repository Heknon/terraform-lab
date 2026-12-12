"""The Terraform Lab API: lessons, workspaces, runs, grading, answers, incidents and the stack."""

from __future__ import annotations

import asyncio
import json
import logging
import re
import time
from pathlib import Path
from typing import Any

from fastapi import FastAPI, HTTPException, Request
from fastapi.responses import FileResponse, StreamingResponse
from fastapi.staticfiles import StaticFiles
from pydantic import BaseModel

from . import __version__, auth, grader, quiz
from .cluster import Cluster
from .config import Settings
from .db import create_db
from .drills import Drills
from .jobs import Job, Jobs
from .lessons import Registry, expand
from .runner import Runner
from .workspaces import Workspaces, ws_for

log = logging.getLogger("tf_lab")


class FilesBody(BaseModel):
    files: dict[str, str] = {}
    delete: list[str] = []


class SetupBody(BaseModel):
    fresh: bool = False  # ignore the saved draft, start from the starter files


class RunBody(BaseModel):
    files: dict[str, str] | None = None
    delete: list[str] = []
    command: str | None = None  # a quick command instead of the lesson's run command


class CommandBody(BaseModel):
    line: str


class AnswerBody(BaseModel):
    question: str
    answer: str | list[str]


class Lab:
    """Everything a request handler needs, in one place (also used by scripts and tests)."""

    def __init__(self, settings: Settings):
        self.settings = settings
        self.registry = Registry(settings.plugins_dir, settings.lesson_packs)
        self.registry.load()
        self.runner = Runner(settings)
        self.cluster = Cluster(settings)
        self.workspaces = Workspaces(settings, self.runner, self.cluster)
        self.jobs = Jobs()
        self.scenario = None
        self.drills: Drills | None = None
        self.bootstrapped: str | None = None

    async def start(self) -> None:
        if self.settings.bootstrap:
            try:
                await self.cluster.bootstrap()
                self.bootstrapped = "ok"
            except Exception as e:
                self.bootstrapped = f"failed: {e}"
                log.error("cluster bootstrap failed: %s", e)
        if self.settings.scenario_enabled and (self.settings.plugins_dir / "scenarios" / "kestrel").exists():
            from .scenario import Scenario
            self.scenario = Scenario(self, self.settings.plugins_dir / "scenarios" / "kestrel")
            self.drills = Drills(self.scenario.apply, self.scenario.load, self.scenario.reset, self.scenario.query)
            await self.scenario.start()

    def lesson(self, lesson_id: str):
        if self.settings.reload:
            self.registry.maybe_reload()
        lesson = self.registry.get(lesson_id)
        if lesson is None:
            raise HTTPException(404, f"No lesson {lesson_id}")
        return lesson

    async def grade(self, ws: str, lesson, job: Job | None = None) -> list[dict]:
        if job:
            job.set(status="grading")
        checks, observed = await grader.evaluate(self, ws, lesson, job)
        if job:
            job.set(checks=checks, observed=observed)
        return checks

    async def live_value(self, ws: str, q: dict) -> tuple[bool, str]:
        spec = q.get("live") or {}
        code, out, err = await self.runner.run(ws, expand(spec["command"], self.workspaces.values(ws)), self.workspaces.env(ws), timeout=60)
        if code != 0:
            return False, f"Could not read the live value: {grader.first_error(err or out)}"
        value = out.strip()
        if spec.get("regex"):
            m = re.search(spec["regex"], value, re.M)
            if not m:
                return False, "The workspace doesn't show that value yet."
            value = m.group(1) if m.groups() else m.group(0)
        return True, value


def create_app(settings: Settings | None = None) -> FastAPI:
    settings = settings or Settings()
    lab = Lab(settings)
    app = FastAPI(title="Terraform Lab", version=__version__)
    db = create_db(settings.database_url)
    app.state.lab, app.state.db = lab, db
    auth.install(app, settings, db)

    @app.on_event("startup")
    async def _start() -> None:
        await lab.start()

    # ------------------------------------------------------------ helpers

    def ws_of(request: Request) -> str:
        user = getattr(request.state, "user", None)
        return ws_for(user.id if (user and settings.auth == "accounts") else None, settings.default_ws)

    def user_id(request: Request) -> str | None:
        user = getattr(request.state, "user", None)
        return user.id if user else None

    async def draft(request: Request, lesson_id: str) -> dict[str, str] | None:
        uid = user_id(request)
        if not uid:
            return None
        raw = await db.get_draft(uid, lesson_id)
        try:
            data = json.loads(raw) if raw else None
            return data if isinstance(data, dict) else None
        except ValueError:
            return None

    async def save_draft(request: Request, lesson_id: str, files: dict[str, str]) -> None:
        uid = user_id(request)
        if uid:
            await db.put_draft(uid, lesson_id, json.dumps(files))

    def require_ready(ws: str, lesson) -> None:
        if not lab.workspaces.lesson_ready(ws, lesson.id):
            raise HTTPException(409, "Set this lesson up first: the workspace holds another lesson.")

    # ------------------------------------------------------------ meta

    @app.get("/api/meta")
    async def meta(request: Request) -> dict:
        user = getattr(request.state, "user", None)
        ws = ws_for(user.id if (user and settings.auth == "accounts") else None, settings.default_ws)
        return {
            "version": __version__, "runner": lab.runner.mode, "ws": ws, "apps_domain": settings.apps_domain,
            "scenario": lab.scenario.public() if lab.scenario else None, "plugin_errors": lab.registry.errors,
            "bootstrap": lab.bootstrapped, "environment": settings.environment,
        }

    health_cache: dict[str, Any] = {"t": 0.0, "v": None}

    @app.get("/api/health")
    async def health() -> dict:
        if time.time() - health_cache["t"] < 5 and health_cache["v"]:
            return health_cache["v"]
        (c_ok, c_detail), (r_ok, r_detail) = await asyncio.gather(lab.cluster.healthy(), lab.runner.healthy())
        v = {"cluster": {"ok": c_ok, "detail": c_detail}, "runner": {"ok": r_ok, "detail": r_detail, "mode": lab.runner.mode}}
        if lab.scenario:
            v["scenario"] = lab.scenario.health()
        health_cache.update(t=time.time(), v=v)
        return v

    @app.get("/api/course")
    async def course() -> list[dict]:
        if settings.reload:
            lab.registry.maybe_reload()
        return lab.registry.course()

    @app.get("/api/stack")
    async def stack() -> dict:
        try:
            version = await lab.cluster.version()
        except Exception as e:
            version = {"error": str(e)[:200]}
        from .grader import CHECKS
        return {
            "cluster": version, "router": settings.router_url, "api_server": settings.api_server, "runner": lab.runner.mode,
            "packs": [{"id": p.id, "title": p.manifest.get("title", p.id), "lessons": sum(len(m.get("lessons") or []) for m in p.modules), "path": str(p.path)} for p in lab.registry.packs.values()],
            "check_types": sorted(set(CHECKS) | grader.DEFERRED), "errors": lab.registry.errors,
            "scenario": lab.scenario.public() if lab.scenario else None,
        }

    # ------------------------------------------------------------ lessons and workspaces

    @app.get("/api/lessons/{pack}/{slug}")
    async def get_lesson(pack: str, slug: str, request: Request) -> dict:
        lesson = lab.lesson(f"{pack}/{slug}")
        out = lesson.public()
        saved = await draft(request, lesson.id)
        if saved:
            out["draft"] = [{"path": k, "content": v} for k, v in saved.items()]
        # Placeholders the learner sees in prose: their own workspace id and apps domain.
        values = lab.workspaces.values(ws_of(request))
        out["body"] = expand(out["body"], values)
        out["hints"] = expand(out["hints"], values)
        if out.get("quiz"):
            out["quiz"] = expand(out["quiz"], values)
        out["checks"] = expand(out["checks"], values)
        return out

    @app.get("/api/lessons/{pack}/{slug}/workspace")
    async def workspace(pack: str, slug: str, request: Request) -> dict:
        lesson = lab.lesson(f"{pack}/{slug}")
        ws = ws_of(request)
        st = lab.workspaces.state(ws)
        ready = st.get("lesson") == lesson.id
        last = lab.jobs.last_run(ws, lesson.id)
        return {
            "ws": ws, "ready": ready, "current": st.get("lesson"), "busy": lab.jobs.busy(ws),
            "files": lab.workspaces.files(ws) if ready else [],
            "history": [h for h in lab.workspaces.history(ws) if h.get("t", 0) >= st.get("set_up_at", 0)][-50:] if ready else [],
            "last_run": last.summary() if last else None,
        }

    @app.post("/api/lessons/{pack}/{slug}/setup")
    async def setup(pack: str, slug: str, body: SetupBody, request: Request) -> dict:
        lesson = lab.lesson(f"{pack}/{slug}")
        ws = ws_of(request)
        files = None if body.fresh else await draft(request, lesson.id)
        if body.fresh:
            await save_draft(request, lesson.id, lesson.starter_files())

        async def work(job: Job) -> None:
            await lab.workspaces.setup(ws, lesson, job, files)

        return lab.jobs.start(ws, lesson.id, "setup", f"Set up {lesson.title}", work).summary()

    @app.put("/api/lessons/{pack}/{slug}/files")
    async def put_files(pack: str, slug: str, body: FilesBody, request: Request) -> dict:
        lesson = lab.lesson(f"{pack}/{slug}")
        ws = ws_of(request)
        require_ready(ws, lesson)
        try:
            lab.workspaces.write_files(ws, body.files, body.delete)
        except ValueError as e:
            raise HTTPException(400, str(e))
        current = {f["path"]: f["content"] for f in lab.workspaces.files(ws)}
        await save_draft(request, lesson.id, {k: v for k, v in current.items() if not k.startswith("terraform.tfstate")})
        return {"ok": True}

    @app.post("/api/lessons/{pack}/{slug}/run")
    async def run(pack: str, slug: str, body: RunBody, request: Request) -> dict:
        lesson = lab.lesson(f"{pack}/{slug}")
        ws = ws_of(request)
        require_ready(ws, lesson)
        if body.files is not None:
            try:
                lab.workspaces.write_files(ws, body.files, body.delete)
            except ValueError as e:
                raise HTTPException(400, str(e))
            await save_draft(request, lesson.id, {f["path"]: f["content"] for f in lab.workspaces.files(ws) if not f["path"].startswith("terraform.tfstate")})
        command = body.command or lesson.run_command
        quick = body.command is not None

        async def work(job: Job) -> None:
            code = await lab.workspaces.stream(ws, command, job, timeout=lesson.runtime.get("timeout"))
            job.set(exit_code=code)
            lab.workspaces.record(ws, {"line": command, "code": code, "output": "\n".join(l["text"] for l in job.output[-80:])[-4000:], "t": time.time()})
            if not quick:
                await lab.grade(ws, lesson, job)

        return lab.jobs.start(ws, lesson.id, "run" if not quick else "command", command[:80], work).summary()

    @app.post("/api/lessons/{pack}/{slug}/command")
    async def command(pack: str, slug: str, body: CommandBody, request: Request) -> dict:
        lesson = lab.lesson(f"{pack}/{slug}")
        ws = ws_of(request)
        require_ready(ws, lesson)
        line = body.line.strip()
        if not line:
            raise HTTPException(400, "Empty command")

        async def work(job: Job) -> None:
            started = time.time()
            code = await lab.workspaces.stream(ws, line, job, timeout=lesson.runtime.get("timeout"), echo=False)
            job.set(exit_code=code)
            out = "\n".join(l["text"] for l in job.output if l["stream"] in ("stdout", "stderr"))
            lab.workspaces.record(ws, {"line": line, "code": code, "output": out[-4000:], "t": started, "duration_ms": round((time.time() - started) * 1000)})

        return lab.jobs.start(ws, lesson.id, "console", line[:80], work).summary()

    @app.post("/api/lessons/{pack}/{slug}/check")
    async def check(pack: str, slug: str, request: Request) -> dict:
        lesson = lab.lesson(f"{pack}/{slug}")
        ws = ws_of(request)
        require_ready(ws, lesson)

        async def work(job: Job) -> None:
            await lab.grade(ws, lesson, job)

        return lab.jobs.start(ws, lesson.id, "check", "Check", work).summary()

    @app.get("/api/lessons/{pack}/{slug}/inspect")
    async def inspect(pack: str, slug: str, request: Request) -> dict:
        """What the inspector shows: resources in state and objects in the workspace's namespaces."""
        lesson = lab.lesson(f"{pack}/{slug}")
        ws = ws_of(request)
        if not lab.workspaces.lesson_ready(ws, lesson.id):
            return {"state": [], "objects": [], "namespaces": []}
        out: dict[str, Any] = {"state": [], "objects": [], "namespaces": []}
        if not lab.jobs.busy(ws):
            await lab.runner.run(ws, "mkdir -p .lab && (test -d .terraform && terraform show -json -no-color 2>/dev/null || echo '{}') > .lab/inspect.json", lab.workspaces.env(ws), timeout=60)
            try:
                js = (lab.workspaces.dir(ws) / ".lab" / "inspect.json").read_text()
                data = json.loads(js) if js.strip().startswith("{") else {}
                out["state"] = [{"address": r["address"], "type": r["type"], "id": (r.get("values") or {}).get("id")}
                                for r in grader.state_resources((data.get("values") or {}).get("root_module"))]
            except ValueError:
                pass
        try:
            nss = await lab.cluster.namespaces(f"{ws}-")
            out["namespaces"] = [n["metadata"]["name"] for n in nss]
            for ns in out["namespaces"][:8]:
                items = await lab.cluster.list("deployments,services,routes,configmaps,secrets,pods,persistentvolumeclaims,horizontalpodautoscalers,networkpolicies,resourcequotas", ns)
                for o in items:
                    if o["kind"] == "ConfigMap" and o["metadata"]["name"] in ("kube-root-ca.crt", "openshift-service-ca.crt"):
                        continue
                    if o["kind"] == "Secret" and o.get("type", "").startswith("kubernetes.io/"):
                        continue
                    out["objects"].append({"kind": o["kind"], "namespace": ns, "name": o["metadata"]["name"], "status": _status(o),
                                           "manager": _manager(o)})
        except Exception as e:
            out["error"] = str(e)[:200]
        return out

    # ------------------------------------------------------------ jobs

    @app.get("/api/jobs/{job_id}")
    async def get_job(job_id: str) -> dict:
        job = lab.jobs.get(job_id)
        if not job:
            raise HTTPException(404, "No such job")
        return job.snapshot()

    @app.get("/api/jobs/{job_id}/events")
    async def job_events(job_id: str):
        job = lab.jobs.get(job_id)
        if not job:
            raise HTTPException(404, "No such job")
        q: asyncio.Queue = asyncio.Queue()

        async def stream():
            job.subscribers.append(q)
            try:
                yield _sse("snapshot", job.snapshot())
                if job.status in ("done", "error"):
                    yield _sse("end", job.summary())
                    return
                while True:
                    try:
                        event, data = await asyncio.wait_for(q.get(), timeout=15)
                    except asyncio.TimeoutError:
                        yield ": keep-alive\n\n"
                        continue
                    yield _sse(event, data)
                    if event == "end":
                        return
            finally:
                if q in job.subscribers:
                    job.subscribers.remove(q)

        return StreamingResponse(stream(), media_type="text/event-stream", headers={"Cache-Control": "no-cache", "X-Accel-Buffering": "no"})

    # ------------------------------------------------------------ answers, incidents, experiments

    @app.post("/api/lessons/{pack}/{slug}/answer")
    async def answer(pack: str, slug: str, body: AnswerBody, request: Request) -> dict:
        lesson = lab.lesson(f"{pack}/{slug}")
        ws = ws_of(request)
        activity = lab.drills.last.get(lesson.id) if lab.drills else None

        async def live(q: dict):
            return await lab.live_value(ws, q)

        async def evidence(q: dict, command: str):
            if not lab.scenario:
                return False, "The incident scenario isn't running."
            return await lab.scenario.evidence(q, command)

        try:
            out = await quiz.grade(lesson, body.question, body.answer, activity=activity, live=live, evidence=evidence)
        except KeyError:
            raise HTTPException(404, "Unknown question")
        if out.get("correct") and lab.drills and lesson.kind in ("experiment", "incident"):
            user = getattr(request.state, "user", None)
            lab.drills.record(lesson.id, user.display_name if user else "you", body.question)
        return out

    @app.get("/api/activity")
    async def activity(lesson: str | None = None) -> dict:
        if not lab.drills:
            return {"current": None, "last": None}
        last = lab.drills.last.get(lesson) if lesson else None
        return {"current": lab.drills.state(), "last": last.public() if last and last is not lab.drills.current else None}

    @app.post("/api/lessons/{pack}/{slug}/start")
    async def start_activity(pack: str, slug: str, request: Request) -> dict:
        lesson = lab.lesson(f"{pack}/{slug}")
        if not lab.drills or lesson.kind not in ("experiment", "incident"):
            raise HTTPException(400, "This lesson has nothing to start.")
        user = getattr(request.state, "user", None)
        spec = lesson.meta.get(lesson.kind) or {}
        try:
            act = lab.drills.start(lesson.kind, lesson.id, lesson.title, user.display_name if user else "you", spec)
        except RuntimeError as e:
            raise HTTPException(409, str(e))
        return {"activity": act.public()}

    @app.post("/api/activity/stop")
    async def stop_activity() -> dict:
        if lab.drills:
            await lab.drills.stop("Stopped by a learner")
        return {"ok": True}

    @app.get("/api/scenario")
    async def scenario_state() -> dict:
        if not lab.scenario:
            raise HTTPException(404, "No scenario")
        return lab.scenario.status()

    @app.post("/api/scenario/reset")
    async def scenario_reset() -> dict:
        if not lab.scenario:
            raise HTTPException(404, "No scenario")
        if lab.drills and lab.drills.busy():
            raise HTTPException(409, "An incident or experiment is running; stop it first.")
        asyncio.create_task(lab.scenario.reset())
        return {"ok": True}

    @app.post("/api/scenario/console")
    async def scenario_console(body: CommandBody) -> dict:
        if not lab.scenario:
            raise HTTPException(404, "No scenario")
        return await lab.scenario.console(body.line.strip())

    # ------------------------------------------------------------ SPA

    static = settings.static_dir
    if static.exists():
        if (static / "assets").exists():
            app.mount("/assets", StaticFiles(directory=static / "assets"), name="assets")

        @app.get("/{path:path}")
        async def spa(path: str):
            if path.startswith("api/"):
                raise HTTPException(404)
            target = (static / path).resolve()
            if path and target.is_file() and static.resolve() in target.parents:
                return FileResponse(target)
            return FileResponse(static / "index.html", headers={"Cache-Control": "no-cache"})

    return app


def _sse(event: str, data: Any) -> str:
    return f"event: {event}\ndata: {json.dumps(data, default=str)}\n\n"


def _status(o: dict) -> str:
    k, st, spec = o["kind"], o.get("status") or {}, o.get("spec") or {}
    if k == "Deployment":
        return f"{st.get('availableReplicas', 0)}/{spec.get('replicas', 0)} available"
    if k == "Pod":
        return st.get("phase", "")
    if k == "Route":
        ing = (st.get("ingress") or [{}])[0]
        adm = next((c.get("status") for c in ing.get("conditions") or [] if c.get("type") == "Admitted"), "?")
        return f"{spec.get('host', '')} admitted={adm}"
    if k == "PersistentVolumeClaim":
        return st.get("phase", "")
    if k == "HorizontalPodAutoscaler":
        return f"{st.get('currentReplicas', 0)} replicas ({spec.get('minReplicas', 1)}-{spec.get('maxReplicas')})"
    if k == "ResourceQuota":
        return ", ".join(f"{r} {st.get('used', {}).get(r, '0')}/{v}" for r, v in (st.get("hard") or {}).items())[:120]
    return ""


def _manager(o: dict) -> str:
    managers = [m.get("manager", "") for m in o.get("metadata", {}).get("managedFields") or [] if m.get("operation") in ("Apply", "Update")]
    people = [m for m in managers if m in ("HashiCorp", "Terraform") or m.startswith("kubectl") or m == "oc"]
    return ", ".join(dict.fromkeys(people))
