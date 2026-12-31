import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query";
import { fetchEvents, fetchTransportEvent } from "../api/events";
import { fetchPreferences } from "../api/preferences";
import { fetchTasks, updateTask } from "../api/tasks";
import { ScheduledEvent, Task } from "../types";

export function useEvents() {
  return useQuery({ queryKey: ["events"], queryFn: fetchEvents });
}

export function useTasks() {
  return useQuery({ queryKey: ["tasks"], queryFn: () => fetchTasks() });
}

export function usePreferences() {
  return useQuery({ queryKey: ["preferences"], queryFn: fetchPreferences });
}

/** The route of a trip. Under "events", so it is refreshed along with them. */
export function useTransportEvent(id: number) {
  return useQuery({
    queryKey: ["events", "transport", id],
    queryFn: () => fetchTransportEvent(id),
  });
}

export function useRefresh() {
  const queryClient = useQueryClient();
  return () =>
    Promise.all([
      queryClient.invalidateQueries({ queryKey: ["events"] }),
      queryClient.invalidateQueries({ queryKey: ["tasks"] }),
    ]);
}

export function useToggleDone() {
  return useMutation({
    mutationFn: (vars: { taskId: number; done: boolean }) =>
      updateTask(vars.taskId, { status: vars.done ? "done" : "scheduled" }),
    onSuccess: useRefresh(),
  });
}

/** The trips Metis planned around an event. */
export function tripsOf(events: ScheduledEvent[] | undefined, eventId: number | undefined) {
  const trips = (events ?? []).filter(
    (item) => eventId !== undefined && item.trip?.session_id === eventId,
  );
  return {
    there: trips.find((item) => item.trip?.direction === "there"),
    back: trips.find((item) => item.trip?.direction === "back"),
  };
}

export interface AgendaItem {
  event: ScheduledEvent;
  /** Commitments and trips have none, so they can't be marked done. */
  task: Task | undefined;
  done: boolean;
}

export function toAgenda(
  events: ScheduledEvent[] | undefined,
  tasks: Task[] | undefined,
): AgendaItem[] {
  const byId = new Map((tasks ?? []).map((task) => [task.id, task]));
  return [...(events ?? [])]
    .sort((a, b) => a.start_time.localeCompare(b.start_time))
    .map((event) => {
      const task = event.task_id === null ? undefined : byId.get(event.task_id);
      return { event, task, done: task?.status === "done" };
    });
}
