import { Puzzle, Server } from "lucide-react";
import { api } from "../api";
import { useLab } from "../context";
import { useAsync } from "../lib/hooks";
import TopBar from "../components/TopBar";

export default function StackPage() {
  const { meta, health } = useLab();
  const stack = useAsync(api.stack, []);
  const s = stack.data;
  const server = s?.cluster?.serverVersion;
  return (
    <div className="app">
      <TopBar crumbs={[{ label: "Stack" }]} />
      <main className="page">
        <div className="stack-page">
          <h1>Stack</h1>
          <p className="muted">What your lessons run against. Everything here runs locally; nothing is fetched from the internet while you learn.</p>

          <section className="card" style={{ padding: 16, marginBottom: 16 }}>
            <h2 className="row" style={{ gap: 8, fontSize: 15, marginBottom: 10 }}><Server style={{ width: 16, height: 16 }} />Cluster and runner</h2>
            <table className="env-table"><tbody>
              <tr><td>cluster</td><td>{server ? `MicroShift (OKD), Kubernetes ${server.gitVersion}` : s?.cluster?.error ?? "…"} <span className={`dot ${health?.cluster.ok ? "dot-ok" : health ? "dot-err" : "dot-idle"}`} /></td></tr>
              <tr><td>API server</td><td className="mono">{s?.api_server}</td></tr>
              <tr><td>router</td><td className="mono">{s?.router} · Route hosts are <code>&lt;route&gt;-&lt;namespace&gt;.{meta?.apps_domain}</code></td></tr>
              <tr><td>runner</td><td>{s?.runner === "remote" ? "separate container (non-root, read-only root, no capabilities)" : "in-process (development)"} <span className={`dot ${health?.runner.ok ? "dot-ok" : health ? "dot-err" : "dot-idle"}`} /></td></tr>
              <tr><td>your workspace</td><td><span className="mono">{meta?.ws}</span>: namespaces <code>{meta?.ws}-*</code>, ServiceAccount <code>ws-{meta?.ws}</code></td></tr>
              <tr><td>tools</td><td>terraform 1.17, oc / kubectl, git, jq, curl; providers from a local mirror (kubernetes, helm, random, local, null, time, tls)</td></tr>
              {meta?.bootstrap && meta.bootstrap !== "ok" && <tr><td>bootstrap</td><td className="term-err">{meta.bootstrap}</td></tr>}
            </tbody></table>
          </section>

          <section className="card" style={{ padding: 16, marginBottom: 16 }}>
            <h2 className="row" style={{ gap: 8, fontSize: 15, marginBottom: 10 }}><Puzzle style={{ width: 16, height: 16 }} />Lesson packs</h2>
            <table className="data-table"><thead><tr><th>Pack</th><th>Lessons</th><th>Folder</th></tr></thead>
              <tbody>{s?.packs.map((p) => <tr key={p.id}><td>{p.title}</td><td>{p.lessons}</td><td className="mono small">{p.path}</td></tr>)}</tbody></table>
            {s?.scenario && <p className="small" style={{ marginTop: 10 }}>Scenario: <b>{s.scenario.title}</b>. {s.scenario.description}</p>}
            <p className="small subtle" style={{ marginTop: 10 }}>Check types: {s?.check_types.join(", ")}</p>
            {s?.errors.length ? <div className="banner" style={{ marginTop: 10 }}>{s.errors.map((e) => <div key={e}>{e}</div>)}</div> : null}
          </section>
        </div>
      </main>
    </div>
  );
}
