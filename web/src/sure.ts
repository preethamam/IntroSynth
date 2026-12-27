import { ask } from "./api";

/**
 * Asks a question in a window with the colours of the app. The windows of the browser engine, such as
 * window.confirm, follow the computer instead, so the app must not use them (tests/test_tips.py checks this).
 */
export function sure(question: string, action: string): Promise<boolean> {
  return new Promise((answer) => {
    const box = document.createElement("dialog");
    box.className = "sure";
    box.setAttribute("role", "alertdialog");
    const text = document.createElement("p");
    text.id = "sure-question";
    text.textContent = question;
    box.setAttribute("aria-labelledby", text.id);
    const button = (label: string, tip: string, value: string, className = "") => {
      const made = document.createElement("button");
      made.type = "button";
      made.textContent = label;
      made.dataset.tip = tip;
      made.className = className;
      made.onclick = () => box.close(value);
      return made;
    };
    const row = document.createElement("div");
    row.className = "row";
    const no = button("Cancel", "Change nothing", "");
    row.append(button(action, "Yes, do this", "yes", "main"), no);
    box.append(text, row);
    box.addEventListener("close", () => {
      box.remove();
      answer(box.returnValue === "yes");
    });
    document.body.append(box);
    box.showModal();
    no.focus(); // so that the Enter key alone deletes nothing
  });
}

declare global {
  interface Window {
    askToClose: (question: string) => boolean;
  }
}

let closing = false;

/** The app's window calls this when the user closes it during work. True: the question is on the screen. */
window.askToClose = (question) => {
  if (!closing) {
    closing = true;
    void sure(question, "Close the app").then((yes) => {
      closing = false;
      if (yes) void ask("quit", "POST").catch(() => {});
    });
  }
  return true;
};
