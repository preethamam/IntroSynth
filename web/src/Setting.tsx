import type { ReactNode } from "react";

/** Settings that belong together, in one frame. */
export function Group({ title, children }: { title: string; children: ReactNode }) {
  return (
    <section className="group">
      <h2>{title}</h2>
      {children}
    </section>
  );
}

/** One line: what it is and a short explanation on the left, the control on the right. id: of the control, if it is a single field. */
export function Setting({ id, label, hint, error, below, children }: { id?: string; label: ReactNode; hint?: ReactNode; error?: string; below?: boolean; children?: ReactNode }) {
  return (
    <div className={below ? "setting below" : "setting"}>
      <div className="about">
        {id ? <label htmlFor={id}>{label}</label> : <strong>{label}</strong>}
        {hint && <p className="quiet" id={id && `${id}-hint`}>{hint}</p>}
        {error && <p className="error" role="alert">{error}</p>}
      </div>
      {children && <div className="control">{children}</div>}
    </div>
  );
}
