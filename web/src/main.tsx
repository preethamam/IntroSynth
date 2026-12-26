import { createRoot } from "react-dom/client";
import { App } from "./App";
import "./styles.css";
import { loadView, recall } from "./view";

history.scrollRestoration = "manual";
await loadView();
const address = recall<string>("address");
if (!window.location.hash && address) history.replaceState(null, "", address);
createRoot(document.getElementById("root")!).render(<App />);
