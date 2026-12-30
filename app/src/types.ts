export type TaskStatus = "pending" | "scheduled" | "done";

export interface Task {
  id: number;
  user_id: number;
  title: string;
  difficulty: number;
  urgency: number;
  estimated_minutes: number;
  category: string | null;
  status: TaskStatus;
  created_at: string;
}

export interface TaskCreatePayload {
  title: string;
  difficulty: number;
  urgency: number;
  estimated_minutes: number;
  category?: string | null;
}

export interface TaskUpdatePayload extends Partial<TaskCreatePayload> {
  status?: TaskStatus;
}

export interface UserPreference {
  id: number;
  user_id: number;
  work_start_hour: number;
  work_end_hour: number;
  horizon_days: number;
  slot_minutes: number;
  peak_focus_start_hour: number;
  peak_focus_end_hour: number;
  min_break_minutes: number;
  max_daily_task_minutes: number;
  preferred_categories: string[];
  disliked_categories: string[];
}

export type UserPreferenceUpdate = Partial<
  Omit<UserPreference, "id" | "user_id">
>;

export interface ScheduledEvent {
  id: number;
  task_id: number;
  task_title: string;
  category: string | null;
  start_time: string;
  end_time: string;
  source: "scheduler" | "manual";
  calendar_event_id: string | null;
}

export interface EventCreatePayload {
  task_id?: number;
  title?: string;
  difficulty?: number;
  urgency?: number;
  category?: string;
  start_time: string;
  end_time: string;
}

export interface EventUpdatePayload {
  start_time?: string;
  end_time?: string;
}

export interface ScheduleRunResult {
  scheduled_count: number;
  skipped_count: number;
  events: ScheduledEvent[];
}
