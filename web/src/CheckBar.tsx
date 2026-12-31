import type { Cited } from "./api";

interface Props {
  one: Cited;
  doubt?: string; // of the app
  number: number;
  count: number;
  mark: (fits: boolean | null) => void;
  go: (by: number) => void;
}

/** The user's own check of the open citation, above its source. A second click on a mark takes it away. */
export function CheckBar({ one, doubt, number, count, mark, go }: Props) {
  return (
    <div className="row verdict" role="group" aria-label="Your check of this citation">
      <p className="quiet">Does the source say what the marked sentence says?{doubt && <span className="flag">{doubt}</span>}</p>
      <button className="right" aria-pressed={one.fits === true} data-tip={one.fits === true ? "Click again to remove this mark" : "The source supports the sentence. The mark also holds in other versions with the same sentence."} onClick={() => mark(one.fits === true ? null : true)}>✓ Right</button>
      <button className="wrong" aria-pressed={one.fits === false} data-tip={one.fits === false ? "Click again to remove this mark" : "The source does not support the sentence. The app lists it in Issues, so that you can correct it later."} onClick={() => mark(one.fits === false ? null : false)}>✗ Wrong</button>
      <span className="quiet count push">{number} of {count}</span>
      <button disabled={number === 1} data-tip="Go to the previous citation without marking this one" onClick={() => go(-1)}>Previous</button>
      <button disabled={number === count} data-tip="Go to the next citation without marking this one" onClick={() => go(1)}>Next</button>
    </div>
  );
}
