import { fmtG } from "../lib/format";
import type { AdminDevice } from "../types";
import { OnlineBadge } from "./Badges";
import { Icon } from "./Icon";

interface Props {
  device: AdminDevice;
  onMonitor: (d: AdminDevice) => void;
  onEdit: (d: AdminDevice) => void;
  onShowQr: (d: AdminDevice) => void;
  onDelete: (d: AdminDevice) => void;
}

/** One scale on the admin dashboard. */
export function DeviceCard({ device: d, onMonitor, onEdit, onShowQr, onDelete }: Props) {
  const offlineClass = d.online ? "" : " is-offline";

  return (
    <article className={`card dev-card${offlineClass}`} id={`card-${d.serial_number}`} aria-label={d.name}>
      <div className="dev-head">
        <div className="dev-title">
          <div className="dev-name" title={d.name}>{d.name}</div>
          <div className="dev-id">
            SN {d.serial_number}
            {d.location && <span className="dev-loc" title={d.location}> · {d.location}</span>}
          </div>
        </div>
        <OnlineBadge online={d.online} />
      </div>

      <div className="kv">
        <div className="kv-main"><span>Dispensed</span><b>{fmtG(d.dispensed)}</b></div>
        <div><span>Start weight</span><b>{fmtG(d.start_weight)}</b></div>
        <div><span>Current weight</span><b>{fmtG(d.current_weight)}</b></div>
      </div>
      <div className="dev-user">User ID <b>{d.user_id ?? "--"}</b></div>

      <div className="dev-actions">
        <button type="button" className="btn-small" onClick={() => onMonitor(d)}>
          <Icon name="monitor" size={14} /> Monitor
        </button>
        <button
          type="button" className="btn-light btn-small btn-icon push" onClick={() => onEdit(d)}
          aria-label={`Edit ${d.name}`} title="Edit name and location"
        >
          <Icon name="edit" size={15} />
        </button>
        <button type="button" className="btn-light btn-small btn-icon" onClick={() => onShowQr(d)} aria-label={`QR code of ${d.name}`} title="QR code">
          <Icon name="qr" size={15} />
        </button>
        <button
          type="button"
          className="btn-ghost-danger btn-small btn-icon"
          onClick={() => onDelete(d)}
          aria-label={`Delete ${d.name}`}
          title="Delete scale"
        >
          <Icon name="trash" size={15} />
        </button>
      </div>
    </article>
  );
}
