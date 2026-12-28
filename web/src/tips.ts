/**
 * The tooltips of the whole app: an element with data-tip shows that text when the mouse rests on it, or
 * when the Tab key reaches it. Every button, link and field needs one (tests/test_tips.py checks this).
 */
const WAIT = 450; // milliseconds that the mouse has to rest
const GAP = 8;

interface Point {
  x: number;
  y: number;
}

export function startTips() {
  const box = document.createElement("div");
  box.className = "tip";
  box.popover = "manual"; // above menus and dialogs
  box.setAttribute("role", "tooltip");
  document.body.append(box);
  let target: HTMLElement | null = null;
  let mouse: Point | undefined;
  let timer: number | undefined;
  let hiddenAt = 0;
  let byKey = false;

  const visible = () => box.matches(":popover-open");
  const hide = () => {
    clearTimeout(timer);
    if (visible()) {
      box.hidePopover();
      hiddenAt = Date.now();
    }
  };
  const show = () => {
    if (!target?.isConnected || !target.dataset.tip) return;
    box.textContent = target.dataset.tip;
    if (!visible()) box.showPopover();
    place(box, target, mouse);
  };
  const aim = (next: HTMLElement | null, at?: Point) => {
    mouse = at;
    if (next === target) return;
    hide();
    target = next;
    // From one button to its neighbour, the next tooltip comes without waiting
    if (next) timer = window.setTimeout(show, Date.now() - hiddenAt < 300 ? 60 : WAIT);
  };

  document.addEventListener("pointermove", (event) => {
    if (event.pointerType !== "touch" && event.buttons === 0) aim(tipAt(event), { x: event.clientX, y: event.clientY });
  });
  document.documentElement.addEventListener("pointerleave", () => aim(null));
  // The target is kept, so that the tooltip does not come back until the mouse has left it
  document.addEventListener("pointerdown", () => { byKey = false; hide(); }, true);
  document.addEventListener("keydown", (event) => { byKey = event.key === "Tab" || event.key.startsWith("Arrow"); hide(); }, true);
  document.addEventListener("scroll", hide, true);
  window.addEventListener("blur", () => aim(null));
  document.addEventListener("focusin", (event) => {
    const next = tipOf(event.target as Element);
    if (!next) return aim(null);
    const text = next.dataset.tip!;
    if (text !== next.getAttribute("aria-label")) next.setAttribute("aria-description", text); // for screen readers
    if (byKey) aim(next);
  });
  document.addEventListener("focusout", () => byKey && aim(null));
  // The app may change or remove what the tooltip is about
  setInterval(() => {
    if (!visible()) return;
    if (!target?.isConnected || !target.dataset.tip) aim(null);
    else if (box.textContent !== target.dataset.tip) show();
  }, 300);
}

/** The words of a field show the tooltip of the field. */
function tipOf(element: Element): HTMLElement | null {
  const field = element.closest("label")?.control;
  return element.closest<HTMLElement>("[data-tip]") ?? (field?.dataset.tip ? field : null);
}

function tipAt({ target, clientX, clientY }: PointerEvent) {
  if (!(target instanceof Element)) return null;
  const link = target.closest("tbody a");
  // In the app's window, the link of a row covers the whole row
  const under = link && document.elementsFromPoint(clientX, clientY).find((one) => !link.contains(one) && one.closest("tbody [data-tip]"));
  return tipOf(under || target);
}

function place(box: HTMLElement, target: HTMLElement, mouse?: Point) {
  const around = target.getBoundingClientRect();
  const { offsetWidth: width, offsetHeight: height } = box;
  let x = around.left + around.width / 2 - width / 2;
  let y = around.bottom + GAP;
  if (around.height > 150) {
    // a tall line or list: beside the mouse
    x = (mouse?.x ?? around.left) + 14;
    y = (mouse?.y ?? around.top + around.height / 2) + 14;
  } else if (target.closest(".pane, .papers, .help nav") && around.right + GAP + width < window.innerWidth) {
    // beside a list, so that the next lines stay readable
    x = around.right + GAP;
    y = around.top + around.height / 2 - height / 2;
  } else if (target.hasAttribute("aria-describedby") || y + height > window.innerHeight - GAP) {
    // the grey text of a field is below it, and stays readable
    y = around.top - GAP - height;
  }
  box.style.left = `${Math.max(GAP, Math.min(x, window.innerWidth - width - GAP))}px`;
  box.style.top = `${Math.max(GAP, Math.min(y, window.innerHeight - height - GAP))}px`;
}
