import "@fontsource-variable/archivo/wght.css";
import { StrictMode } from "react";
import { createRoot } from "react-dom/client";
import { App } from "./App";
import { showRememberedAppearance } from "./appearance";
import "./styles.css";

showRememberedAppearance();
createRoot(document.getElementById("root")!).render(
  <StrictMode>
    <App />
  </StrictMode>,
);
