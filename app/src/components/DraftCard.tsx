import { StyleSheet, View } from "react-native";
import dayjs from "dayjs";
import { PlannedDraft } from "../api/assistant";
import { colors, fonts, radii } from "../theme";
import { categoryStyle } from "../theme/categories";
import { formatDay, formatDuration, formatRange } from "../utils/time";
import { AppText, Badge, Card, Icon, IconButton, layout } from "./ui";

const WARNING = "#8a4b00";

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
  const category = categoryStyle(draft.category);
  const details = [
    formatDuration(draft.estimated_minutes),
    draft.category,
    `urgency ${draft.urgency}/5`,
    draft.deadline && `due ${dayjs(draft.deadline).format("ddd, MMM D HH:mm")}`,
    !draft.fixed_start && draft.preferred_time,
  ].filter(Boolean);
  const guessed = draft.guessed.map((name) => FIELD_LABELS[name] ?? name);

  return (
    <Card
      style={[
        styles.card,
        { borderLeftColor: category.accent },
        draft.status !== "placed" && styles.cardWarning,
      ]}
    >
      <View style={[styles.icon, { backgroundColor: category.tint }]}>
        <Icon name={category.icon} size={20} color={category.accent} />
      </View>
      <View style={[layout.flex, styles.body]}>
        <AppText variant="bodyStrong">{draft.title}</AppText>
        {draft.start_time && draft.end_time ? (
          <View style={layout.wrap}>
            <AppText variant="caption" color={colors.primaryContainer} style={styles.time}>
              {formatDay(draft.start_time)} · {formatRange(draft.start_time, draft.end_time)}
            </AppText>
            {draft.fixed_start ? <Badge label="FIXED" /> : null}
          </View>
        ) : (
          <AppText variant="caption" color={WARNING} style={styles.time}>
            No time found
          </AppText>
        )}
        {draft.note ? (
          <AppText variant="caption" color={WARNING}>
            {draft.note}
          </AppText>
        ) : null}
        <AppText variant="caption" color={colors.textMuted}>
          {details.join(" · ")}
        </AppText>
        {guessed.length ? (
          <AppText variant="caption" color={colors.textMuted}>
            Estimated: {guessed.join(", ")}
          </AppText>
        ) : null}
      </View>
      <View style={disabled && styles.disabled} pointerEvents={disabled ? "none" : "auto"}>
        <IconButton icon="edit" label={`Edit ${draft.title}`} onPress={onEdit} />
        <IconButton
          icon="close"
          label={`Remove ${draft.title}`}
          color={colors.textMuted}
          onPress={onRemove}
        />
      </View>
    </Card>
  );
}

const styles = StyleSheet.create({
  card: { flexDirection: "row", gap: 12, borderLeftWidth: 4 },
  cardWarning: { backgroundColor: "#fffaf2", borderLeftColor: colors.breakAccent },
  icon: {
    width: 36,
    height: 36,
    borderRadius: radii.full,
    alignItems: "center",
    justifyContent: "center",
  },
  body: { gap: 4 },
  time: { fontFamily: fonts.bold },
  disabled: { opacity: 0.4 },
});
