import { NativeStackScreenProps } from "@react-navigation/native-stack";
import { useMutation } from "@tanstack/react-query";
import dayjs from "dayjs";
import { useState } from "react";
import { Pressable, StyleSheet, View } from "react-native";
import { errorMessage } from "../api/errors";
import { deleteEvent, updateEvent } from "../api/events";
import { deleteTask } from "../api/tasks";
import { TripRoute } from "../components/TripRoute";
import {
  AppText,
  Badge,
  Button,
  Card,
  Icon,
  IconButton,
  layout,
  Message,
  Screen,
} from "../components/ui";
import { tripsOf, useEvents, useRefresh, useTasks, useToggleDone } from "../hooks/useMetisData";
import { RootStackParamList } from "../navigation/types";
import { colors, radii } from "../theme";
import { eventStyle } from "../theme/categories";
import { formatDay, formatDuration, formatRange, minutesBetween, toLocalIso } from "../utils/time";

type Props = NativeStackScreenProps<RootStackParamList, "TaskDetails">;

export function TaskDetailsScreen({ navigation, route }: Props) {
  const events = useEvents();
  const tasks = useTasks();
  const refresh = useRefresh();
  const toggleDone = useToggleDone();
  const [adjusting, setAdjusting] = useState(false);
  const [confirmingDelete, setConfirmingDelete] = useState(false);

  const event = events.data?.find((item) => item.id === route.params.eventId);
  // Commitments and trips have no task.
  const task = tasks.data?.find((item) => item.id === event?.task_id);

  const adjust = useMutation({
    mutationFn: (vars: { id: number; start: dayjs.Dayjs; end: dayjs.Dayjs }) =>
      updateEvent(vars.id, {
        start_time: toLocalIso(vars.start),
        end_time: toLocalIso(vars.end),
      }),
    onSuccess: refresh,
  });
  // Deleting the event (not the task) returns the task to the pending list.
  const unschedule = useMutation({
    mutationFn: deleteEvent,
    onSuccess: async () => {
      navigation.goBack();
      await refresh();
    },
  });
  const remove = useMutation({
    mutationFn: deleteTask,
    onSuccess: async () => {
      navigation.goBack();
      await refresh();
    },
  });

  const back = <IconButton icon="arrow-back" label="Back" onPress={navigation.goBack} />;

  if (!event) {
    return (
      <Screen title="Task details" left={back}>
        <Message tone={events.error ? "error" : "info"}>
          {events.error
            ? errorMessage(events.error)
            : events.isLoading
              ? "Loading..."
              : "This item is no longer on your calendar."}
        </Message>
      </Screen>
    );
  }

  const start = dayjs(event.start_time);
  const end = dayjs(event.end_time);
  const minutes = minutesBetween(event.start_time, event.end_time);
  const category = eventStyle(event);
  const trips = tripsOf(events.data, event.id);
  const isTrip = event.event_type === "transport";
  const kind = event.task_id === null ? "appointment" : "task";
  const done = task?.status === "done";
  const busy = adjust.isPending || unschedule.isPending || remove.isPending || toggleDone.isPending;
  const error = adjust.error ?? unschedule.error ?? remove.error ?? toggleDone.error;

  const shift = (amount: number) =>
    adjust.mutate({
      id: event.id,
      start: start.add(amount, "minute"),
      end: end.add(amount, "minute"),
    });
  const resize = (amount: number) =>
    adjust.mutate({ id: event.id, start, end: end.add(amount, "minute") });

  return (
    <Screen
      title={isTrip ? "Trip" : event.task_id === null ? "Appointment" : "Task details"}
      left={back}
      right={
        task ? (
          <Button
            compact
            variant="outline"
            icon="edit"
            label="Edit"
            onPress={() => navigation.navigate("AddTask", { taskId: task.id, eventId: event.id })}
          />
        ) : undefined
      }
      footer={
        isTrip ? undefined : (
          <>
            {task ? (
              <Button
                label={done ? "Mark as not done" : "Mark done"}
                icon={done ? "undo" : "check-circle-outline"}
                loading={toggleDone.isPending}
                disabled={busy}
                onPress={() => toggleDone.mutate({ taskId: task.id, done: !done })}
              />
            ) : null}
            <View style={styles.footerRow}>
              <Button
                compact
                variant="tonal"
                icon="update"
                label={adjusting ? "Hide times" : "Reschedule"}
                onPress={() => setAdjusting(!adjusting)}
                style={layout.flex}
              />
              {task ? (
                <Button
                  compact
                  variant="ghost"
                  icon="redo"
                  label="Unschedule"
                  disabled={busy || done}
                  onPress={() => unschedule.mutate(event.id)}
                  style={layout.flex}
                />
              ) : null}
            </View>
          </>
        )
      }
    >
      {error ? <Message tone="error">{errorMessage(error)}</Message> : null}

      <View style={layout.wrap}>
        {event.category ? (
          <Badge label={event.category.toUpperCase()} background={category.tint} />
        ) : null}
        <Badge label={event.pinned ? "FIXED" : "FLEXIBLE"} />
        {done ? <Badge label="DONE" background={colors.tertiaryFixed} /> : null}
      </View>
      <AppText variant="h1">{event.title}</AppText>

      <Card style={layout.row}>
        <View style={styles.circle}>
          <Icon name="schedule" />
        </View>
        <View style={layout.flex}>
          <AppText variant="h3">{formatRange(event.start_time, event.end_time)}</AppText>
          <AppText variant="caption" color={colors.textMuted}>
            {formatDay(event.start_time)} · {formatDuration(minutes)}
          </AppText>
        </View>
      </Card>

      {adjusting ? (
        <Card style={styles.stack}>
          <AppText variant="caption" color={colors.textMuted}>
            Move
          </AppText>
          <View style={styles.footerRow}>
            <Button
              compact
              variant="outline"
              label="-15 min"
              disabled={busy}
              onPress={() => shift(-15)}
              style={layout.flex}
            />
            <Button
              compact
              variant="outline"
              label="+15 min"
              disabled={busy}
              onPress={() => shift(15)}
              style={layout.flex}
            />
            <Button
              compact
              variant="outline"
              label="+1 day"
              disabled={busy}
              onPress={() => shift(1440)}
              style={layout.flex}
            />
          </View>
          <AppText variant="caption" color={colors.textMuted}>
            Length
          </AppText>
          <View style={styles.footerRow}>
            <Button
              compact
              variant="outline"
              label="-15 min"
              disabled={busy || minutes <= 15}
              onPress={() => resize(-15)}
              style={layout.flex}
            />
            <Button
              compact
              variant="outline"
              label="+15 min"
              disabled={busy}
              onPress={() => resize(15)}
              style={layout.flex}
            />
          </View>
        </Card>
      ) : null}

      {task ? (
        <Card style={styles.metrics}>
          {[
            { label: "Difficulty", value: `${task.difficulty}/5` },
            { label: "Urgency", value: `${task.urgency}/5` },
            { label: "Estimate", value: formatDuration(task.estimated_minutes) },
          ].map((metric) => (
            <View key={metric.label} style={styles.metric}>
              <AppText variant="caption" color={colors.textMuted}>
                {metric.label}
              </AppText>
              <AppText variant="bodyStrong">{metric.value}</AppText>
            </View>
          ))}
        </Card>
      ) : null}

      {isTrip ? (
        <TripRoute eventId={event.id} />
      ) : (
        <>
          {trips.there || trips.back ? (
            <>
              <AppText variant="h2">Travel</AppText>
              {[trips.there, trips.back].map((trip) =>
                trip ? (
                  <Pressable
                    key={trip.id}
                    accessibilityRole="button"
                    onPress={() => navigation.push("TaskDetails", { eventId: trip.id })}
                  >
                    <Card style={styles.travel}>
                      <View style={styles.circle}>
                        <Icon name="directions-transit" color={colors.travelSlate} />
                      </View>
                      <View style={layout.flex}>
                        <AppText variant="label" color={colors.textMuted}>
                          {trip === trips.there ? "LEAVE BY" : "TRIP HOME"}
                        </AppText>
                        <AppText variant="h3">{dayjs(trip.start_time).format("HH:mm")}</AppText>
                      </View>
                      <View>
                        <AppText variant="label" color={colors.textMuted}>
                          {trip.trip?.status === "planned" ? "DURATION" : "ESTIMATE"}
                        </AppText>
                        <AppText variant="h3">
                          {formatDuration(minutesBetween(trip.start_time, trip.end_time))}
                        </AppText>
                      </View>
                    </Card>
                  </Pressable>
                ) : null,
              )}
            </>
          ) : event.location ? (
            <Message>
              {task
                ? "No trips are planned for this. Set your home address in Profile, then unschedule this task and tap Optimize."
                : "No trips are planned for this. Set your home address in Profile, then add this appointment again."}
            </Message>
          ) : null}

          {confirmingDelete ? (
            <Card style={styles.stack}>
              <AppText>Delete this {kind} and remove it from your calendar?</AppText>
              <View style={styles.footerRow}>
                <Button
                  compact
                  variant="outline"
                  label="Keep it"
                  onPress={() => setConfirmingDelete(false)}
                  style={layout.flex}
                />
                <Button
                  compact
                  variant="danger"
                  label="Delete"
                  loading={remove.isPending || unschedule.isPending}
                  disabled={busy}
                  onPress={() =>
                    event.task_id === null
                      ? unschedule.mutate(event.id)
                      : remove.mutate(event.task_id)
                  }
                  style={layout.flex}
                />
              </View>
            </Card>
          ) : (
            <Button
              compact
              variant="ghost"
              icon="delete-outline"
              label={`Delete ${kind}`}
              onPress={() => setConfirmingDelete(true)}
            />
          )}
        </>
      )}
    </Screen>
  );
}

const styles = StyleSheet.create({
  circle: {
    width: 48,
    height: 48,
    borderRadius: radii.full,
    alignItems: "center",
    justifyContent: "center",
    backgroundColor: colors.surfaceLow,
  },
  stack: { gap: 10 },
  footerRow: { flexDirection: "row", gap: 10 },
  metrics: { flexDirection: "row" },
  metric: { flex: 1, alignItems: "center", gap: 2 },
  travel: {
    flexDirection: "row",
    alignItems: "center",
    gap: 14,
    borderWidth: 1.5,
    borderStyle: "dashed",
    borderColor: colors.outlineVariant,
  },
  selfCenter: { alignSelf: "center" },
});
