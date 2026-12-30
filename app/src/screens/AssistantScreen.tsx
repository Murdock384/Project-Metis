import { useRef, useState } from "react";
import {
  ActivityIndicator,
  KeyboardAvoidingView,
  Platform,
  SafeAreaView,
  ScrollView,
  StyleSheet,
  Text,
  TextInput,
  TouchableOpacity,
  View,
} from "react-native";
import { Draft } from "../api/assistant";
import { DraftCard } from "../components/DraftCard";
import { DraftEditor } from "../components/DraftEditor";
import { Assistant } from "../hooks/useAssistant";
import { useVoiceRecorder } from "../hooks/useVoiceRecorder";

const EXAMPLES = [
  "Gym tomorrow morning for an hour",
  "Finish my essay by Friday, about 3 hours",
  "Dentist at 3pm tomorrow, then buy groceries",
];

function Bubble({ role, text }: { role: "user" | "assistant"; text: string }) {
  const mine = role === "user";
  return (
    <View style={[styles.bubble, mine ? styles.userBubble : styles.assistantBubble]}>
      <Text style={mine ? styles.userText : styles.assistantText}>{text}</Text>
    </View>
  );
}

interface AssistantScreenProps {
  assistant: Assistant;
  onClose: () => void;
}

export function AssistantScreen({ assistant, onClose }: AssistantScreenProps) {
  const [text, setText] = useState("");
  const [editing, setEditing] = useState<Draft | null>(null);
  const scroll = useRef<ScrollView>(null);
  const { messages, drafts, error, isBusy, isThinking, pendingPrompt } = assistant;

  const recorder = useVoiceRecorder({
    onRecorded: (audioUri) => assistant.send({ text: "", audioUri }),
    onError: assistant.setError,
  });

  const startRecording = () => {
    assistant.setError(null);
    recorder.start();
  };

  const sendText = () => {
    const message = text.trim();
    if (!message || isBusy) return;
    setText("");
    assistant.send({ text: message });
  };

  const close = async () => {
    if (recorder.isRecording) await recorder.cancel();
    onClose();
  };

  const unplaced = drafts.filter((draft) => draft.status === "unplaced").length;
  const hasConflict = drafts.some((draft) => draft.status === "conflict");
  const cannotConfirm = isBusy || hasConflict;

  return (
    <SafeAreaView style={styles.container}>
      <KeyboardAvoidingView
        style={styles.container}
        behavior={Platform.OS === "ios" ? "padding" : undefined}
      >
        <View style={styles.header}>
          <Text style={styles.headerTitle}>Metis Assistant</Text>
          <TouchableOpacity onPress={close} accessibilityRole="button">
            <Text style={styles.link}>Close</Text>
          </TouchableOpacity>
        </View>

        <ScrollView
          ref={scroll}
          style={styles.container}
          contentContainerStyle={styles.content}
          keyboardShouldPersistTaps="handled"
          onContentSizeChange={() => scroll.current?.scrollToEnd({ animated: true })}
        >
          {messages.length === 0 && !pendingPrompt && (
            <View>
              <Text style={styles.intro}>
                Tell me what you need to do. I'll turn it into tasks and find time for
                them. Nothing is saved until you confirm.
              </Text>
              {EXAMPLES.map((example) => (
                <TouchableOpacity
                  key={example}
                  style={styles.example}
                  onPress={() => setText(example)}
                  accessibilityRole="button"
                >
                  <Text style={styles.link}>{example}</Text>
                </TouchableOpacity>
              ))}
            </View>
          )}

          {messages.map((message, index) => (
            <Bubble key={index} {...message} />
          ))}
          {pendingPrompt && (
            <Bubble role="user" text={pendingPrompt.text || "Voice message"} />
          )}
          {assistant.retry && (
            <TouchableOpacity
              style={styles.retry}
              onPress={assistant.retry}
              disabled={isBusy}
              accessibilityRole="button"
              accessibilityLabel="Try again"
            >
              <Text style={styles.link}>Not answered. Try again</Text>
            </TouchableOpacity>
          )}
          {isThinking && <ActivityIndicator style={styles.thinking} color="#2563eb" />}

          {drafts.length > 0 && (
            <View style={styles.drafts}>
              <Text style={styles.draftsTitle}>Proposed plan (not saved yet)</Text>
              {drafts.map((draft) => (
                <DraftCard
                  key={draft.id}
                  draft={draft}
                  disabled={isBusy}
                  onEdit={() => setEditing(draft)}
                  onRemove={() => assistant.removeDraft(draft.id)}
                />
              ))}
              {hasConflict && (
                <Text style={styles.hint}>
                  Edit or remove the conflicting task before confirming.
                </Text>
              )}
              {unplaced > 0 && (
                <Text style={styles.hint}>
                  {unplaced} without a time will be saved as pending.
                </Text>
              )}
              <View style={styles.row}>
                <TouchableOpacity
                  style={[styles.button, cannotConfirm && styles.disabled]}
                  onPress={assistant.confirm}
                  disabled={cannotConfirm}
                  accessibilityRole="button"
                >
                  <Text style={styles.buttonText}>
                    {assistant.isConfirming ? "Saving..." : `Confirm ${drafts.length}`}
                  </Text>
                </TouchableOpacity>
                <TouchableOpacity
                  style={styles.plainButton}
                  onPress={assistant.discard}
                  disabled={isBusy}
                  accessibilityRole="button"
                >
                  <Text style={styles.discardText}>Discard</Text>
                </TouchableOpacity>
              </View>
            </View>
          )}

          {error && (
            <View style={styles.error} accessibilityRole="alert">
              <Text style={styles.errorText}>{error}</Text>
            </View>
          )}
        </ScrollView>

        {recorder.isRecording ? (
          <View style={styles.composer}>
            <Text style={styles.recording}>
              Recording {Math.floor(recorder.seconds / 60)}:
              {String(recorder.seconds % 60).padStart(2, "0")}
            </Text>
            <TouchableOpacity
              style={styles.plainButton}
              onPress={recorder.cancel}
              accessibilityRole="button"
            >
              <Text style={styles.discardText}>Cancel</Text>
            </TouchableOpacity>
            <TouchableOpacity
              style={styles.button}
              onPress={recorder.stop}
              accessibilityRole="button"
            >
              <Text style={styles.buttonText}>Stop and send</Text>
            </TouchableOpacity>
          </View>
        ) : (
          <View style={styles.composer}>
            <TextInput
              style={styles.input}
              value={text}
              onChangeText={setText}
              placeholder="What do you need to do?"
              placeholderTextColor="#777"
              accessibilityLabel="Message"
              maxLength={4000}
              multiline
            />
            {text.trim() ? (
              <TouchableOpacity
                style={[styles.button, isBusy && styles.disabled]}
                onPress={sendText}
                disabled={isBusy}
                accessibilityRole="button"
              >
                <Text style={styles.buttonText}>Send</Text>
              </TouchableOpacity>
            ) : (
              <TouchableOpacity
                style={[styles.button, isBusy && styles.disabled]}
                onPress={startRecording}
                disabled={isBusy}
                accessibilityRole="button"
                accessibilityLabel="Record a voice message"
              >
                <Text style={styles.buttonText}>Speak</Text>
              </TouchableOpacity>
            )}
          </View>
        )}
      </KeyboardAvoidingView>

      {editing && (
        <DraftEditor
          draft={editing}
          onClose={() => setEditing(null)}
          onSave={(draft) => {
            setEditing(null);
            assistant.updateDraft(draft);
          }}
        />
      )}
    </SafeAreaView>
  );
}

