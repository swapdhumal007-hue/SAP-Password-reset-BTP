export type AccountStatus = "locked" | "password_expired" | "active";

export interface IdentifyResponse {
  challenge_id: string;
  message: string;
  dev_otp: string | null;
}

export interface ResendResponse {
  message: string;
  retry_after: number;
  dev_otp: string | null;
}

export interface VerifyResponse {
  message: string;
  reference: string;
  masked_email: string;
  account_status: AccountStatus;
  unlocked: boolean;
  email_sent: boolean;
}
