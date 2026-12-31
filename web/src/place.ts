/** Keeps the user's place when the introduction changes between the text for reading and the box for editing. */

export interface Place {
  paragraph: number;
  part: number; // how far into the paragraph, from 0 to 1
  y: number; // where it is on the screen
}

interface Range {
  start: number;
  length: number;
}

/** Where each paragraph is in the text. The reading view has one element for each of them. */
function paragraphs(text: string): Range[] {
  return [...text.matchAll(/\S(?:(?!\n\s*\n)[\s\S])*/g)].map((match) => ({ start: match.index, length: match[0].length }));
}

/** The height of a character in the box, measured with a hidden copy of the text before it. */
function heightOf(box: HTMLTextAreaElement, at: number) {
  const copy = document.createElement("div");
  const style = getComputedStyle(box);
  for (const name of ["font", "letterSpacing", "lineHeight", "padding"] as const) copy.style[name] = style[name];
  Object.assign(copy.style, { position: "absolute", visibility: "hidden", boxSizing: "border-box", width: `${box.clientWidth}px`, whiteSpace: "pre-wrap", overflowWrap: "break-word" });
  const mark = document.createElement("span");
  mark.textContent = box.value.slice(at) || " ";
  copy.append(box.value.slice(0, at), mark);
  document.body.append(copy);
  const height = mark.getClientRects()[0].top - copy.getBoundingClientRect().top;
  copy.remove();
  return height;
}

export function placeInText(article: HTMLElement): Place | null {
  const top = article.closest(".scroll")!.getBoundingClientRect().top;
  const parts = [...article.children].map((part) => part.getBoundingClientRect());
  const paragraph = parts.findIndex((part) => part.bottom > top);
  if (paragraph < 0) return null;
  const { top: start, height } = parts[paragraph];
  return { paragraph, part: Math.max(0, (top - start) / height), y: Math.max(top, start) };
}

export function showInText(article: HTMLElement, { paragraph, part, y }: Place) {
  const target = article.children[Math.min(paragraph, article.children.length - 1)]?.getBoundingClientRect();
  if (target) article.closest(".scroll")!.scrollTop += target.top + part * target.height - y;
}

/** The place of the cursor, or the top of the visible part if the user has scrolled away from the cursor. */
export function placeInBox(box: HTMLTextAreaElement): Place | null {
  const all = paragraphs(box.value);
  if (all.length === 0) return null;
  const { top } = box.getBoundingClientRect();
  let at = box.selectionStart;
  let height = heightOf(box, at) - box.scrollTop;
  if (height < 0 || height > box.clientHeight) {
    at = (all.find(({ start, length }) => heightOf(box, start + length) > box.scrollTop) ?? all[0]).start;
    height = heightOf(box, at) - box.scrollTop;
  }
  const paragraph = Math.max(0, all.findLastIndex(({ start }) => start <= at));
  const { start, length } = all[paragraph];
  return { paragraph, part: Math.min(1, Math.max(0, at - start) / length), y: top + height };
}

/** Selects a sentence in the box and shows it in the upper part. */
export function selectInBox(box: HTMLTextAreaElement, sentence: string) {
  const at = box.value.indexOf(sentence);
  box.focus({ preventScroll: true });
  if (at < 0) return;
  box.setSelectionRange(at, at + sentence.length);
  box.scrollTop = heightOf(box, at) - box.clientHeight / 4;
}

export function showInBox(box: HTMLTextAreaElement, { paragraph, part, y }: Place) {
  const range = paragraphs(box.value)[paragraph];
  const at = range ? range.start + Math.round(part * range.length) : 0;
  box.focus({ preventScroll: true });
  box.setSelectionRange(at, at);
  box.scrollTop = heightOf(box, at) - (y - box.getBoundingClientRect().top);
}
