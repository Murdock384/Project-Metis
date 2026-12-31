import { useState } from "react";
import {
  KeyboardAvoidingView,
  Modal,
  Platform,
  ScrollView,
  StyleSheet,
  View,
} from "react-native";
import { useSafeAreaInsets } from "react-native-safe-area-context";
import dayjs from "dayjs";
import { Draft, PreferredTime } from "../api/assistant";
import { colors, radii, spacing } from "../theme";
import { CATEGORIES } from "../theme/categories";
import { parseTime, toLocalIso } from "../utils/time";
import {
  AppText,
  Button,
  Chip,
  Field,
  IconButton,
  Input,
  layout,
  Message,
  Segmented,
} from "./ui";

const RATINGS = [1, 2, 3, 4, 5].map((value) => ({ value, label: String(value) }));
const PREFERRED: { value: PreferredTime | "any"; label: string }[] = [
  { value: "any", label: "Any" },
  { value: "morning", label: "Morning" },
  { value: "afternoon", label: "Afternoon" },
  { value: "evening", label: "Evening" },
];
const DATE_FORMAT = "YYYY-MM-DD HH:MM";

const toInput = (value: string | null) =>
  value ? dayjs(value).format("YYYY-MM-DD HH:mm") : "";

/** null for an empty field, undefined for something that isn't a date. */
function fromInput(value: string): string | null | undefined {
  const text = value.trim();
  if (!text) return null;
  const match = /^(\d{4}-\d{2}-\d{2})\s+(\d{1,2}:\d{2})$/.exec(text);
  const time = match && parseTime(match[2]);
  if (!match || !time) return undefined;
  const day = dayjs(match[1]);
  // dayjs rolls 2027-02-31 over into March instead of rejecting it.
  if (day.format("YYYY-MM-DD") !== match[1]) return undefined;
  return toLocalIso(day.hour(time.hour).minute(time.minute));
}

interface DraftEditorProps {
  draft: Draft;
  onClose: () => void;
  onSave: (draft: Draft) => void;
}

export function DraftEditor({ draft, onClose, onSave }: DraftEditorProps) {
  const insets = useSafeAreaInsets();
  const [title, setTitle] = useState(draft.title);
  const [minutes, setMinutes] = useState(String(draft.estimated_minutes));
  const [category, setCategory] = useState(draft.category);
  const [urgency, setUrgency] = useState(draft.urgency);
  const [difficulty, setDifficulty] = useState(draft.difficulty);
  const [preferred, setPreferred] = useState<PreferredTime | "any">(
    draft.preferred_time ?? "any",
  );
  const [fixedStart, setFixedStart] = useState(toInput(draft.fixed_start));
  const [earliest, setEarliest] = useState(toInput(draft.earliest_start));
  const [deadline, setDeadline] = useState(toInput(draft.deadline));
  const [error, setError] = useState<string | null>(null);

  const save = () => {
    const duration = Number(minutes);
    const times = {
      fixed_start: fromInput(fixedStart),
      earliest_start: fromInput(earliest),
      deadline: fromInput(deadline),
    };
    if (!title.trim()) return setError("Enter a title.");
    if (!Number.isInteger(duration) || duration < 1 || duration > 1440) {
      return setError("Enter a duration between 1 and 1440 minutes.");
    }
    if (Object.values(times).includes(undefined)) {
      return setError("Write dates like 2027-01-15 14:30, or leave them empty.");
    }
    const next: Draft = {
      ...draft,
      ...(times as Pick<Draft, "fixed_start" | "earliest_start" | "deadline">),
      title: title.trim(),
      estimated_minutes: duration,
      category,
      urgency,
      difficulty,
      preferred_time: preferred === "any" ? null : preferred,
    };
    // Once changed by the user, a value is no longer an estimate.
    next.guessed = draft.guessed.filter(
      (name) => next[name as keyof Draft] === draft[name as keyof Draft],
    );
    onSave(next);
  };

  return (
    <Modal visible animationType="slide" transparent onRequestClose={onClose}>
      <KeyboardAvoidingView
        style={styles.backdrop}
        behavior={Platform.OS === "ios" ? "padding" : undefined}
      >
        <View style={[styles.sheet, { paddingBottom: insets.bottom + 16 }]}>
          <View style={layout.between}>
            <AppText variant="h2">Edit draft</AppText>
            <IconButton icon="close" label="Close editor" onPress={onClose} />
          </View>
          <ScrollView
            contentContainerStyle={styles.form}
            keyboardShouldPersistTaps="handled"
          >
            <Field label="Title">
              <Input
                accessibilityLabel="Title"
                value={title}
                onChangeText={setTitle}
                maxLength={200}
              />
            </Field>
            <Field label="Estimated time (minutes)">
              <Input
                accessibilityLabel="Duration in minutes"
                value={minutes}
                onChangeText={setMinutes}
                keyboardType="number-pad"
              />
            </Field>
            <Field label="Category">
              <ScrollView
                horizontal
                showsHorizontalScrollIndicator={false}
                contentContainerStyle={styles.chips}
              >
                {CATEGORIES.map((item) => (
                  <Chip
                    key={item}
                    label={item}
                    selected={item === category}
                    onPress={() => setCategory(item)}
                  />
                ))}
              </ScrollView>
            </Field>
            <View style={styles.pair}>
              <View style={layout.flex}>
                <Field label="Difficulty">
                  <Segmented options={RATINGS} value={difficulty} onChange={setDifficulty} />
                </Field>
              </View>
              <View style={layout.flex}>
                <Field label="Urgency">
                  <Segmented options={RATINGS} value={urgency} onChange={setUrgency} />
                </Field>
              </View>
            </View>
            <Field label="Preferred time of day">
              <Segmented options={PREFERRED} value={preferred} onChange={setPreferred} />
            </Field>
            <Field label="Exact start (empty: Metis picks a time)">
              <Input
                accessibilityLabel="Exact start"
                value={fixedStart}
                onChangeText={setFixedStart}
                placeholder={DATE_FORMAT}
              />
            </Field>
            <Field label="Not before">
              <Input
                accessibilityLabel="Not before"
                value={earliest}
                onChangeText={setEarliest}
                placeholder={DATE_FORMAT}
              />
            </Field>
            <Field label="Deadline">
              <Input
                accessibilityLabel="Deadline"
                value={deadline}
                onChangeText={setDeadline}
                placeholder={DATE_FORMAT}
              />
            </Field>
          </ScrollView>
          {error ? <Message tone="error">{error}</Message> : null}
          <Button label="Update plan" icon="check" onPress={save} />
        </View>
      </KeyboardAvoidingView>
    </Modal>
  );
}

const styles = StyleSheet.create({
  backdrop: {
    flex: 1,
    backgroundColor: "rgba(0, 20, 20, 0.4)",
    justifyContent: "flex-end",
  },
  sheet: {
    width: "100%",
    maxWidth: 480,
    alignSelf: "center",
    maxHeight: "92%",
    gap: 12,
    padding: spacing.margin,
    backgroundColor: colors.background,
    borderTopLeftRadius: radii.xxl,
    borderTopRightRadius: radii.xxl,
  },
  form: { gap: 16, paddingBottom: 8 },
  chips: { gap: 8, paddingRight: 8 },
  pair: { flexDirection: "row", gap: 12 },
});
