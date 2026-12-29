import { useEffect, useRef } from "react";
import type { AdminDevice } from "../types";
import { Icon } from "./Icon";

interface Props {
  device: AdminDevice | null;
  onClose: () => void;
}

/** QR code for a scale's monitor link, printable (print CSS keeps only #qrModal). */
export function QrModal({ device, onClose }: Props) {
  const closeBtn = useRef<HTMLButtonElement>(null);
  // The admin page re-renders on every live update; keep the callback in a ref so the effect
  // below only runs when the dialog opens/closes (not on every render).
  const closeRef = useRef(onClose);
  closeRef.current = onClose;
  const isOpen = device !== null;

  // Esc closes; focus moves into the dialog and back to where it was on close.
  useEffect(() => {
    if (!isOpen) return;
    const before = document.activeElement as HTMLElement | null;
    closeBtn.current?.focus();
    const onKey = (e: KeyboardEvent) => e.key === "Escape" && closeRef.current();
    window.addEventListener("keydown", onKey);
    return () => {
      window.removeEventListener("keydown", onKey);
      before?.focus?.();
    };
  }, [isOpen]);

  return (
    <div
      className={`modal${device ? " open" : ""}`}
      id="qrModal"
      onClick={(e) => e.target === e.currentTarget && onClose()}
    >
      {device && (
        <div className="card modal-card" role="dialog" aria-modal="true" aria-labelledby="qrTitle">
          <h3 id="qrTitle">{device.name}</h3>
          <div className="dev-id">{device.serial_number}</div>
          <div className="qr-frame">
            <img src={`/api/devices/${encodeURIComponent(device.serial_number)}/qr.svg`} alt={`QR code for ${device.name}`} />
          </div>
          <p className="qr-hint no-print">Scan to open this scale's live monitor.</p>
          <div className="url">{device.qr_url}</div>
          <div className="row no-print">
            <button type="button" className="btn-light" onClick={onClose} ref={closeBtn}>
              <Icon name="x" /> Close
            </button>
            <button type="button" onClick={() => window.print()}>
              <Icon name="printer" /> Print
            </button>
          </div>
        </div>
      )}
    </div>
  );
}
