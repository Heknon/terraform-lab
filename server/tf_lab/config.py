from __future__ import annotations

import os
from dataclasses import dataclass, field
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]


def _list(name: str, default: str = "") -> list[str]:
    return [x.strip() for x in os.getenv(name, default).split(",") if x.strip()]


def _bool(name: str, default: bool) -> bool:
    return os.getenv(name, str(default)).lower() in ("1", "true", "yes", "on")


def _env(name: str, default: str = "") -> str:
    return os.getenv(name, default)


@dataclass
class Settings:
    port: int = field(default_factory=lambda: int(_env("TF_LAB_PORT", "8000")))
    plugins_dir: Path = field(default_factory=lambda: Path(_env("TF_LAB_PLUGINS_DIR", str(ROOT / "plugins"))))
    static_dir: Path = field(default_factory=lambda: Path(_env("TF_LAB_STATIC_DIR", str(ROOT / "web" / "dist"))))
    lesson_packs: list[str] = field(default_factory=lambda: _list("TF_LAB_LESSON_PACKS"))
    reload: bool = field(default_factory=lambda: _bool("TF_LAB_RELOAD", False))

    # Where workspaces live. The lab writes files here; the runner executes in it.
    workspaces_dir: Path = field(default_factory=lambda: Path(_env("TF_LAB_WORKSPACES", "/workspaces")))
    # Empty: run commands in-process (development). Otherwise the runner service URL.
    runner_url: str = field(default_factory=lambda: _env("TF_LAB_RUNNER_URL", ""))
    run_timeout: float = field(default_factory=lambda: float(_env("TF_LAB_RUN_TIMEOUT", "120")))
    # Terraform CLI config the runner uses (filesystem mirror, no registry access).
    terraformrc: str = field(default_factory=lambda: _env("TF_LAB_TERRAFORMRC", "/etc/tf-lab/terraformrc"))
    # Extra PATH entries for in-process execution (terraform, oc).
    tool_path: str = field(default_factory=lambda: _env("TF_LAB_TOOL_PATH", ""))

    # The cluster. The lab uses an admin kubeconfig for setup, reads and chaos; learners
    # get a per-workspace ServiceAccount token.
    admin_kubeconfig: str = field(default_factory=lambda: _env("TF_LAB_ADMIN_KUBECONFIG", "/etc/tf-lab/admin.kubeconfig"))
    # API server URL as the runner reaches it (written into workspace kubeconfigs).
    api_server: str = field(default_factory=lambda: _env("TF_LAB_API_SERVER", "https://microshift:6443"))
    # The OpenShift router, as the lab and runner reach it, and the apps domain.
    router_url: str = field(default_factory=lambda: _env("TF_LAB_ROUTER_URL", "http://microshift"))
    apps_domain: str = field(default_factory=lambda: _env("TF_LAB_APPS_DOMAIN", "apps.lab"))
    # Workspace id used in single-user mode.
    default_ws: str = field(default_factory=lambda: _env("TF_LAB_DEFAULT_WS", "lab1"))
    bootstrap: bool = field(default_factory=lambda: _bool("TF_LAB_BOOTSTRAP", True))

    # Persistence and accounts
    database_url: str = field(default_factory=lambda: _env("TF_LAB_DATABASE_URL", ""))
    auth: str = field(default_factory=lambda: _env("TF_LAB_AUTH", "open"))  # open | accounts
    signup: str = field(default_factory=lambda: _env("TF_LAB_SIGNUP", "open"))
    admin_username: str = field(default_factory=lambda: _env("TF_LAB_ADMIN_USERNAME", ""))
    admin_password: str = field(default_factory=lambda: _env("TF_LAB_ADMIN_PASSWORD", ""))
    cookie_secure: bool = field(default_factory=lambda: _bool("TF_LAB_COOKIE_SECURE", False))
    scenario_control: str = field(default_factory=lambda: _env("TF_LAB_SCENARIO_CONTROL", "everyone"))
    scenario_enabled: bool = field(default_factory=lambda: _bool("TF_LAB_SCENARIO", True))
    # The kestrel scenario's repository and CI checkout. It applies with the admin kubeconfig,
    # so it must not be under workspaces_dir, which the runner (and so every learner) can read.
    scenario_dir: str = field(default_factory=lambda: _env("TF_LAB_SCENARIO_DIR", "/var/lib/tf-lab-scenario"))
    fault_ttl_s: int = field(default_factory=lambda: int(_env("TF_LAB_FAULT_TTL", "900")))
    environment: str = field(default_factory=lambda: _env("TF_LAB_ENVIRONMENT", "lab"))
