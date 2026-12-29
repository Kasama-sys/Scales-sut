import { useEffect, useRef, useState, type FormEvent } from "react";
import { api } from "../lib/api";
import type { AdminDevice } from "../types";
import { Icon } from "./Icon";

interface Props {
  /** The scale to edit, or null = closed. */
  device: AdminDevice | null;
  onClose: () => void;
  /** Called after the change was saved. */
  onSaved: () => Promise<void> | void;
}

/** Pop-up to edit a scale's name and location (PATCH /api/devices/<id>). */
export function EditScaleModal({ device, onClose, onSaved }: Props) {
  const [name, setName] = useState("");
  const [location, setLocation] = useState("");
  const [error, setError] = useState("");
  const [busy, setBusy] = useState(false);
  const nameInput = useRef<HTMLInputElement>(null);
  const closeRef = useRef(onClose);
  closeRef.current = onClose;

  const id = device?.serial_number ?? null;

  // Fill the form only when the pop-up opens (live updates must not overwrite what is being typed).
  useEffect(() => {
    if (!id || !device) return;
    setName(device.name);
    setLocation(device.location ?? "");
    setError("");
    const before = document.activeElement as HTMLElement | null;
    nameInput.current?.focus();
    nameInput.current?.select();
    const onKey = (e: KeyboardEvent) => e.key === "Escape" && closeRef.current();
    window.addEventListener("keydown", onKey);
    return () => {
      window.removeEventListener("keydown", onKey);
      before?.focus?.();
    };
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, [id]);

  async function submit(e: FormEvent<HTMLFormElement>) {
    e.preventDefault();
    if (!id) return;
    setError("");
    setBusy(true);
    try {
      await api("PATCH", `/api/devices/${encodeURIComponent(id)}`, { name: name.trim(), location: location.trim() });
      await onSaved();
      onClose();
    } catch (ex) {
      setError((ex as Error).message);
    } finally {
      setBusy(false);
    }
  }

  return (
    <div className={`modal${device ? " open" : ""}`} id="editModal" onClick={(e) => e.target === e.currentTarget && !busy && onClose()}>
      {device && (
        <form className="card modal-card form-modal" role="dialog" aria-modal="true" aria-labelledby="editTitle" onSubmit={submit}>
          <div className="form-modal-head">
            <div>
              <h3 id="editTitle">Edit scale</h3>
              <div className="dev-id">SN {device.serial_number}</div>
            </div>
            <button type="button" className="btn-ghost-danger btn-small btn-icon" onClick={onClose} aria-label="Close" title="Close">
              <Icon name="x" size={16} />
            </button>
          </div>

          <div className="field">
            <label htmlFor="editName">Name</label>
            <input
              id="editName" placeholder="Bed 1" maxLength={64} required ref={nameInput}
              value={name} onChange={(e) => setName(e.target.value)}
            />
          </div>
          <div className="field">
            <label htmlFor="editLocation">Location <span className="hint">(optional)</span></label>
            <input
              id="editLocation" placeholder="Ward A, room 3" maxLength={64}
              value={location} onChange={(e) => setLocation(e.target.value)}
            />
          </div>
          <div className="error" role="alert">{error}</div>

          <div className="form-modal-actions">
            <button type="button" className="btn-light" onClick={onClose} disabled={busy}>Cancel</button>
            <button type="submit" disabled={busy || !name.trim()} aria-busy={busy}>
              {busy ? <span className="spinner" aria-hidden="true" /> : <Icon name="check" />}
              Save
            </button>
          </div>
        </form>
      )}
    </div>
  );
}
