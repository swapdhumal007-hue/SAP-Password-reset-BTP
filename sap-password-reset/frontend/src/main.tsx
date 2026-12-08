import { StrictMode } from "react";
import { createRoot } from "react-dom/client";
import App from "./App";
import { resolvePortalMode } from "./lib/mode";
import "./styles.css";

const container = document.getElementById("root");
if (!container) {
  throw new Error("Root element not found");
}

const mode = resolvePortalMode();

createRoot(container).render(
  <StrictMode>
    <App mode={mode} />
  </StrictMode>,
);
