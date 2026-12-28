import { useRef } from "react";

interface Props {
  label: string;
  value: number;
  least: number;
  most: number;
  step: number; // for the arrow keys
  from: (x: number, box: DOMRect) => number; // the value at this place, in the box around the divider
  change: (value: number) => void;
}

/** A line between two parts of the page that can be dragged, or moved with the arrow keys. */
export function Divider({ label, value, least, most, step, from, change }: Props) {
  const dragging = useRef(false);
  const set = (next: number) => change(Math.round(Math.min(most, Math.max(least, next)) * 10) / 10);
  const drag = (on: boolean) => {
    dragging.current = on;
    document.body.classList.toggle("dragging", on); // the PDF viewer would take the mouse otherwise
  };
  return (
    <div
      className="divider"
      role="separator"
      aria-orientation="vertical"
      aria-label={label}
      aria-valuenow={value}
      aria-valuemin={least}
      aria-valuemax={most}
      tabIndex={0}
      data-tip="Drag to change the width, or use the arrow keys"
      onPointerDown={(event) => {
        event.currentTarget.setPointerCapture(event.pointerId);
        drag(true);
      }}
      onPointerMove={(event) => dragging.current && set(from(event.clientX, event.currentTarget.parentElement!.getBoundingClientRect()))}
      onLostPointerCapture={() => drag(false)}
      onKeyDown={(event) => {
        const way = { ArrowLeft: -1, ArrowRight: 1 }[event.key];
        if (way) set(value + way * step);
      }}
    />
  );
}
