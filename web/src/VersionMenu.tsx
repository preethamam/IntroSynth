import { useRef, useState } from "react";
import type { DraftRow } from "./api";
import { Icon } from "./Icon";

interface Props {
  row: DraftRow; // the open version
  versions: DraftRow[];
  why: (one: DraftRow) => string; // why there is this version
  open: (one: DraftRow) => void;
  remove: (one: DraftRow) => void;
  removeAll: () => void;
}

/** The list of versions above the text. Each one can be opened or deleted. */
export function VersionMenu({ row, versions, why, open, remove, removeAll }: Props) {
  const [shown, setShown] = useState(false);
  const button = useRef<HTMLButtonElement>(null);
  const pick = (work: () => void) => {
    setShown(false);
    work();
  };
  return (
    <>
      <button ref={button} className="versions" aria-haspopup="menu" aria-expanded={shown} data-tip="Open or delete a version of this draft. A change starts from the version that is open." onClick={() => setShown(true)}>
        <span>Version {row.version}{why(row)}</span>
        <Icon name="down" />
      </button>
      {shown && (
        <div
          className="menu version-list"
          popover="auto"
          role="menu"
          aria-label="Versions of this draft"
          ref={(menu) => {
            if (!menu || menu.matches(":popover-open")) return;
            menu.showPopover();
            const place = button.current!.getBoundingClientRect();
            menu.style.left = `${Math.max(8, Math.min(place.left, window.innerWidth - menu.offsetWidth - 8))}px`;
            menu.style.top = `${Math.max(8, Math.min(place.bottom + 4, window.innerHeight - menu.offsetHeight - 8))}px`;
            menu.querySelector<HTMLElement>("[aria-checked=true]")?.focus();
          }}
          onToggle={(event) => event.newState === "closed" && setShown(false)}
          onKeyDown={(event) => {
            const step = { ArrowDown: 1, ArrowUp: -1 }[event.key];
            if (!step) return;
            event.preventDefault();
            const items = [...event.currentTarget.querySelectorAll<HTMLButtonElement>("button.name, button.danger")];
            const now = items.findIndex((one) => one.parentElement!.contains(document.activeElement) && (one === document.activeElement || one.className === "name"));
            items[(now + step + items.length) % items.length].focus();
          }}
        >
          {versions.map((one) => (
            <div key={one.id}>
              <button className="name" role="menuitemradio" aria-checked={one.id === row.id} data-tip={one.id === row.id ? "This version is open" : `Open version ${one.version}${why(one)}`} onClick={() => pick(() => open(one))}>Version {one.version}{why(one)}</button>
              <button className="bin" role="menuitem" aria-label={`Delete version ${one.version}`} disabled={one.state === "writing"} data-tip={one.state === "writing" ? "This version is still being written" : `Delete version ${one.version} forever. The others stay.`} onClick={() => pick(() => remove(one))}><Icon name="trash" /></button>
            </div>
          ))}
          <hr />
          <button className="danger" role="menuitem" disabled={versions.some((one) => one.state === "writing")} data-tip="Delete this draft with every version of it" onClick={() => pick(removeAll)}>Delete all {versions.length} versions</button>
        </div>
      )}
    </>
  );
}
