import type { VerifyResponse } from "../lib/types";
import { Alert } from "./Alert";

interface Props {
  result: VerifyResponse;
}

export function SuccessStep({ result }: Props) {
  const delivered = result.email_sent;

  return (
    <div className="success">
      <div className="success__icon" aria-hidden="true">
        {delivered ? "✓" : "!"}
      </div>
      <h2>{delivered ? "Check your inbox" : "Password reset"}</h2>

      <Alert tone={delivered ? "success" : "info"}>{result.message}</Alert>

      <div className="status-card">
        <span className={`status-pill status-pill--${result.account_status}`}>
          {result.unlocked ? "Account unlocked" : "Password reset"}
        </span>
        <p>
          {result.unlocked
            ? "Your SAP account is no longer locked."
            : "Your SAP password has been updated."}
        </p>
        <p className="muted">
          Sent to <strong>{result.masked_email}</strong>
        </p>
      </div>

      <p>
        Sign in to SAP with the initial password from the email, then change it
        immediately.
      </p>

      <p className="muted">
        Reference: <code>{result.reference}</code>
      </p>
    </div>
  );
}
