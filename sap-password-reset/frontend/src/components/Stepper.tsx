const STEPS = ["Identify", "Verify", "Done"];

export function Stepper({ current }: { current: number }) {
  return (
    <ol className="stepper" aria-label="Progress">
      {STEPS.map((label, index) => {
        const state =
          index < current ? "complete" : index === current ? "active" : "upcoming";
        return (
          <li key={label} className={`stepper__item stepper__item--${state}`}>
            <span className="stepper__dot" aria-hidden="true">
              {index < current ? "✓" : index + 1}
            </span>
            <span className="stepper__label">{label}</span>
          </li>
        );
      })}
    </ol>
  );
}
