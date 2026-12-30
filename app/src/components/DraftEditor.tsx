import { useState } from "react";
import {
  KeyboardAvoidingView,
  Modal,
  Platform,
  ScrollView,
  StyleSheet,
  Text,
  TextInput,
  TouchableOpacity,
  View,
} from "react-native";
import dayjs from "dayjs";
import { Draft, PreferredTime } from "../api/assistant";
import { parseTime, toLocalIso } from "../utils/time";

const RATINGS = [1, 2, 3, 4, 5].map((value) => ({ value, label: String(value) }));
const PREFERRED: { value: PreferredTime | null; label: string }[] = [
  { value: null, label: "Any" },
  { value: "morning", label: "Morning" },
  { value: "afternoon", label: "Afternoon" },
  { value: "evening", label: "Evening" },
];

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

function Options<T>({
  label,
  options,
  value,
  onChange,
}: {
  label: string;
  options: { value: T; label: string }[];
  value: T;
  onChange: (value: T) => void;
}) {
  return (
    <>
      <Text style={styles.label}>{label}</Text>
      <View style={styles.options}>
        {options.map((option) => {
          const selected = option.value === value;
          return (
            <TouchableOpacity
              key={option.label}
              style={[styles.option, selected && styles.optionSelected]}
              onPress={() => onChange(option.value)}
              accessibilityRole="button"
              accessibilityLabel={`${label}: ${option.label}`}
              accessibilityState={{ selected }}
            >
              <Text style={selected ? styles.optionTextSelected : styles.optionText}>
                {option.label}
              </Text>
            </TouchableOpacity>
          );
        })}
      </View>
    </>
  );
}

interface DraftEditorProps {
  draft: Draft;
  onClose: () => void;
  onSave: (draft: Draft) => void;
}

export function DraftEditor({ draft, onClose, onSave }: DraftEditorProps) {
  const [title, setTitle] = useState(draft.title);
  const [minutes, setMinutes] = useState(String(draft.estimated_minutes));
  const [urgency, setUrgency] = useState(draft.urgency);
  const [difficulty, setDifficulty] = useState(draft.difficulty);
  const [preferred, setPreferred] = useState(draft.preferred_time);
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
    const next = {
      ...draft,
      ...(times as Pick<Draft, "fixed_start" | "earliest_start" | "deadline">),
      title: title.trim(),
      estimated_minutes: duration,
      urgency,
      difficulty,
      preferred_time: preferred,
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
        <View style={styles.sheet}>
          <ScrollView keyboardShouldPersistTaps="handled">
            <Text style={styles.heading}>Edit draft</Text>

            <Text style={styles.label}>Title</Text>
            <TextInput
              style={styles.input}
              value={title}
              onChangeText={setTitle}
              maxLength={200}
              accessibilityLabel="Title"
            />

            <Text style={styles.label}>Duration in minutes</Text>
            <TextInput
              style={styles.input}
              value={minutes}
              onChangeText={setMinutes}
              keyboardType="number-pad"
              accessibilityLabel="Duration in minutes"
            />

            <Options label="Urgency" options={RATINGS} value={urgency} onChange={setUrgency} />
            <Options
              label="Difficulty"
              options={RATINGS}
              value={difficulty}
              onChange={setDifficulty}
            />
            <Options
              label="Preferred time of day"
              options={PREFERRED}
              value={preferred}
              onChange={setPreferred}
            />

            <Text style={styles.label}>Exact start (empty: Metis picks a time)</Text>
            <TextInput
              style={styles.input}
              value={fixedStart}
              onChangeText={setFixedStart}
              placeholder="YYYY-MM-DD HH:MM"
              placeholderTextColor="#777"
              accessibilityLabel="Exact start"
            />
            <Text style={styles.label}>Not before</Text>
            <TextInput
              style={styles.input}
              value={earliest}
              onChangeText={setEarliest}
              placeholder="YYYY-MM-DD HH:MM"
              placeholderTextColor="#777"
              accessibilityLabel="Not before"
            />
            <Text style={styles.label}>Deadline</Text>
            <TextInput
              style={styles.input}
              value={deadline}
              onChangeText={setDeadline}
              placeholder="YYYY-MM-DD HH:MM"
              placeholderTextColor="#777"
              accessibilityLabel="Deadline"
            />

            {error && <Text style={styles.error}>{error}</Text>}
            <View style={styles.actions}>
              <TouchableOpacity
                style={styles.button}
                onPress={onClose}
                accessibilityRole="button"
              >
                <Text style={styles.cancelText}>Cancel</Text>
              </TouchableOpacity>
              <TouchableOpacity
                style={[styles.button, styles.save]}
                onPress={save}
                accessibilityRole="button"
              >
                <Text style={styles.saveText}>Update plan</Text>
              </TouchableOpacity>
            </View>
          </ScrollView>
        </View>
      </KeyboardAvoidingView>
    </Modal>
  );
}

const styles = StyleSheet.create({
  backdrop: {
    flex: 1,
    backgroundColor: "rgba(0,0,0,0.4)",
    justifyContent: "flex-end",
  },
  sheet: {
    backgroundColor: "white",
    borderTopLeftRadius: 16,
    borderTopRightRadius: 16,
    padding: 20,
    maxHeight: "90%",
  },
  heading: { fontSize: 18, fontWeight: "600" },
  label: { fontSize: 13, color: "#444", marginTop: 12, marginBottom: 4 },
  input: {
    borderWidth: 1,
    borderColor: "#ccc",
    borderRadius: 8,
    paddingHorizontal: 12,
    paddingVertical: 8,
    fontSize: 15,
  },
  options: { flexDirection: "row", flexWrap: "wrap", gap: 8 },
  option: {
    minWidth: 40,
    alignItems: "center",
    borderWidth: 1,
    borderColor: "#ccc",
    borderRadius: 20,
    paddingHorizontal: 12,
    paddingVertical: 8,
  },
  optionSelected: { backgroundColor: "#2563eb", borderColor: "#2563eb" },
  optionText: { color: "#333" },
  optionTextSelected: { color: "white", fontWeight: "600" },
  error: { color: "#b91c1c", marginTop: 12 },
  actions: {
    flexDirection: "row",
    justifyContent: "flex-end",
    gap: 10,
    marginTop: 20,
  },
  button: { paddingHorizontal: 18, paddingVertical: 10, borderRadius: 8 },
  save: { backgroundColor: "#2563eb" },
  saveText: { color: "white", fontWeight: "600" },
  cancelText: { color: "#444" },
});
