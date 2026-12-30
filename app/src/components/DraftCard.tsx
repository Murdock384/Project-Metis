import { StyleSheet, Text, TouchableOpacity, View } from "react-native";
import dayjs from "dayjs";
import { PlannedDraft } from "../api/assistant";
import { formatDay, formatDuration, formatRange } from "../utils/time";

const FIELD_LABELS: Record<string, string> = {
  estimated_minutes: "duration",
  urgency: "urgency",
  difficulty: "difficulty",
  category: "category",
  fixed_start: "start time",
  earliest_start: "earliest start",
  deadline: "deadline",
  preferred_time: "time of day",
};

interface DraftCardProps {
  draft: PlannedDraft;
  disabled: boolean;
  onEdit: () => void;
  onRemove: () => void;
}

export function DraftCard({ draft, disabled, onEdit, onRemove }: DraftCardProps) {
  const details = [
    formatDuration(draft.estimated_minutes),
    draft.category,
    `urgency ${draft.urgency}/5`,
    draft.deadline && `due ${dayjs(draft.deadline).format("ddd, MMM D HH:mm")}`,
    !draft.fixed_start && draft.preferred_time,
  ].filter(Boolean);
  const guessed = draft.guessed.map((name) => FIELD_LABELS[name] ?? name);

  return (
    <View style={[styles.card, draft.status !== "placed" && styles.cardWarning]}>
      <Text style={styles.title}>{draft.title}</Text>
      {draft.start_time && draft.end_time ? (
        <Text style={styles.time}>
          {formatDay(draft.start_time)} · {formatRange(draft.start_time, draft.end_time)}
          {draft.fixed_start ? " · fixed" : ""}
        </Text>
      ) : (
        <Text style={styles.noTime}>No time found</Text>
      )}
      {draft.note && <Text style={styles.note}>{draft.note}</Text>}
      <Text style={styles.details}>{details.join(" · ")}</Text>
      {guessed.length > 0 && (
        <Text style={styles.guessed}>Estimated: {guessed.join(", ")}</Text>
      )}
      <View style={styles.actions}>
        <TouchableOpacity
          onPress={onEdit}
          disabled={disabled}
          accessibilityRole="button"
          accessibilityLabel={`Edit ${draft.title}`}
        >
          <Text style={[styles.edit, disabled && styles.disabled]}>Edit</Text>
        </TouchableOpacity>
        <TouchableOpacity
          onPress={onRemove}
          disabled={disabled}
          accessibilityRole="button"
          accessibilityLabel={`Remove ${draft.title}`}
        >
          <Text style={[styles.remove, disabled && styles.disabled]}>Remove</Text>
        </TouchableOpacity>
      </View>
    </View>
  );
}

const styles = StyleSheet.create({
  card: {
    borderWidth: 1,
    borderColor: "#dbe3f0",
    borderRadius: 12,
    padding: 14,
    marginBottom: 10,
    backgroundColor: "white",
  },
  cardWarning: { borderColor: "#d97706", backgroundColor: "#fffbeb" },
  title: { fontSize: 16, fontWeight: "600", color: "#111" },
  time: { fontSize: 14, fontWeight: "600", color: "#2563eb", marginTop: 4 },
  noTime: { fontSize: 14, fontWeight: "600", color: "#92400e", marginTop: 4 },
  note: { fontSize: 13, color: "#92400e", marginTop: 4 },
  details: { fontSize: 13, color: "#444", marginTop: 6 },
  guessed: { fontSize: 12, color: "#666", fontStyle: "italic", marginTop: 4 },
  actions: { flexDirection: "row", gap: 20, marginTop: 10 },
  edit: { color: "#2563eb", fontWeight: "600", paddingVertical: 4 },
  remove: { color: "#b91c1c", fontWeight: "600", paddingVertical: 4 },
  disabled: { opacity: 0.4 },
});
