import { useCallback, useEffect, useRef, useState, type ReactNode } from "react";
import { Check, ClipboardCheck, Code2, FlaskConical, HelpCircle, Siren } from "lucide-react";
import type { LessonKind } from "../api";
import type { LessonState } from "../lib/progress";

/** A single quiet line where content will appear. */
export function Empty({ title, children }: { icon?: ReactNode; title: string; children?: ReactNode }) {
  return <div className="empty"><p>{title}{children ? <> {children}</> : null}</p></div>;
}

export function StateIcon({ state, current }: { state: LessonState; current?: boolean }) {
  return (
    <span className={`state-icon ${state === "done" ? "done" : state === "known" ? "known" : ""} ${current && state === "todo" ? "current" : ""}`} aria-label={state}>
      {state !== "todo" && <Check />}
    </span>
  );
}

const KIND: Record<LessonKind, { icon: ReactNode; label: string }> = {
  config: { icon: <Code2 />, label: "Config" },
  experiment: { icon: <FlaskConical />, label: "Experiment" },
  incident: { icon: <Siren />, label: "Incident" },
  quiz: { icon: <HelpCircle />, label: "Quiz" },
  task: { icon: <ClipboardCheck />, label: "Hands-on" },
};
export function KindLabel({ kind }: { kind: LessonKind }) {
  const k = KIND[kind] ?? KIND.config;
  return <span className="kind-icon">{k.icon}{k.label}</span>;
}

/** Resizable two-pane split. Sizes persist per `id`. */
export function Split({ id, vertical, initial, min = 0.2, max = 0.8, className = "", first, second, firstClass = "", secondClass = "" }: {
  id: string; vertical?: boolean; initial: number; min?: number; max?: number; className?: string;
  first: ReactNode; second: ReactNode; firstClass?: string; secondClass?: string;
}) {
  const [ratio, setRatio] = useState(() => {
    try { const v = Number(localStorage.getItem(`sl-split:${id}`)); return v > 0 && v < 1 ? v : initial; } catch { return initial; }
  });
  const ref = useRef<HTMLDivElement>(null);
  const [dragging, setDragging] = useState(false);
  const onDown = useCallback((e: React.PointerEvent) => {
    e.preventDefault();
    setDragging(true);
    const el = ref.current!;
    const rect = el.getBoundingClientRect();
    const move = (ev: PointerEvent) => {
      const r = vertical ? (ev.clientY - rect.top) / rect.height : (ev.clientX - rect.left) / rect.width;
      setRatio(Math.min(max, Math.max(min, r)));
    };
    const up = () => {
      setDragging(false);
      window.removeEventListener("pointermove", move);
      window.removeEventListener("pointerup", up);
      document.body.style.cursor = "";
      document.body.style.userSelect = "";
    };
    document.body.style.cursor = vertical ? "row-resize" : "col-resize";
    document.body.style.userSelect = "none";
    window.addEventListener("pointermove", move);
    window.addEventListener("pointerup", up);
  }, [vertical, min, max]);
  useEffect(() => { try { localStorage.setItem(`sl-split:${id}`, String(ratio)); } catch { /* ignore */ } }, [id, ratio]);
  return (
    <div ref={ref} className={`split ${vertical ? "vertical" : ""} ${className}`}>
      <div className={`pane ${firstClass}`} style={{ flex: `${ratio} 1 0` }}>{first}</div>
      <div className={`resizer ${dragging ? "dragging" : ""}`} onPointerDown={onDown} onDoubleClick={() => setRatio(initial)} role="separator" aria-orientation={vertical ? "horizontal" : "vertical"} title="Drag to resize · double-click to reset" />
      <div className={`pane ${secondClass}`} style={{ flex: `${1 - ratio} 1 0` }}>{second}</div>
    </div>
  );
}

export function useClickOutside<T extends HTMLElement>(open: boolean, onClose: () => void) {
  const ref = useRef<T>(null);
  useEffect(() => {
    if (!open) return;
    const onDoc = (e: MouseEvent) => { if (ref.current && !ref.current.contains(e.target as Node)) onClose(); };
    const onKey = (e: KeyboardEvent) => { if (e.key === "Escape") onClose(); };
    document.addEventListener("mousedown", onDoc);
    document.addEventListener("keydown", onKey);
    return () => { document.removeEventListener("mousedown", onDoc); document.removeEventListener("keydown", onKey); };
  }, [open, onClose]);
  return ref;
}

/** A title as plain text (tooltips, breadcrumbs, document title): backticks dropped. */
export const plainTitle = (t: string) => t.replace(/`/g, "");

export function InlineCode({ text }: { text: string }) {
  // Short strings (check titles, quiz prompts): `code`, **bold** and *emphasis*.
  const parts = text.split(/(`[^`]+`|\*\*[^*]+\*\*|\*[^*\s][^*]*\*)/g);
  return <>{parts.map((p, i) =>
    p.startsWith("`") && p.endsWith("`") ? <code key={i}>{p.slice(1, -1)}</code>
    : p.startsWith("**") && p.endsWith("**") ? <strong key={i}>{p.slice(2, -2)}</strong>
    : p.startsWith("*") && p.endsWith("*") && p.length > 2 ? <em key={i}>{p.slice(1, -1)}</em>
    : <span key={i}>{p}</span>)}</>;
}
