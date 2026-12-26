import { createRoot } from "react-dom/client";
import "../assets/app.css";
import "./styles.css";
import "../assets/app.js";
import { DashboardApp } from "./DashboardApp";
import { FactoryFlow } from "./FactoryFlow";

const mount = document.getElementById("app-root");
const flowMount = document.getElementById("react-flow-root");

if (!mount) {
  throw new Error("IDTP frontend mount element #app-root is missing.");
}

if (!flowMount) {
  throw new Error("IDTP flow mount element #react-flow-root is missing.");
}

createRoot(mount).render(<DashboardApp />);
createRoot(flowMount).render(<FactoryFlow />);
