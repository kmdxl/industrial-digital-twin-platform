import { createRoot } from "react-dom/client";
import "../assets/app.css";
import "./styles.css";
import "../assets/app.js";
import { DashboardApp } from "./DashboardApp";

const mount = document.getElementById("app-root");

if (!mount) {
  throw new Error("IDTP frontend mount element #app-root is missing.");
}

createRoot(mount).render(<DashboardApp />);