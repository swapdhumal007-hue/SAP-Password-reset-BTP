import { useState } from "react";
import { IdentifyStep } from "./components/IdentifyStep";
import { OtpStep } from "./components/OtpStep";
import { Stepper } from "./components/Stepper";
import { SuccessStep } from "./components/SuccessStep";
import type { PortalMode } from "./lib/mode";
import type { VerifyResponse } from "./lib/types";

type Step = "identify" | "otp" | "done";

const STEP_INDEX: Record<Step, number> = {
  identify: 0,
  otp: 1,
  done: 2,
};

export default function App({ mode }: { mode: PortalMode }) {
  const [step, setStep] = useState<Step>("identify");
  const [challengeId, setChallengeId] = useState("");
  const [devOtp, setDevOtp] = useState<string | null>(null);
  const [result, setResult] = useState<VerifyResponse | null>(null);

  function restart() {
    setStep("identify");
    setChallengeId("");
    setDevOtp(null);
    setResult(null);
  }

  return (
    <div className="page">
      <header className="topbar">
        <div className="brand">
          <span className="brand__logo-wrap">
            <img
              className="brand__logo"
              src="/DC_LOGO.png"
              alt="Drychem India"
            />
          </span>
          <p className="brand__sub">IT Self-Service</p>
        </div>
        <span className={`env-badge env-badge--${mode}`}>
          {mode === "prd" ? "Production" : "Development"}
        </span>
      </header>

      <main className="shell">
        <section className="intro">
          <h1>SAP account unlock &amp; password reset</h1>
          <p>
            Verify your identity with a one-time code. We then unlock your SAP
            account if needed and email your initial password.
          </p>
        </section>

        <section className="card" aria-labelledby="card-title">
          <Stepper current={STEP_INDEX[step]} />
          <div className="card__body">
            <h2 id="card-title" className="card__title">
              {step === "identify" && "Identify yourself"}
              {step === "otp" && "Verify your identity"}
              {step === "done" && "Confirmation"}
            </h2>

            {step === "identify" ? (
              <IdentifyStep
                mode={mode}
                onIdentified={(id, code) => {
                  setChallengeId(id);
                  setDevOtp(code);
                  setStep("otp");
                }}
              />
            ) : null}

            {step === "otp" ? (
              <OtpStep
                challengeId={challengeId}
                initialDevOtp={devOtp}
                onCompleted={(verified) => {
                  setResult(verified);
                  setStep("done");
                }}
                onRestart={restart}
              />
            ) : null}

            {step === "done" && result ? <SuccessStep result={result} /> : null}
          </div>
        </section>

        <section className="help">
          <h2>Need help?</h2>
          <p>
            If your account is locked by an administrator, your email address is
            out of date, or the initial password email does not arrive, contact
            the IT Helpdesk.
          </p>
        </section>
      </main>

      <footer className="footer">
        <span>Drychem India Pvt Ltd · Internal use only</span>
        <span>Never share your password or verification code with anyone.</span>
      </footer>
    </div>
  );
}
