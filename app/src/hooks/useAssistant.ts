import { useState } from "react";
import { useMutation, useQueryClient } from "@tanstack/react-query";
import axios from "axios";
import {
  ChatTurn,
  confirmDrafts,
  Draft,
  PlannedDraft,
  planTasks,
  previewDrafts,
} from "../api/assistant";
import { errorMessage } from "../api/errors";

/** What the user sent: typed text or the location of a recording. */
export interface Prompt {
  text: string;
  audioUri?: string;
}

const HISTORY_TURNS = 10;

/**
 * Conversation and drafts for the assistant. Kept apart from the screen so
 * closing it doesn't lose a plan the user hasn't confirmed yet.
 */
export function useAssistant() {
  const queryClient = useQueryClient();
  const [messages, setMessages] = useState<ChatTurn[]>([]);
  const [drafts, setDrafts] = useState<PlannedDraft[]>([]);
  const [error, setError] = useState<string | null>(null);

  const say = (...turns: ChatTurn[]) =>
    setMessages((current) => [...current, ...turns]);

  const plan = useMutation({
    mutationFn: (prompt: Prompt) =>
      planTasks({
        message: prompt.text,
        audioUri: prompt.audioUri,
        history: messages.slice(-HISTORY_TURNS),
        drafts,
      }),
    onMutate: () => setError(null),
    onSuccess: (result, prompt) => {
      const reply = [result.reply, result.question].filter(Boolean).join("\n\n");
      say(
        { role: "user", text: result.transcript ?? prompt.text },
        { role: "assistant", text: reply },
      );
      setDrafts(result.drafts);
    },
    onError: (failure) => setError(errorMessage(failure)),
  });

  const preview = useMutation({
    mutationFn: (next: Draft[]) => previewDrafts(next),
    onMutate: () => setError(null),
    onSuccess: setDrafts,
    onError: (failure) => setError(errorMessage(failure)),
  });

  const confirm = useMutation({
    mutationFn: () => confirmDrafts(drafts),
    onMutate: () => setError(null),
    onSuccess: ({ events, pending_tasks: pending }) => {
      queryClient.invalidateQueries({ queryKey: ["events"] });
      queryClient.invalidateQueries({ queryKey: ["tasks"] });
      const parts = [];
      if (events.length) parts.push(`Added ${events.length} to your calendar.`);
      if (pending.length) {
        parts.push(`Saved ${pending.length} as pending, without a time.`);
      }
      say({ role: "assistant", text: parts.join(" ") });
      setDrafts([]);
    },
    onError: async (failure) => {
      const reason = errorMessage(failure);
      // 409: the calendar or the clock moved on since these times were shown.
      if (axios.isAxiosError(failure) && failure.response?.status === 409) {
        try {
          setDrafts(await previewDrafts(drafts));
          setError(`${reason} I've updated the plan, please check it again.`);
          return;
        } catch {
          // Fall through to the original reason.
        }
      }
      setError(reason);
    },
  });

  const replan = (next: Draft[]) => {
    if (next.length) preview.mutate(next);
    else setDrafts([]);
  };

  return {
    messages,
    drafts,
    error,
    setError,
    isThinking: plan.isPending,
    isConfirming: confirm.isPending,
    isBusy: plan.isPending || preview.isPending || confirm.isPending,
    /** The message being answered, or the one that failed and can be retried. */
    pendingPrompt: plan.isPending || plan.isError ? plan.variables : undefined,
    send: plan.mutate,
    retry: plan.isError ? () => plan.mutate(plan.variables) : undefined,
    updateDraft: (draft: Draft) =>
      replan(drafts.map((item) => (item.id === draft.id ? draft : item))),
    removeDraft: (id: string) => replan(drafts.filter((item) => item.id !== id)),
    confirm: () => confirm.mutate(),
    discard: () => {
      setDrafts([]);
      setError(null);
      say({ role: "assistant", text: "Okay, I've discarded those drafts." });
    },
  };
}

export type Assistant = ReturnType<typeof useAssistant>;
