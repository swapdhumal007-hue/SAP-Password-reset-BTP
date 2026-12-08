import { useEffect, useState, type FormEvent } from "react";
import { ApiError, resendOtp, verifyOtp } from "../lib/api";
import type { VerifyResponse } from "../lib/types";
import { Alert } from "./Alert";

interface Props {
  challengeId: string;
  initialDevOtp: string | null;
  onCompleted: (result: VerifyResponse) => void;
  onRestart: () => void;
}

export function OtpStep({
  challengeId,
  initialDevOtp,
  onCompleted,
  onRestart,
}: Props) {
  const [otp, setOtp] = useState("");
  const [devOtp, setDevOtp] = useState<string | null>(initialDevOtp);
  const [error, setError] = useState<string | null>(null);
  const [notice, setNotice] = useState<string | null>(null);
  const [busy, setBusy] = useState(false);
  const [resending, setResending] = useState(false);
  const [cooldown, setCooldown] = useState(60);

  useEffect(() => {
    if (cooldown <= 0) {
      return;
    }
    const timer = window.setTimeout(() => setCooldown((value) => value - 1), 1000);
    return () => window.clearTimeout(timer);
  }, [cooldown]);

  async function handleSubmit(event: FormEvent<HTMLFormElement>) {
    event.preventDefault();
    if (otp.length !== 6 || busy) {
      return;
    }
    setError(null);
    setNotice(null);
    setBusy(true);
    try {
      const result = await verifyOtp(challengeId, otp);
      onCompleted(result);
    } catch (caught) {
      setError(
        caught instanceof ApiError
          ? caught.message
          : "Something went wrong. Please try again.",
      );
      setOtp("");
    } finally {
      setBusy(false);
    }
  }

  async function handleResend() {
    if (resending || cooldown > 0) {
      return;
    }
    setError(null);
    setNotice(null);
    setResending(true);
    try {
      const result = await resendOtp(challengeId);
      setCooldown(result.retry_after || 60);
      setDevOtp(result.dev_otp ?? null);
      setOtp("");
      setNotice("A new verification code has been sent.");
    } catch (caught) {
      setError(
        caught instanceof ApiError
          ? caught.message
          : "Something went wrong. Please try again.",
      );
    } finally {
      setResending(false);
    }
  }

  return (
    <form className="form" onSubmit={handleSubmit} noValidate>
      <p className="lede">
        Enter the 6-digit code sent to the email address registered in SAP. Once
        verified, we will unlock your account if needed and email your initial
        password.
      </p>

      <div className="field">
        <label htmlFor="otp">Verification code</label>
        <input
          id="otp"
          name="otp"
          className="otp-input"
          inputMode="numeric"
          autoComplete="one-time-code"
          pattern="[0-9]*"
          maxLength={6}
          autoFocus
          value={otp}
          onChange={(event) =>
            setOtp(event.target.value.replace(/\D/g, "").slice(0, 6))
          }
          placeholder="000000"
        />
      </div>

      {devOtp ? (
        <div className="dev-card">
          <span className="dev-card__label">Demo mode</span>
          <code>{devOtp}</code>
          <button
            type="button"
            className="link-button"
            onClick={() => setOtp(devOtp)}
          >
            Fill code
          </button>
        </div>
      ) : null}

      {error ? <Alert>{error}</Alert> : null}
      {notice ? <Alert tone="success">{notice}</Alert> : null}

      <button
        className="btn btn--primary"
        type="submit"
        disabled={otp.length !== 6 || busy}
      >
        {busy ? "Resetting your password…" : "Verify & send initial password"}
      </button>

      <div className="form-row">
        <button
          type="button"
          className="link-button"
          onClick={handleResend}
          disabled={resending || cooldown > 0}
        >
          {cooldown > 0 ? `Resend code in ${cooldown}s` : "Resend code"}
        </button>
        <button type="button" className="link-button" onClick={onRestart}>
          Use a different user ID
        </button>
      </div>

      <p className="fine-print">
        The verification code can be used once. Do not share it with anyone.
      </p>
    </form>
  );
}
