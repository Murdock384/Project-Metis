import { NativeStackScreenProps } from "@react-navigation/native-stack";
import { useEffect, useState } from "react";
import {
  ActivityIndicator,
  KeyboardAvoidingView,
  Platform,
  Pressable,
  StyleSheet,
  View,
} from "react-native";
import { Draft } from "../api/assistant";
import { DraftCard } from "../components/DraftCard";
import { DraftEditor } from "../components/DraftEditor";
import {
  AppText,
  Button,
  Card,
  Icon,
  IconButton,
  Input,
  layout,
  Message,
  Screen,
} from "../components/ui";
import { useAssistant } from "../hooks/useAssistant";
import { useVoiceRecorder } from "../hooks/useVoiceRecorder";
import { RootStackParamList } from "../navigation/types";
import { colors, radii, shadows } from "../theme";

const EXAMPLES = [
  "Gym tomorrow morning for an hour",
  "Finish my essay by Friday, about 3 hours",
  "Dentist at 3pm tomorrow, then buy groceries",
];

function Bubble({ role, text }: { role: "user" | "assistant"; text: string }) {
  const mine = role === "user";
  return (
    <View style={[styles.bubble, mine ? styles.userBubble : styles.assistantBubble]}>
      <AppText color={mine ? colors.onPrimary : colors.text}>{text}</AppText>
    </View>
  );
}

export function AssistantScreen({
  navigation,
}: NativeStackScreenProps<RootStackParamList, "Assistant">) {
  const assistant = useAssistant();
  const { messages, drafts, error, isBusy, isThinking, pendingPrompt, savedDate } = assistant;
  const [text, setText] = useState("");
  const [editing, setEditing] = useState<Draft | null>(null);

  const recorder = useVoiceRecorder({
    onRecorded: (audioUri) => assistant.send({ text: "", audioUri }),
    onError: assistant.setError,
  });

  // Leaving by any route, including the system back gesture, drops the recording.
  const { isRecording, cancel } = recorder;
  useEffect(
    () =>
      navigation.addListener("beforeRemove", () => {
        if (isRecording) cancel();
      }),
    [navigation, isRecording, cancel],
  );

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

  const unplaced = drafts.filter((draft) => draft.status === "unplaced").length;
  const hasConflict = drafts.some((draft) => draft.status === "conflict");
  const time = `${Math.floor(recorder.seconds / 60)}:${String(recorder.seconds % 60).padStart(2, "0")}`;

  const composer = isRecording ? (
    <View style={layout.row}>
      <View style={styles.recordingDot} />
      <AppText variant="bodyStrong" color={colors.error} style={layout.flex}>
        Recording {time}
      </AppText>
      <Button compact variant="ghost" label="Cancel" onPress={recorder.cancel} />
      <Button compact icon="send" label="Stop and send" onPress={recorder.stop} />
    </View>
  ) : (
    <View style={styles.composer}>
      <Input
        accessibilityLabel="Message"
        style={styles.input}
        value={text}
        onChangeText={setText}
        placeholder="What do you need to do?"
        maxLength={4000}
        multiline
      />
      <Pressable
        accessibilityRole="button"
        accessibilityLabel={text.trim() ? "Send" : "Record a voice message"}
        accessibilityState={{ disabled: isBusy }}
        disabled={isBusy}
        onPress={text.trim() ? sendText : startRecording}
        style={[styles.sendButton, isBusy && styles.dimmed]}
      >
        <Icon name={text.trim() ? "send" : "mic"} color={colors.onPrimary} />
      </Pressable>
    </View>
  );

  return (
    <KeyboardAvoidingView
      style={layout.flex}
      behavior={Platform.OS === "ios" ? "padding" : undefined}
    >
      <Screen
        title="Metis Assistant"
        left={<IconButton icon="arrow-back" label="Back" onPress={navigation.goBack} />}
        footer={composer}
        followContent
      >
        {messages.length === 0 && !pendingPrompt ? (
          <>
            <Card style={styles.intro}>
              <View style={styles.introIcon}>
                <Icon name="auto-awesome" size={20} />
              </View>
              <View style={layout.flex}>
                <AppText variant="h3">What's on your mind?</AppText>
                <AppText color={colors.textMuted}>
                  Type or say what you need to do. Metis turns it into tasks and finds time
                  for them. Nothing is saved until you confirm.
                </AppText>
              </View>
            </Card>
            <View style={styles.examples}>
              {EXAMPLES.map((example) => (
                <Pressable
                  key={example}
                  accessibilityRole="button"
                  onPress={() => setText(example)}
                  style={styles.example}
                >
                  <AppText variant="caption" color={colors.primaryContainer}>
                    {example}
                  </AppText>
                </Pressable>
              ))}
            </View>
          </>
        ) : null}

        {messages.map((message, index) => (
          <Bubble key={index} {...message} />
        ))}
        {pendingPrompt ? (
          <Bubble role="user" text={pendingPrompt.text || "Voice message"} />
        ) : null}
        {assistant.retry ? (
          <Button
            compact
            variant="ghost"
            icon="refresh"
            label="Not answered. Try again"
            disabled={isBusy}
            onPress={assistant.retry}
            style={styles.retry}
          />
        ) : null}
        {isThinking ? (
          <ActivityIndicator style={styles.thinking} color={colors.primary} />
        ) : null}

        {savedDate ? (
          <Button
            compact
            variant="tonal"
            icon="event-note"
            label="See it in Planner"
            onPress={() =>
              navigation.popTo("Tabs", { screen: "Planner", params: { date: savedDate } })
            }
            style={styles.planner}
          />
        ) : null}

        {drafts.length ? (
          <View style={styles.drafts}>
            <AppText variant="label" color={colors.textMuted}>
              PROPOSED PLAN, NOT SAVED YET
            </AppText>
            {drafts.map((draft) => (
              <DraftCard
                key={draft.id}
                draft={draft}
                disabled={isBusy}
                onEdit={() => setEditing(draft)}
                onRemove={() => assistant.removeDraft(draft.id)}
              />
            ))}
            {hasConflict ? (
              <Message>Edit or remove the conflicting task before confirming.</Message>
            ) : null}
            {unplaced ? (
              <Message>{`${unplaced} without a time will be saved as unscheduled.`}</Message>
            ) : null}
            <View style={styles.actions}>
              <Button
                label={`Confirm ${drafts.length}`}
                icon="check"
                loading={assistant.isConfirming}
                disabled={isBusy || hasConflict}
                onPress={assistant.confirm}
                style={layout.flex}
              />
              <Button
                variant="outline"
                label="Discard"
                disabled={isBusy}
                onPress={assistant.discard}
              />
            </View>
          </View>
        ) : null}

        {error ? <Message tone="error">{error}</Message> : null}
      </Screen>

      {editing ? (
        <DraftEditor
          draft={editing}
          onClose={() => setEditing(null)}
          onSave={(draft) => {
            setEditing(null);
            assistant.updateDraft(draft);
          }}
        />
      ) : null}
    </KeyboardAvoidingView>
  );
}

