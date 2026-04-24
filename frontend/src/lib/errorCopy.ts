const MAP: Record<string, string> = {
  "No order found for that Sales Order + Line Item.":
    "We couldn't find that order. Double-check the Sales Order and Line Item numbers.",
  "Cannot start — look up an order first.":
    "Please look up an order before starting detection.",
  "not logged in":
    "Your session has expired — please log in again.",
  "no active session":
    "No detection is currently running.",
  "no active session — start detection in the UI first":
    "No detection is currently running.",
  "session ended":
    "Detection session ended.",
  "admin role required":
    "Admin access is required for this action.",
};

export function friendlyError(raw: string): string {
  if (MAP[raw]) return MAP[raw];
  if (raw.startsWith("Email / role not recognized")) {
    return "That email isn't authorized for this role. Check your spelling or ask your supervisor.";
  }
  if (raw.startsWith("bad message")) {
    return "Something went wrong sending that request. Please try again.";
  }
  return raw;
}
