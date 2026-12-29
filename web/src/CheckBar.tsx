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
      <p className="quiet"><span className="count">Citation {number} of {count}.</span> Does the source say what the marked sentence says?{doubt && <span className="flag">The app has a doubt. {doubt}</span>}</p>
      <button className="right" aria-pressed={one.fits === true} data-tip={one.fits === true ? "Click again to take this mark away" : "The source supports the sentence. The mark also holds in other versions with the same sentence."} onClick={() => mark(one.fits === true ? null : true)}>✓ Right</button>
      <button className="wrong" aria-pressed={one.fits === false} data-tip={one.fits === false ? "Click again to take this mark away" : "The source does not support the sentence. The app lists it above the text, so that you can correct it later."} onClick={() => mark(one.fits === false ? null : false)}>✗ Wrong</button>
      <button className="push" disabled={number === 1} data-tip="Go to the citation before this one, without a mark" onClick={() => go(-1)}>Previous</button>
      <button disabled={number === count} data-tip="Go to the next citation, without a mark" onClick={() => go(1)}>Next</button>
    </div>
  );
}
