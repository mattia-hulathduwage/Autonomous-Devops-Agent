// Mirrors hub/app/security/whitelist.py — the 4 actions the Hub will ever authorize.

export const WHITELISTED_ACTIONS: Record<string, string> = {
  restart_container: "Restart the container",
  start_dependencies: "Start stopped dependencies, then restart",
  clear_cache: "Clear internal cache",
  cleanup_disk: "Clean up disk (remove old logs / temp files)",
};

// What each action really does. Mirrors agent/agent/executor.py.
const WHITELISTED_DETAILS: Record<string, string> = {
  restart_container: "Docker restart of the container (10 second stop timeout)",
  start_dependencies:
    "Docker start of every stopped container in the same Compose project, then a restart of this container",
  clear_cache: "rm -rf /tmp/*",
  cleanup_disk: "find /var/log -type f -mtime +1 -delete; rm -rf /tmp/*",
};

/** Exactly what will run if approved, or null if there is nothing to run. A
 *  whitelisted action always uses its fixed handler, whatever command came with it. */
export function whatWillRun(action: string, command: string): { builtIn: boolean; text: string } | null {
  if (Object.hasOwn(WHITELISTED_DETAILS, action)) return { builtIn: true, text: WHITELISTED_DETAILS[action] };
  return action && command ? { builtIn: false, text: command } : null;
}

/** Make invisible characters visible, so a command can't hide or reorder text. */
export function revealHidden(text: string): string {
  return text.replace(/[\p{Cf}\p{Zl}\p{Zp}]|[^\P{Cc}\n\t]/gu, (c) => `<U+${c.codePointAt(0)!.toString(16)}>`);
}

export function describeAction(action: string): string {
  if (!action) return "none proposed";
  return Object.hasOwn(WHITELISTED_ACTIONS, action) ? WHITELISTED_ACTIONS[action] : action;
}
