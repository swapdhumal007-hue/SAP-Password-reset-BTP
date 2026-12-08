import { useState, type FormEvent } from "react";
import { ApiError, identify } from "../lib/api";
import { DEV_CLIENTS, PRD_CLIENT, type PortalMode } from "../lib/mode";
import { Alert } from "./Alert";

interface Props {
  mode: PortalMode;
  onIdentified: (challengeId: string, devOtp: string | null) => void;
}

export function IdentifyStep({ mode, onIdentified }: Props) {
  const [client, setClient] = useState(mode === "prd" ? PRD_CLIENT : "100");
  const [userId, setUserId] = useState("");
  const [error, setError] = useState<string | null>(null);
  const [busy, setBusy] = useState(false);

  const canSubmit = client.length === 3 && userId.trim().length > 0;

  async function handleSubmit(event: FormEvent<HTMLFormElement>) {
    event.preventDefault();
    if (!canSubmit || busy) {
      return;
    }
    setError(null);
    setBusy(true);
    try {
      const result = await identify({
        client,
        user_id: userId.trim(),
      });
      onIdentified(result.challenge_id, result.dev_otp ?? null);
    } catch (caught) {
      setError(
        caught instanceof ApiError
          ? caught.message
          : "Something went wrong. Please try again.",
      );
    } finally {
      setBusy(false);
    }
  }

  return (
    <form className="form" onSubmit={handleSubmit} noValidate>
      <div className="field">
        <label htmlFor="client">SAP client</label>
        {mode === "dev" ? (
          <>
            <select
              id="client"
              name="client"
              autoFocus
              value={client}
              onChange={(event) => setClient(event.target.value)}
            >
              {DEV_CLIENTS.map((option) => (
                <option key={option} value={option}>
                  {option}
                </option>
              ))}
            </select>
            <p className="hint">Choose the development client.</p>
          </>
        ) : (
          <>
            <input
              id="client"
              name="client"
              className="input--locked"
              value={PRD_CLIENT}
              readOnly
              aria-readonly="true"
            />
            <p className="hint">Production client is fixed at {PRD_CLIENT}.</p>
          </>
        )}
      </div>

      <div className="field">
        <label htmlFor="userId">SAP user ID</label>
        <input
          id="userId"
          name="userId"
          autoComplete="username"
          autoCapitalize="characters"
          spellCheck={false}
          required
          autoFocus={mode === "dev" ? false : true}
          value={userId}
          onChange={(event) => setUserId(event.target.value)}
          placeholder="e.g. 10001"
        />
        <p className="hint">This is the user ID you use to sign in to SAP.</p>
      </div>

      {error ? <Alert>{error}</Alert> : null}

      <button className="btn btn--primary" type="submit" disabled={busy || !canSubmit}>
        {busy ? "Sending code…" : "Send verification code"}
      </button>

      <p className="fine-print">
        For your security, we show the same message whether or not the user ID
        exists. A code is sent only to the email address registered in SAP.
      </p>
    </form>
  );
}
