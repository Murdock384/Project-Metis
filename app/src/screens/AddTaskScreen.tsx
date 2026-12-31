import { NativeStackScreenProps } from "@react-navigation/native-stack";
import { useMutation } from "@tanstack/react-query";
import dayjs from "dayjs";
import { useState } from "react";
import { Pressable, ScrollView, StyleSheet, View } from "react-native";
import { errorMessage } from "../api/errors";
import { createEvent, updateEvent } from "../api/events";
import { createTask, updateTask } from "../api/tasks";
import {
  AppText,
  Button,
  Card,
  Chip,
  Field,
  Icon,
  IconButton,
  Input,
  layout,
  Message,
  Screen,
  Segmented,
  Toggle,
} from "../components/ui";
import { useEvents, usePreferences, useRefresh, useTasks } from "../hooks/useMetisData";
import { RootStackParamList } from "../navigation/types";
import { colors, radii } from "../theme";
import { CATEGORIES } from "../theme/categories";
import { ScheduledEvent, Task } from "../types";
import { formatDay, minutesBetween, parseTime, toLocalIso } from "../utils/time";

type Props = NativeStackScreenProps<RootStackParamList, "AddTask">;
type ItemType = "task" | "habit" | "activity";
type Timing = "flexible" | "fixed";
type Energy = "low" | "medium" | "high";

const RATINGS = [1, 2, 3, 4, 5].map((value) => ({ value, label: String(value) }));
const NOT_SAVED = "NOT SAVED YET";

function nextHalfHour(): dayjs.Dayjs {
  const now = dayjs().second(0).millisecond(0);
  return now.add(30 - (now.minute() % 30), "minute");
}

export function AddTaskScreen({ navigation, route }: Props) {
  const { taskId, eventId } = route.params ?? {};
  const tasks = useTasks();
  const events = useEvents();
  const task = tasks.data?.find((item) => item.id === taskId);
  const event = events.data?.find((item) => item.id === eventId);

  // The form seeds its state once, so wait for the item being edited.
  if ((taskId && !task) || (eventId && !event)) {
    const failure = tasks.error ?? events.error;
    return (
      <Screen
        title="Edit Item"
        left={<IconButton icon="close" label="Close" onPress={navigation.goBack} />}
      >
        <Message tone={failure ? "error" : "info"}>
          {failure
            ? errorMessage(failure)
            : tasks.isLoading || events.isLoading
              ? "Loading..."
              : "This item no longer exists."}
        </Message>
      </Screen>
    );
  }
  return (
    <TaskForm navigation={navigation} route={route} task={task} event={event} />
  );
}