const styles = StyleSheet.create({
  dimmed: { opacity: 0.5 },
  intro: { flexDirection: "row", gap: 14 },
  introIcon: {
    width: 40,
    height: 40,
    borderRadius: radii.full,
    alignItems: "center",
    justifyContent: "center",
    backgroundColor: colors.secondaryContainer,
  },
  examples: { gap: 8, alignItems: "flex-start" },
  example: {
    minHeight: 40,
    justifyContent: "center",
    paddingHorizontal: 16,
    paddingVertical: 10,
    borderRadius: radii.full,
    backgroundColor: colors.tealTint,
    borderWidth: 1,
    borderColor: colors.secondaryContainer,
  },
  bubble: {
    maxWidth: "85%",
    paddingHorizontal: 16,
    paddingVertical: 12,
    borderRadius: radii.xl,
  },
  userBubble: {
    alignSelf: "flex-end",
    backgroundColor: colors.primaryContainer,
    borderBottomRightRadius: radii.sm,
  },
  assistantBubble: {
    alignSelf: "flex-start",
    backgroundColor: colors.surface,
    borderBottomLeftRadius: radii.sm,
    ...shadows.card,
  },
  retry: { alignSelf: "flex-end" },
  thinking: { alignSelf: "flex-start" },
  planner: { alignSelf: "flex-start" },
  drafts: { gap: 12 },
  actions: { flexDirection: "row", gap: 10 },
  composer: { flexDirection: "row", alignItems: "flex-end", gap: 10 },
  input: { flex: 1, minHeight: 48, maxHeight: 120 },
  sendButton: {
    width: 48,
    height: 48,
    borderRadius: radii.full,
    alignItems: "center",
    justifyContent: "center",
    backgroundColor: colors.primaryContainer,
  },
  recordingDot: {
    width: 10,
    height: 10,
    borderRadius: radii.full,
    backgroundColor: colors.error,
  },
});
