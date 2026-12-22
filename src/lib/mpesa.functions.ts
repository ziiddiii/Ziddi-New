import { callApi } from "@/lib/api";

type Msg = { ok: boolean; id?: string; message: string };

export const sendMpesaPayout = ({ data }: { data: { phone: string; amount: number; remarks?: string; occasion?: string } }) =>
  callApi<Msg>("mpesa/payout", data);

export const checkMpesaBalance = (_?: unknown) => callApi<Msg>("mpesa/balance");

/** Is STK push configured? Used by the deposit page to pick the flow. */
export const mpesaStkStatus = () =>
  callApi<{ ready: boolean; env: string; type: string }>("mpesa/stk-status", undefined, "GET");

/** Trigger an STK push for the signed-in user and open a pending deposit. */
export const startStkDeposit = ({ data }: { data: { amount: number; phone: string } }) =>
  callApi<{
    ok: boolean;
    configured: boolean;
    depositId?: string;
    checkoutRequestId?: string;
    message: string;
  }>("mpesa/stk-deposit", data);

/** Safety net: confirm a pending push directly if Safaricom's callback is delayed. */
export const confirmStkDeposit = ({ data }: { data: { depositId: string } }) =>
  callApi<{ status: string; message?: string }>("mpesa/stk-confirm", data);
