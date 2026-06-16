import type { ChatMessage } from "@/types/api";

/** Follow-up text for the latest completed assistant turn only; hidden while a query is in flight. */
export function getLatestFollowUp(
  messages: ChatMessage[],
  isLoading: boolean,
): string | null {
  if (isLoading) return null;
  for (let i = messages.length - 1; i >= 0; i--) {
    const m = messages[i];
    if (m == null || m.role !== "assistant") continue;
    switch (m.kind) {
      case "error":
        return null;
      case "result": {
        const fu = m.result.follow_up?.trim();
        return fu ? fu : null;
      }
      case "history": {
        const fu = m.follow_up?.trim();
        return fu ? fu : null;
      }
    }
  }
  return null;
}