const styles = StyleSheet.create({
  container: { flex: 1, backgroundColor: "#fff" },
  header: {
    flexDirection: "row",
    justifyContent: "space-between",
    alignItems: "center",
    paddingHorizontal: 16,
    paddingVertical: 12,
    borderBottomWidth: 1,
    borderBottomColor: "#eee",
  },
  headerTitle: { fontSize: 18, fontWeight: "700" },
  link: { color: "#2563eb", fontWeight: "600", fontSize: 14 },
  content: { padding: 16 },
  intro: { fontSize: 15, lineHeight: 22, color: "#333", marginBottom: 14 },
  example: {
    borderWidth: 1,
    borderColor: "#dbe3f0",
    borderRadius: 10,
    padding: 12,
    marginBottom: 8,
  },
  bubble: { maxWidth: "85%", borderRadius: 14, padding: 12, marginBottom: 10 },
  userBubble: { alignSelf: "flex-end", backgroundColor: "#2563eb" },
  assistantBubble: { alignSelf: "flex-start", backgroundColor: "#f1f4f9" },
  userText: { color: "white", fontSize: 15 },
  assistantText: { color: "#111", fontSize: 15 },
  retry: { alignSelf: "flex-end", paddingVertical: 4, marginBottom: 10 },
  thinking: { alignSelf: "flex-start", margin: 8 },
  drafts: { marginTop: 6 },
  draftsTitle: { fontSize: 14, fontWeight: "700", color: "#333", marginBottom: 8 },
  hint: { fontSize: 13, color: "#92400e", marginBottom: 8 },
  row: { flexDirection: "row", alignItems: "center", gap: 8 },
  button: {
    backgroundColor: "#2563eb",
    paddingHorizontal: 16,
    paddingVertical: 11,
    borderRadius: 8,
  },
  buttonText: { color: "white", fontWeight: "600", fontSize: 14 },
  plainButton: { paddingHorizontal: 12, paddingVertical: 11 },
  discardText: { color: "#b91c1c", fontWeight: "600", fontSize: 14 },
  disabled: { opacity: 0.4 },
  error: {
    backgroundColor: "#fef2f2",
    borderRadius: 10,
    padding: 12,
    marginTop: 12,
    gap: 8,
  },
  errorText: { color: "#991b1b", fontSize: 14 },
  composer: {
    flexDirection: "row",
    alignItems: "center",
    gap: 8,
    padding: 12,
    borderTopWidth: 1,
    borderTopColor: "#eee",
  },
  recording: { flex: 1, color: "#b91c1c", fontWeight: "600" },
  input: {
    flex: 1,
    borderWidth: 1,
    borderColor: "#ccc",
    borderRadius: 10,
    paddingHorizontal: 12,
    paddingVertical: 10,
    fontSize: 15,
    maxHeight: 120,
  },
});
