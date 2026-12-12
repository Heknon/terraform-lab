import { Link } from "react-router-dom";
import { ArrowRight } from "lucide-react";
import { api, type Pack } from "../api";
import { useLab, type FlatLesson } from "../context";
import { lessonState, progress, useProgress, type Progress } from "../lib/progress";
import TopBar from "../components/TopBar";
import { InlineCode, KindLabel, StateIcon } from "../components/ui";

function nextLesson(lessons: FlatLesson[], p: Progress): FlatLesson | undefined {
  const open = (l: FlatLesson) => lessonState(p, l.id) === "todo";
  const last = lessons.findIndex((l) => l.id === p.last);
  if (last >= 0 && lessonState(p, lessons[last].id) === "todo") return lessons[last];
  return lessons.slice(last + 1).find(open) ?? lessons.find(open);
}

function Bar({ done, known, total, width }: { done: number; known: number; total: number; width?: number }) {
  return (
    <div className="progress-bar" style={width ? { width } : undefined} role="progressbar" aria-valuemin={0} aria-valuemax={total} aria-valuenow={done + known}>
      <span className="done" style={{ width: `${(done / Math.max(1, total)) * 100}%` }} />
      <span className="known" style={{ width: `${(known / Math.max(1, total)) * 100}%` }} />
    </div>
  );
}

function Track({ pack }: { pack: Pack }) {
  const p = useProgress();
  const all = pack.modules.flatMap((m) => m.lessons);
  const done = all.filter((l) => p.completed[l.id]).length;
  const known = all.filter((l) => p.known[l.id]).length;
  return (
    <section className="track" aria-labelledby={`track-${pack.id}`}>
      <header className="track-head">
        <h2 id={`track-${pack.id}`}>{pack.title}</h2>
        <span className="track-count">{done + known} / {all.length}</span>
        <Bar done={done} known={known} total={all.length} width={88} />
      </header>
      <div className="track-body">
        {pack.modules.map((m) => {
          const ids = m.lessons.map((l) => l.id);
          const settled = ids.every((i) => lessonState(p, i) !== "todo");
          const anyKnown = ids.some((i) => p.known[i]);
          return (
            <div key={m.id} className="module">
              <div className="module-info">
                <h3>{m.title}</h3>
                {m.description && <p className="assumes">{m.description}</p>}
                {!settled ? (
                  <button className="link-btn" onClick={() => progress.setKnown(ids, true)}>Skip module</button>
                ) : anyKnown ? (
                  <button className="link-btn" onClick={() => progress.setKnown(ids, false)}>Undo skip</button>
                ) : null}
              </div>
              <ul className="lesson-list">
                {m.lessons.map((l) => (
                  <li key={l.id}>
                    <Link to={`/learn/${l.id}`} onMouseEnter={() => api.prefetchLesson(l.id)} className="lesson-row" title={l.summary}>
                      <StateIcon state={lessonState(p, l.id)} />
                      <span className="title"><InlineCode text={l.title} /></span>
                      <span className="meta">{l.kind !== "config" && <KindLabel kind={l.kind} />}<span className="mins">{l.minutes} min</span></span>
                    </Link>
                  </li>
                ))}
              </ul>
            </div>
          );
        })}
      </div>
    </section>
  );
}

export default function Home() {
  const { meta, health, course, lessons, error } = useLab();
  const p = useProgress();
  const next = nextLesson(lessons, p);
  const total = lessons.length;
  const done = lessons.filter((l) => p.completed[l.id]).length;
  const known = lessons.filter((l) => p.known[l.id]).length;
  const started = done + known > 0 || !!p.last;
  const hands = lessons.filter((l) => l.kind === "config" || l.kind === "task").length;
  const incidents = lessons.filter((l) => l.kind === "incident").length;

  return (
    <div className="app">
      <TopBar />
      <main className="page">
        <div className="home">
          {error && <div className="banner">Can't reach the lab API: {error.message}</div>}
          <section className="intro">
            <div className="intro-text">
              <h1>Terraform on OpenShift, hands on</h1>
              <p>
                {total} lessons: {hands} you solve with Terraform 1.17 against a real OpenShift (MicroShift) cluster{incidents ? <>, and {incidents} incidents on a shared platform</> : null}. Every exercise is graded on what Terraform planned and what the cluster actually holds.
              </p>
            </div>
            {next && (
              <div className="resume">
                <div className="resume-progress">
                  <span>{done} done{known ? ` · ${known} skipped` : ""} · {total} total</span>
                  <Bar done={done} known={known} total={total} />
                </div>
                <Link to={`/learn/${next.id}`} className="btn btn-primary btn-lg resume-btn">
                  <span>{started ? "Continue" : "Start"}: <InlineCode text={next.title} /></span>
                  <ArrowRight />
                </Link>
              </div>
            )}
          </section>

          <div className="stack-strip" aria-label="Lab">
            {[{ id: "cluster", label: "OpenShift (MicroShift)", h: health?.cluster }, { id: "runner", label: "Runner", h: health?.runner }].map((x) => (
              <div key={x.id} className="strip-item">
                <span className={`dot ${!x.h ? "dot-idle" : x.h.ok ? "dot-ok" : "dot-err"}`} title={!x.h ? "checking" : x.h.ok ? "healthy" : x.h.detail} />
                <span className="strip-name">{x.label}</span>
              </div>
            ))}
            {meta && <div className="strip-item"><span className="subtle">workspace</span><span className="mono">{meta.ws}</span></div>}
            <Link to="/stack" className="strip-more">Stack<ArrowRight /></Link>
          </div>

          {course.map((pack) => <Track key={pack.id} pack={pack} />)}
        </div>
      </main>
    </div>
  );
}
