import { createRoot } from "react-dom/client";
import { App } from "./App";
import "./styles.css";
import { startTips } from "./tips";
import { inWindow, loadView, recall } from "./view";

history.scrollRestoration = "manual";
await loadView();
const address = recall<string>("address");
if (!window.location.hash && address) history.replaceState(null, "", address);

// In the app's own window, the right mouse button offers only what makes sense there: copy and paste
document.addEventListener("contextmenu", (event) => {
  const editable = (event.target as Element).closest("input, textarea");
  if (inWindow && !editable && !window.getSelection()?.toString()) event.preventDefault();
});
startTips();
createRoot(document.getElementById("root")!).render(<App />);
