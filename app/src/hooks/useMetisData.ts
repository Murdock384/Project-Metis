import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query";
import { fetchEvents } from "../api/events";
import { fetchTasks, runScheduler, updateTask } from "../api/tasks";
import { ScheduledEvent, Task } from "../types";

export function useEvents() {
  return useQuery({ queryKey: ["events"], queryFn: fetchEvents });
}

export function useTasks() {
  return useQuery({ queryKey: ["tasks"], queryFn: () => fetchTasks() });
}

export function useRefresh() {
  const queryClient = useQueryClient();
  return () =>
    Promise.all([
      queryClient.invalidateQueries({ queryKey: ["events"] }),
      queryClient.invalidateQueries({ queryKey: ["tasks"] }),
    ]);
}

export function useOptimize() {
  return useMutation({ mutationFn: runScheduler, onSuccess: useRefresh() });
}

export function useToggleDone() {
  return useMutation({
    mutationFn: (vars: { taskId: number; done: boolean }) =>
      updateTask(vars.taskId, { status: vars.done ? "done" : "scheduled" }),
    onSuccess: useRefresh(),
  });
}

export interface AgendaItem {
  event: ScheduledEvent;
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
      const task = byId.get(event.task_id);
      return { event, task, done: task?.status === "done" };
    });
}
