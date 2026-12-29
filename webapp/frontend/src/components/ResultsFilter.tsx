import { useEffect, useState, type FormEvent } from "react";
import { EMPTY_FILTER } from "../lib/format";
import type { AdminDevice, ResultFilter } from "../types";
import { Icon } from "./Icon";

interface Props {
  /** The filter in use (shown in the form; the table and CSV use it). */
  value: ResultFilter;
  onChange: (f: ResultFilter) => void;
  devices: AdminDevice[];
}

/** Scale, User ID and time range for the finished-sessions table and the CSV download. */
export function ResultsFilter({ value, onChange, devices }: Props) {
  const [draft, setDraft] = useState<ResultFilter>(value);
  useEffect(() => setDraft(value), [value]);

  const set = (k: keyof ResultFilter) => (e: { target: { value: string } }) => setDraft({ ...draft, [k]: e.target.value });
  const badRange = !!draft.from && !!draft.to && draft.from > draft.to;
  const active = value.serial_number || value.user_id || value.from || value.to;

  function apply(e: FormEvent<HTMLFormElement>) {
    e.preventDefault();
    if (!badRange) onChange({ ...draft, user_id: draft.user_id.trim() });
  }

  return (
    <form className="card filter-bar" onSubmit={apply} aria-label="Filter finished sessions">
      <div className="field f-scale">
        <label htmlFor="fDevice">Scale</label>
        <select id="fDevice" value={draft.serial_number} onChange={set("serial_number")}>
          <option value="">All scales</option>
          {devices.map((d) => (
            <option key={d.serial_number} value={d.serial_number}>{d.serial_number} · {d.name}</option>
          ))}
        </select>
      </div>
      <div className="field f-user">
        <label htmlFor="fUser">User ID</label>
        <input
          id="fUser" placeholder="All users" inputMode="numeric" pattern="[0-9]{1,10}" maxLength={10}
          title="1-10 digits" value={draft.user_id} onChange={set("user_id")}
        />
      </div>
      <div className="field f-from">
        <label htmlFor="fFrom">From</label>
        <input id="fFrom" type="datetime-local" value={draft.from} onChange={set("from")} />
      </div>
      <div className="field f-to">
        <label htmlFor="fTo">To</label>
        <input id="fTo" type="datetime-local" value={draft.to} onChange={set("to")} aria-invalid={badRange || undefined} />
      </div>
      <div className="filter-actions">
        <button type="submit" className="btn-small" disabled={badRange}>
          <Icon name="filter" size={14} /> Apply
        </button>
        <button type="button" className="btn-light btn-small" disabled={!active && draft === value} onClick={() => onChange(EMPTY_FILTER)}>
          <Icon name="x" size={14} /> Clear
        </button>
      </div>
      {badRange && <div className="error filter-error" role="alert">"From" must be before "To"</div>}
    </form>
  );
}
