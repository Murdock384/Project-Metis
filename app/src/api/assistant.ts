import { Platform } from "react-native";
import { apiClient } from "./client";
import { ScheduledEvent, Task } from "../types";

export type PreferredTime = "morning" | "afternoon" | "evening";

/** A proposed task. Nothing is saved until it is confirmed. */
export interface Draft {
  id: string;
  title: string;
  estimated_minutes: number;
  urgency: number;
  difficulty: number;
  category: string | null;
  /** Set only for an exact time; otherwise the scheduler picks one. */
  fixed_start: string | null;
  earliest_start: string | null;
  deadline: string | null;
  preferred_time: PreferredTime | null;
  /** Fields the assistant estimated rather than heard. */
  guessed: string[];
}

export interface PlannedDraft extends Draft {
  start_time: string | null;
  end_time: string | null;
  status: "placed" | "conflict" | "unplaced";
  note: string | null;
}

export interface ChatTurn {
  role: "user" | "assistant";
  text: string;
}

export interface PlanInput {
  message: string;
  history: ChatTurn[];
  drafts: Draft[];
  audioUri?: string;
}

export interface PlanResult {
  transcript: string | null;
  reply: string;
  question: string | null;
  drafts: PlannedDraft[];
}

export interface ConfirmResult {
  events: ScheduledEvent[];
  pending_tasks: Task[];
}

async function appendRecording(form: FormData, uri: string) {
  if (Platform.OS === "web") {
    const blob = await (await fetch(uri)).blob();
    form.append("audio", blob, "recording");
    return;
  }
  // React Native's FormData streams a file from this shape, which the DOM
  // typings don't know about.
  const file = { uri, name: "recording.m4a", type: "audio/m4a" };
  form.append("audio", file as unknown as Blob);
}

export async function planTasks(input: PlanInput): Promise<PlanResult> {
  const { audioUri, ...payload } = input;
  const form = new FormData();
  form.append("payload", JSON.stringify(payload));
  if (audioUri) await appendRecording(form, audioUri);
  const { data } = await apiClient.post<PlanResult>("/assistant/plan", form, {
    headers: { "Content-Type": "multipart/form-data" },
  });
  return data;
}

export async function previewDrafts(drafts: Draft[]): Promise<PlannedDraft[]> {
  const { data } = await apiClient.post<{ drafts: PlannedDraft[] }>(
    "/assistant/preview",
    { drafts },
  );
  return data.drafts;
}

export async function confirmDrafts(
  drafts: PlannedDraft[],
): Promise<ConfirmResult> {
  const { data } = await apiClient.post<ConfirmResult>("/assistant/confirm", {
    drafts,
  });
  return data;
}
