import { callApi } from "@/lib/api";

/** Is crypto deposit configured on the server? */
export const cryptoStatus = () => callApi<{ ready: boolean }>("crypto/status", undefined, "GET");

type CryptoResult =
  | { ok: false; message: string }
  | {
      ok: true;
      depositId: string;
      payAddress: string;
      payAmount: number;
      payCurrency: string;
      payinExtraId: string;
      paymentId: string;
      amountUsd: number;
      rate: number;
      message: string;
    };

/** Open a pending crypto deposit and return the NOWPayments deposit address. */
export const startCryptoDeposit = ({ data }: { data: { amount: number; coin?: string } }) =>
  callApi<CryptoResult>("crypto/deposit", data);
