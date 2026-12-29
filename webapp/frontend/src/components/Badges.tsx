/** Online / Offline: whether the scale sent anything in the last OFFLINE_AFTER_S seconds (.env). */
export function OnlineBadge({ online, id }: { online: boolean; id?: string }) {
  return (
    <span className={`badge ${online ? "online" : "offline"}`} id={id}>
      {online ? "Online" : "Offline"}
    </span>
  );
}
