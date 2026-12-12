import { useEffect, useState } from "react";
import { CheckCircle2, XCircle } from "lucide-react";
import { api, type CheckResult, type Lesson } from "../api";
import { InlineCode } from "./ui";

function timeToEpochMs(value: string): string {
  // "HH:MM" or "HH:MM:SS" today, in the browser's time zone (as git log and the CI log show it).
  const [h, m, s = "0"] = value.split(":");
  const d = new Date();
  d.setHours(Number(h), Number(m), Number(s), 0);
  if (d.getTime() - Date.now() > 3600_000) d.setDate(d.getDate() - 1); // just after midnight
  return String(d.getTime());
}

export function QuizWorkbench({ lesson, onChecks, header }: { lesson: Lesson; onChecks: (c: CheckResult[], busy: boolean) => void; header?: React.ReactNode }) {
  const questions = lesson.quiz?.questions ?? [];
  const [answers, setAnswers] = useState<Record<string, string[]>>({});
  const [text, setText] = useState<Record<string, string>>({});
  const [results, setResults] = useState<Record<string, { correct: boolean; explanation: string; picked: string[] }>>({});

  useEffect(() => { setAnswers({}); setResults({}); setText({}); }, [lesson.id]);
  useEffect(() => {
    onChecks(questions.map((q, i) => ({
      id: q.id, title: `Question ${i + 1}`, type: "answer",
      status: results[q.id]?.correct ? "pass" : "fail",
      detail: results[q.id] && !results[q.id].correct ? results[q.id].explanation : "",
    })), false);
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, [results]);

  const [pending, setPending] = useState<string | null>(null);
  const submit = async (qid: string, multiple?: boolean, isText?: boolean, kind?: string) => {
    const raw = isText ? [text[qid] ?? ""] : answers[qid] ?? [];
    const picked = kind === "time" ? [timeToEpochMs(raw[0])] : raw;
    setPending(qid);
    try {
      const res = await api.answer(lesson.id, qid, multiple ? picked : picked[0] ?? "");
      setResults((r) => ({ ...r, [qid]: { ...res, picked } }));
    } catch (e) {
      setResults((r) => ({ ...r, [qid]: { correct: false, explanation: (e as Error).message, picked } }));
    } finally { setPending(null); }
  };

  return (
    <div className="workbench" style={{ overflow: "auto" }}>
      <div className="quiz">
        {header}
        {questions.map((q, i) => {
          const res = results[q.id];
          const picked = answers[q.id] ?? [];
          return (
            <div key={q.id} className="card question">
              <h4><span className="n">{i + 1}.</span><span><InlineCode text={q.prompt} /></span></h4>
              {q.kind === "time" ? (
                <div className="row">
                  <input className="input" type="time" step={1} value={text[q.id] ?? ""} onChange={(e) => setText((t) => ({ ...t, [q.id]: e.target.value }))} aria-label="Time" />
                  <button className="btn" onClick={() => submit(q.id, false, true, "time")} disabled={!text[q.id]}>Check</button>
                  <span className="subtle" style={{ fontSize: 12.5 }}>Your local time</span>
                </div>
              ) : q.kind === "evidence" ? (
                <div className="row">
                  <span className="term-prompt mono">$</span>
                  <input className="input grow mono" value={text[q.id] ?? ""} placeholder={q.placeholder ?? "a read-only command that shows it"} onChange={(e) => setText((t) => ({ ...t, [q.id]: e.target.value }))} onKeyDown={(e) => { if (e.key === "Enter") submit(q.id, false, true); }} spellCheck={false} />
                  <button className="btn" onClick={() => submit(q.id, false, true)} disabled={!text[q.id] || pending === q.id}>{pending === q.id ? <span className="spinner" /> : null}Run and check</button>
                </div>
              ) : q.input === "text" || q.kind === "live" ? (
                <div className="row">
                  <input className="input grow" value={text[q.id] ?? ""} placeholder="Your answer" onChange={(e) => setText((t) => ({ ...t, [q.id]: e.target.value }))} onKeyDown={(e) => { if (e.key === "Enter") submit(q.id, false, true); }} />
                  <button className="btn" onClick={() => submit(q.id, false, true)} disabled={!text[q.id]}>Check</button>
                </div>
              ) : (
                <>
                  <div className="options" role={q.multiple ? "group" : "radiogroup"}>
                    {q.options?.map((o) => {
                      const sel = picked.includes(o.id);
                      const state = res && sel ? (res.correct ? "correct" : "wrong") : sel ? "selected" : "";
                      return (
                        <div key={o.id} role={q.multiple ? "checkbox" : "radio"} aria-checked={sel} tabIndex={0} className={`option ${state} ${sel ? "selected" : ""}`}
                          onClick={() => {
                            setResults((r) => { const n = { ...r }; delete n[q.id]; return n; });
                            setAnswers((a) => ({ ...a, [q.id]: q.multiple ? (sel ? picked.filter((x) => x !== o.id) : [...picked, o.id]) : [o.id] }));
                          }}
                          onKeyDown={(e) => { if (e.key === " " || e.key === "Enter") (e.currentTarget as HTMLElement).click(); }}>
                          <span className="radio" style={q.multiple ? { borderRadius: 4 } : undefined} />
                          <span><InlineCode text={o.label} /></span>
                        </div>
                      );
                    })}
                  </div>
                  <div className="row" style={{ marginTop: 10 }}>
                    <button className="btn" onClick={() => submit(q.id, q.multiple)} disabled={!picked.length}>Check answer</button>
                    {q.multiple && <span className="subtle" style={{ fontSize: 12 }}>Select all that apply</span>}
                  </div>
                </>
              )}
              {res && (
                <div className={`feedback ${res.correct ? "ok" : "err"}`}>
                  {res.correct ? <CheckCircle2 /> : <XCircle />}
                  <span><InlineCode text={res.explanation || (res.correct ? "Correct." : "Not quite.")} /></span>
                </div>
              )}
            </div>
          );
        })}
      </div>
    </div>
  );
}