function TaskForm({
  navigation,
  route,
  task,
  event,
}: Props & { task?: Task; event?: ScheduledEvent }) {
  const prefill = route.params?.prefill;
  const refresh = useRefresh();
  const initialStart = event
    ? dayjs(event.start_time)
    : prefill?.start
      ? dayjs(prefill.start)
      : nextHalfHour();
  const initialMinutes = event
    ? minutesBetween(event.start_time, event.end_time)
    : (task?.estimated_minutes ?? prefill?.minutes ?? 30);

  const [type, setType] = useState<ItemType>("task");
  const [title, setTitle] = useState(task?.title ?? prefill?.title ?? "");
  const [description, setDescription] = useState("");
  const [category, setCategory] = useState(task?.category ?? prefill?.category ?? "");
  const [minutes, setMinutes] = useState(String(initialMinutes));
  const [difficulty, setDifficulty] = useState(task?.difficulty ?? 3);
  const [urgency, setUrgency] = useState(task?.urgency ?? 3);
  const [energy, setEnergy] = useState<Energy>("medium");
  const [repeat, setRepeat] = useState(3);
  const savedPlace = task?.location?.address ?? task?.location?.label ?? "";
  const [needsTravel, setNeedsTravel] = useState(!!task?.location);
  const [place, setPlace] = useState(savedPlace);
  const preferences = usePreferences();
  const [timing, setTiming] = useState<Timing>(event || prefill?.start ? "fixed" : "flexible");
  const [date, setDate] = useState(initialStart.startOf("day"));
  const [time, setTime] = useState(initialStart.format("HH:mm"));
  const [formError, setFormError] = useState<string | null>(null);

  // Keep custom categories typed elsewhere selectable instead of dropping them.
  const categories = CATEGORIES.some((item) => item.toLowerCase() === category.toLowerCase())
    || !category
    ? [...CATEGORIES]
    : [category, ...CATEGORIES];
  const upcoming = Array.from({ length: 7 }, (_, index) => dayjs().startOf("day").add(index, "day"));
  const days = upcoming.some((item) => item.isSame(date, "day")) ? upcoming : [date, ...upcoming];

  const save = useMutation({
    mutationFn: async (values: { minutes: number; start: dayjs.Dayjs | null }) => {
      const fields = {
        title: title.trim(),
        difficulty,
        urgency,
        category: category || null,
        estimated_minutes: values.minutes,
      };
      const address = needsTravel ? place.trim() : "";
      const location =
        address === savedPlace ? {} : { location: address ? { address } : null };
      const range = values.start && {
        start_time: toLocalIso(values.start),
        end_time: toLocalIso(values.start.add(values.minutes, "minute")),
      };

      if (!task) {
        if (range) {
          await createEvent({
            title: fields.title,
            category: category || undefined,
            ...range,
          });
        } else {
          await createTask({ ...fields, ...location });
        }
        return;
      }

      await updateTask(task.id, { ...fields, ...location });
      if (range && event) {
        const moved =
          !dayjs(event.start_time).isSame(range.start_time) ||
          !dayjs(event.end_time).isSame(range.end_time);
        if (moved) await updateEvent(event.id, range);
      } else if (range) {
        await createEvent({ task_id: task.id, ...range });
      }
    },
    onSuccess: async () => {
      await refresh();
      if (task) navigation.goBack();
      else navigation.popTo("Tabs", { screen: "Planner" });
    },
  });

  // Trips are planned around tasks, not around appointments.
  const canTravel = !!task || timing === "flexible";
  const submit = () => {
    const parsedMinutes = Number(minutes);
    const parsedTime = parseTime(time);
    if (!title.trim()) return setFormError("Give this a title first.");
    if (!Number.isInteger(parsedMinutes) || parsedMinutes < 1 || parsedMinutes > 1440) {
      return setFormError("Estimated time must be between 1 and 1440 minutes.");
    }
    if (timing === "fixed" && !parsedTime) {
      return setFormError("Enter the start time as HH:MM, for example 14:30.");
    }
    if (canTravel && needsTravel && !place.trim()) {
      return setFormError("Enter where this takes place, or turn off Needs travel.");
    }
    setFormError(null);
    save.mutate({
      minutes: parsedMinutes,
      start:
        timing === "fixed" && parsedTime
          ? date.hour(parsedTime.hour).minute(parsedTime.minute)
          : null,
    });
  };

  const error = formError ?? (save.error ? errorMessage(save.error) : null);

  return (
    <Screen
      title={task ? "Edit Item" : "Add New Item"}
      left={<IconButton icon="close" label="Close" onPress={navigation.goBack} />}
      right={
        <Button compact variant="ghost" label="Save" onPress={submit} disabled={save.isPending} />
      }
      footer={
        <>
          {error ? <Message tone="error">{error}</Message> : null}
          <Button
            label={task ? "Save changes" : "Add to routine"}
            icon={task ? "check" : "add"}
            loading={save.isPending}
            onPress={submit}
          />
        </>
      }
    >
      {!task && !prefill ? (
        <Pressable accessibilityRole="button" onPress={() => navigation.replace("Assistant")}>
          <Card style={styles.assistant}>
            <Icon name="auto-awesome" size={22} />
            <View style={layout.flex}>
              <AppText variant="bodyStrong">Tell Metis instead</AppText>
              <AppText variant="caption" color={colors.textMuted}>
                Type or say everything you need to do at once.
              </AppText>
            </View>
            <Icon name="chevron-right" color={colors.textMuted} />
          </Card>
        </Pressable>
      ) : null}

      {!task ? (
        <Field label="Type" note={type === "task" ? undefined : NOT_SAVED}>
          <Segmented<ItemType>
            options={[
              { value: "task", label: "Task" },
              { value: "habit", label: "Habit" },
              { value: "activity", label: "Activity" },
            ]}
            value={type}
            onChange={setType}
          />
          {type !== "task" ? (
            <AppText variant="caption" color={colors.textMuted}>
              Metis saves this as a one-off task for now.
            </AppText>
          ) : null}
        </Field>
      ) : null}

      {type === "habit" ? (
        <Field label="Times per week" note={NOT_SAVED}>
          <Segmented
            options={[1, 2, 3, 4, 5, 6, 7].map((value) => ({ value, label: String(value) }))}
            value={repeat}
            onChange={setRepeat}
          />
        </Field>
      ) : null}

      <Field label="Title">
        <Input
          accessibilityLabel="Title"
          value={title}
          onChangeText={setTitle}
          placeholder="e.g. Write thesis intro"
          maxLength={200}
        />
      </Field>

      <Field label="Description" note={NOT_SAVED}>
        <Input
          accessibilityLabel="Description"
          value={description}
          onChangeText={setDescription}
          placeholder="Add details..."
          multiline
        />
      </Field>

      <Field label="Category">
        <ScrollView
          horizontal
          showsHorizontalScrollIndicator={false}
          contentContainerStyle={styles.chips}
        >
          {categories.map((item) => {
            const selected = item.toLowerCase() === category.toLowerCase();
            return (
              <Chip
                key={item}
                label={item}
                selected={selected}
                onPress={() => setCategory(selected ? "" : item)}
              />
            );
          })}
        </ScrollView>
      </Field>

      <Field label="Estimated time (minutes)">
        <Input
          accessibilityLabel="Estimated time in minutes"
          value={minutes}
          onChangeText={setMinutes}
          keyboardType="number-pad"
        />
      </Field>

      <View style={styles.pair}>
        <View style={layout.flex}>
          <Field label="Difficulty">
            <Segmented options={RATINGS} value={difficulty} onChange={setDifficulty} />
          </Field>
        </View>
        <View style={layout.flex}>
          <Field label="Urgency">
            <Segmented options={RATINGS} value={urgency} onChange={setUrgency} />
          </Field>
        </View>
      </View>

      <Field label="Timing">
        {event ? null : (
          <Segmented<Timing>
            options={[
              { value: "flexible", label: "Let Metis choose" },
              { value: "fixed", label: "Fixed time" },
            ]}
            value={timing}
            onChange={setTiming}
          />
        )}
        {timing === "fixed" ? (
          <>
            <ScrollView
              horizontal
              showsHorizontalScrollIndicator={false}
              contentContainerStyle={styles.chips}
            >
              {days.map((item) => (
                <Chip
                  key={item.valueOf()}
                  label={formatDay(item)}
                  selected={item.isSame(date, "day")}
                  onPress={() => setDate(item)}
                />
              ))}
            </ScrollView>
            <Input
              accessibilityLabel="Start time"
              value={time}
              onChangeText={setTime}
              placeholder="14:30"
              maxLength={5}
            />
            {!task ? (
              <AppText variant="caption" color={colors.textMuted}>
                Saved as an appointment. Metis plans around it and never moves it. Difficulty and
                urgency only count for tasks Metis plans.
              </AppText>
            ) : null}
          </>
        ) : (
          <AppText variant="caption" color={colors.textMuted}>
            Goes to your unscheduled list. Use Optimize in Planner to place it.
          </AppText>
        )}
      </Field>

      <Field label="Energy required" note={NOT_SAVED}>
        <Segmented<Energy>
          options={[
            { value: "low", label: "Low" },
            { value: "medium", label: "Medium" },
            { value: "high", label: "High" },
          ]}
          value={energy}
          onChange={setEnergy}
        />
      </Field>

      <Card style={styles.travel}>
        <View style={layout.row}>
          <View style={styles.travelIcon}>
            <Icon name="directions-bus" size={20} />
          </View>
          <View style={layout.flex}>
            <AppText variant="bodyStrong">Needs travel</AppText>
            <AppText variant="caption" color={colors.textMuted}>
              {canTravel
                ? "Metis plans a trip there and home by public transport."
                : "Only for tasks where Metis chooses the time."}
            </AppText>
          </View>
          {canTravel ? (
            <Toggle label="Needs travel" value={needsTravel} onChange={setNeedsTravel} />
          ) : null}
        </View>
        {canTravel && needsTravel ? (
          <>
            <Input
              accessibilityLabel="Address"
              value={place}
              onChangeText={setPlace}
              placeholder="e.g. Legnicka 58, Wroclaw"
              maxLength={500}
            />
            {preferences.data && !preferences.data.home_location ? (
              <Message>
                Add your home address in Profile first. Without it, Metis keeps time free but can't
                plan the trips.
              </Message>
            ) : null}
            {event ? (
              <AppText variant="caption" color={colors.textMuted}>
                A new address counts the next time this task is planned. Unschedule it and tap
                Optimize to plan the trips again.
              </AppText>
            ) : null}
          </>
        ) : null}
      </Card>
    </Screen>
  );
}

const styles = StyleSheet.create({
  assistant: {
    flexDirection: "row",
    alignItems: "center",
    gap: 14,
    backgroundColor: colors.tealTint,
    borderWidth: 1,
    borderColor: colors.secondaryContainer,
  },
  chips: { gap: 8, paddingRight: 8 },
  pair: { flexDirection: "row", gap: 12 },
  travel: { gap: 14 },
  travelIcon: {
    width: 40,
    height: 40,
    borderRadius: radii.full,
    alignItems: "center",
    justifyContent: "center",
    backgroundColor: colors.surfaceContainer,
  },
});
