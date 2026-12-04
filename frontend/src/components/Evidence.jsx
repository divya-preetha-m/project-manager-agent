import { Quote } from "lucide-react";
import { useApi } from "../hooks/useApi";

/**
 * Shows the transcript quote that supports a draft or record, plus the
 * referenced transcript lines when a meeting is available.
 */
export default function Evidence({ quote, lineIds, meetingId, compact = false }) {
  const { data } = useApi(meetingId ? `/meetings/${meetingId}/transcript` : null);
  const lines = data?.lines || [];
  const referenced = Array.isArray(lineIds) && lineIds.length ? lines.filter((l) => lineIds.includes(l.id)) : [];

  if (!quote && !referenced.length) {
    return (
      <p className="text-xs text-ink-400">
        No transcript evidence — this item was derived from integration data or already existed.
      </p>
    );
  }

  return (
    <div className="rounded-lg border border-ink-200 bg-ink-50/60 p-3">
      <div className="flex items-center gap-2 text-[11px] font-semibold uppercase tracking-wide text-ink-500">
        <Quote size={12} /> Transcript evidence
      </div>
      {quote && <p className="mt-2 text-sm italic leading-relaxed text-ink-700">“{quote}”</p>}
      {referenced.length > 0 && !compact && (
        <ul className="mt-2 space-y-1">
          {referenced.map((line) => (
            <li key={line.id} className="text-xs text-ink-500">
              <span className="font-mono text-[10px] text-ink-400">{line.timestamp_label || "--:--"}</span>{" "}
              <span className="font-medium text-ink-600">{line.speaker || "Speaker"}:</span> {line.text}
            </li>
          ))}
        </ul>
      )}
    </div>
  );
}
