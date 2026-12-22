import { callApi } from "@/lib/api";

/** Sends an app-notification email to a user. Fire-and-forget; failures are swallowed. */
export const sendUserNotificationEmail = async ({
  data,
}: {
  data: {
    userId: string;
    title: string;
    body: string;
    kind?: string;
    idempotencyKey?: string;
    reference?: string;
    details?: { label: string; value: string }[];
  };
}) => {
  try {
    return await callApi<{ sent: boolean; reason?: string }>("email/notify", data);
  } catch (err) {
    console.error("sendUserNotificationEmail failed", err);
    return { sent: false, reason: "error" as const };
  }
};
