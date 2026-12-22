import { callApi } from "@/lib/api";

/** Admin-only: broadcast a notification email to every registered user. */
export const broadcastEmailToAllUsers = ({ data }: { data: { title: string; body: string; test?: boolean } }) =>
  callApi<{ total: number; sent: number; skipped: number; failed: number; rateLimited: number; invalid: number }>(
    "email/broadcast",
    data,
  );
