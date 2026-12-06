import { describeAction, revealHidden, whatWillRun } from "../api/whitelist";

/** The exact thing that runs on approval. Never truncated. */
export function CommandBox({ action, command }: { action: string; command: string }) {
  const run = whatWillRun(action, command);
  if (!run) return <div className="hint">No fix was proposed, so there is nothing to run.</div>;
  return (
    <>
      {run.builtIn && <div className="hint">Built-in action: {describeAction(action)}</div>}
      <pre className="command-box">{revealHidden(run.text)}</pre>
    </>
  );
}
