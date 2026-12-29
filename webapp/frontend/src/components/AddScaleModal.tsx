import { useEffect, useRef, useState, type FormEvent } from "react";
import { api } from "../lib/api";
import { Icon } from "./Icon";

interface Props {
  open: boolean;
  /** Device ID to pre-fill (from "New scales sending data"), or "" for an empty form. */
  initialId: string;
  onClose: () => void;
  /** Called after the scale was registered. */
  onAdded: () => Promise<void> | void;
}

/** Pop-up form to register a scale (POST /api/devices). */
export function AddScaleModal({ open, initialId, onClose, onAdded }: Props) {
  const [devId, setDevId] = useState("");
  const [devName, setDevName] = useState("");
  const [devLocation, setDevLocation] = useState("");
  const [error, setError] = useState("");
  const [busy, setBusy] = useState(false);
  const idInput = useRef<HTMLInputElement>(null);
  const nameInput = useRef<HTMLInputElement>(null);

  // The admin page re-renders on every live update; keep the callback in a ref so the effect
  // below only runs when the pop-up opens/closes.
  const closeRef = useRef(onClose);
  closeRef.current = onClose;

  // On open: reset the form, focus the first empty field, Esc closes, focus goes back on close.
  useEffect(() => {
    if (!open) return;
    setDevId(initialId);
    setDevName("");
    setDevLocation("");
    setError("");
    const before = document.activeElement as HTMLElement | null;
    (initialId ? nameInput : idInput).current?.focus();
    const onKey = (e: KeyboardEvent) => e.key === "Escape" && closeRef.current();
    window.addEventListener("keydown", onKey);
    return () => {
      window.removeEventListener("keydown", onKey);
      before?.focus?.();
    };
  }, [open, initialId]);

  async function submit(e: FormEvent<HTMLFormElement>) {
    e.preventDefault();
    setError("");
    setBusy(true);
    try {
      await api("POST", "/api/devices", { serial_number: devId.trim(), name: devName.trim(), location: devLocation.trim() });
      await onAdded();
      onClose();
    } catch (ex) {
      setError((ex as Error).message);
    } finally {
      setBusy(false);
    }
  }

  return (
    <div
      className={`modal${open ? " open" : ""}`}
      id="addModal"
      onClick={(e) => e.target === e.currentTarget && !busy && onClose()}
    >
      {open && (
        <form
          className="card modal-card form-modal"
          id="addForm"
          role="dialog"
          aria-modal="true"
          aria-labelledby="addTitle"
          onSubmit={submit}
        >
          <div className="form-modal-head">
            <h3 id="addTitle">Add a scale</h3>
            <button
              type="button"
              className="btn-ghost-danger btn-small btn-icon"
              onClick={onClose}
              aria-label="Close"
              title="Close"
            >
              <Icon name="x" size={16} />
            </button>
          </div>

          <div className="field">
            <label htmlFor="devId">Serial number <span className="hint">(8-digit number after "SN" at the top right of the scale screen)</span></label>
            <input
              id="devId" placeholder="48213907" pattern="[1-9][0-9]{7}" inputMode="numeric" required ref={idInput}
              title="8 digits, not starting with 0"
              value={devId} onChange={(e) => setDevId(e.target.value)}
              aria-invalid={error ? true : undefined} aria-describedby="addError"
            />
          </div>
          <div className="field">
            <label htmlFor="devName">Name</label>
            <input
              id="devName" placeholder="Bed 1" maxLength={64} required ref={nameInput}
              value={devName} onChange={(e) => setDevName(e.target.value)}
            />
          </div>
          <div className="field">
            <label htmlFor="devLocation">Location <span className="hint">(optional)</span></label>
            <input
              id="devLocation" placeholder="Ward A, room 3" maxLength={64}
              value={devLocation} onChange={(e) => setDevLocation(e.target.value)}
            />
          </div>
          <div className="error" id="addError" role="alert">{error}</div>

          <div className="form-modal-actions">
            <button type="button" className="btn-light" onClick={onClose} disabled={busy}>Cancel</button>
            <button type="submit" disabled={busy} aria-busy={busy}>
              {busy ? <span className="spinner" aria-hidden="true" /> : <Icon name="plus" />}
              Add scale
            </button>
          </div>
        </form>
      )}
    </div>
  );
}
