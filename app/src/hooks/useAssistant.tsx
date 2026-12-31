import { createContext, ReactNode, useContext, useState } from "react";
import { useMutation } from "@tanstack/react-query";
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
import { toLocalIso } from "../utils/time";
import { useRefresh } from "./useMetisData";

/** What the user sent: typed text or the location of a recording. */
export interface Prompt {
  text: string;
  audioUri?: string;
}

const HISTORY_TURNS = 10;

function useAssistantState() {
  const refresh = useRefresh();
  const [messages, setMessages] = useState<ChatTurn[]>([]);
  /** Turns before this led to drafts that were since saved or discarded. The
   *  model doesn't get them, because it may propose those tasks again. */
  const [settledTurns, setSettledTurns] = useState(0);
  const [drafts, setDrafts] = useState<PlannedDraft[]>([]);
  const [error, setError] = useState<string | null>(null);
  /** Start of the first task just saved, or now if none got a time. */
  const [savedDate, setSavedDate] = useState<string | null>(null);

  const say = (...turns: ChatTurn[]) =>
    setMessages((current) => [...current, ...turns]);

  /** Ends the current plan with a closing message. */
  const settle = (text: string) => {
    say({ role: "assistant", text });
    setSettledTurns(messages.length + 1);
    setDrafts([]);
  };

  const plan = useMutation({
    mutationFn: (prompt: Prompt) =>
      planTasks({
        message: prompt.text,
        audioUri: prompt.audioUri,
        history: messages.slice(settledTurns).slice(-HISTORY_TURNS),
        drafts,
      }),
    onMutate: () => {
      setError(null);
      setSavedDate(null);
    },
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
      refresh();
      const parts = [];
      if (events.length) parts.push(`Added ${events.length} to your calendar.`);
      if (pending.length) {
        parts.push(`Saved ${pending.length} as unscheduled.`);
      }
      settle(parts.join(" "));
      const starts = events.map((event) => event.start_time).sort();
      setSavedDate(starts[0] ?? toLocalIso(new Date()));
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
    savedDate,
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
      setError(null);
      settle("Okay, I've discarded those drafts.");
    },
  };
}

const AssistantContext = createContext<ReturnType<typeof useAssistantState> | null>(null);

/**
 * Holds the conversation and drafts above the navigator, so leaving the chat
 * doesn't lose a plan the user hasn't confirmed yet.
 */
export function AssistantProvider({ children }: { children: ReactNode }) {
  return (
    <AssistantContext.Provider value={useAssistantState()}>
      {children}
    </AssistantContext.Provider>
  );
}

export function useAssistant() {
  const assistant = useContext(AssistantContext);
  if (!assistant) throw new Error("useAssistant needs an AssistantProvider");
  return assistant;
}
