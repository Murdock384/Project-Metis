/** Addresses are looked up by Google when a route is needed. */
export interface Location {
  label?: string | null;
  address?: string | null;
  place_id?: string | null;
}

export type TaskStatus = "pending" | "scheduled" | "done";

export interface Task {
  id: number;
  user_id: number;
  title: string;
  difficulty: number;
  urgency: number;
  estimated_minutes: number;
  category: string | null;
  deadline: string | null;
  earliest_start: string | null;
  preferred_time: "morning" | "afternoon" | "evening" | null;
  location: Location | null;
  completed_minutes: number;
  remaining_minutes: number;
  status: TaskStatus;
  created_at: string;
}

export interface TaskCreatePayload {
  title: string;
  difficulty: number;
  urgency: number;
  estimated_minutes: number;
  category?: string | null;
  location?: Location | null;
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
  home_location: Location | null;
}

export type UserPreferenceUpdate = Partial<
  Omit<UserPreference, "id" | "user_id">
>;

export interface ScheduledEvent {
  id: number;
  // Commitments and trips have no task.
  task_id: number | null;
  task_title: string | null;
  title: string;
  event_type: "task" | "commitment" | "transport";
  category: string | null;
  location: Location | null;
  start_time: string;
  end_time: string;
  source: "scheduler" | "manual" | "transport";
  /** Metis never moves a pinned event. */
  pinned: boolean;
  status:
    | "planned"
    | "in_progress"
    | "needs_check_in"
    | "completed"
    | "partial"
    | "missed";
  calendar_event_id: string | null;
  /** Only for trips. `session_id` is the event the trip was planned around. */
  trip: {
    session_id: number | null;
    direction: "there" | "back" | null;
    status: TripStatus;
  } | null;
}

/** "estimated" is reserved time without a real route yet. "too_tight" means the
 *  real route takes longer than the reserved time. */
export type TripStatus = "planned" | "stale" | "estimated" | "too_tight";

export interface RouteStep {
  step_type: "walk" | "transit" | "drive" | "bicycle" | "wait";
  instruction: string;
  start_name: string | null;
  end_name: string | null;
  start_time: string | null;
  end_time: string | null;
  duration_minutes: number;
}

export interface TransportEvent {
  status: TripStatus;
  route_plan: {
    summary: string;
    steps: RouteStep[];
    navigation_url: string | null;
  };
}

/** With `task_id` a session of that task, with `title` a commitment of its own. */
export interface EventCreatePayload {
  task_id?: number;
  title?: string;
  category?: string;
  location?: Location;
  start_time: string;
  end_time: string;
}

export interface EventUpdatePayload {
  start_time?: string;
  end_time?: string;
}

export type ProposalOptionId =
  | "longer_days"
  | "protect_important"
  | "fit_most"
  | "normal_hours"
  | "later_today"
  | "small_start"
  | "postpone";

export interface TimeSpan {
  start: string;
  end: string;
}

export interface ProposedTrip extends TimeSpan {
  direction: "there" | "back";
  source: string;
}

export interface ProposedChange {
  type: "added" | "moved" | "resized" | "removed";
  event_id: number | null;
  task_id: number | null;
  title: string;
  before: TimeSpan | null;
  after: TimeSpan | null;
  trips: ProposedTrip[];
}

export interface ProposedDeadline {
  task_id: number;
  title: string;
  status: "on_track" | "tight" | "wont_fit";
  deadline: string;
  missing_minutes: number;
  spare_minutes: number | null;
}

export interface ProposedLeftover {
  task_id: number;
  title: string;
  minutes: number;
  reason:
    | "deadline_passed"
    | "needs_splitting"
    | "no_room_before_deadline"
    | "no_room_in_horizon";
}

export interface ProposalOption {
  id: ProposalOptionId;
  recommended: boolean;
  changes: ProposedChange[];
  deadlines: ProposedDeadline[];
  unscheduled: ProposedLeftover[];
  longer_days: { extra_minutes_per_day: number; until: string } | null;
  comfort_percent: number;
}

/** A suggested plan. Nothing changes until one of its options is approved. */
export interface Proposal {
  id: number;
  status: "pending" | "approved" | "rejected" | "expired";
  trigger: string;
  created_at: string;
  approved_option_id: ProposalOptionId | null;
  options: ProposalOption[];
}
