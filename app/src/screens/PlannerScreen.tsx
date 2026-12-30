import { RouteProp, useNavigation, useRoute } from "@react-navigation/native";
import dayjs from "dayjs";
import { ReactNode, useEffect, useState } from "react";
import { ActivityIndicator, Pressable, StyleSheet, View } from "react-native";
import { Calendar } from "react-native-big-calendar";
import { errorMessage } from "../api/errors";
import {
  AppText,
  Badge,
  Button,
  Card,
  Icon,
  IconButton,
  layout,
  Message,
  SampleBadge,
  Screen,
  Segmented,
  Toggle,
} from "../components/ui";
import { toAgenda, useEvents, useOptimize, useTasks } from "../hooks/useMetisData";
import { TabParamList } from "../navigation/types";
import { sampleTravel } from "../sample";
import { colors, radii, shadows } from "../theme";
import { categoryStyle } from "../theme/categories";
import { formatDay, formatDuration, minutesBetween, toLocalIso } from "../utils/time";

type View_ = "day" | "week";

const CALENDAR_THEME = {
  palette: {
    primary: { main: colors.primaryContainer, contrastText: colors.onPrimary },
    nowIndicator: colors.error,
  },
};

function TimelineRow({
  time,
  color,
  children,
}: {
  time: string;
  color: string;
  children: ReactNode;
}) {
  return (
    <View style={styles.row}>
      <AppText variant="caption" color={colors.textMuted} style={styles.time}>
        {time}
      </AppText>
      <View style={styles.rail}>
        <View style={styles.railLine} />
        <View style={[styles.dot, { backgroundColor: color }]} />
      </View>
      <View style={layout.flex}>{children}</View>
    </View>
  );
}

export function PlannerScreen() {
  const navigation = useNavigation();
  const events = useEvents();
  const tasks = useTasks();
  const optimize = useOptimize();
  const [view, setView] = useState<View_>("day");
  const [day, setDay] = useState(() => dayjs().startOf("day"));
  const [showTravel, setShowTravel] = useState(true);

  const { params } = useRoute<RouteProp<TabParamList, "Planner">>();
  useEffect(() => {
    if (params?.date) setDay(dayjs(params.date).startOf("day"));
  }, [params]);

  const agenda = toAgenda(events.data, tasks.data);
  const dayItems = agenda.filter((item) => dayjs(item.event.start_time).isSame(day, "day"));
  const pending = (tasks.data ?? []).filter((task) => task.status === "pending");
  const error = events.error ?? tasks.error ?? optimize.error;
  const step = view === "day" ? 1 : 7;
  const monday = day.subtract((day.day() + 6) % 7, "day");

  const calendarEvents = agenda.map((item) => ({
    title: item.event.task_title,
    start: dayjs(item.event.start_time).toDate(),
    end: dayjs(item.event.end_time).toDate(),
    id: item.event.id,
    accent: categoryStyle(item.event.category).accent,
  }));

  const openAdd = (start: Date) =>
    navigation.navigate("AddTask", { prefill: { start: toLocalIso(start) } });

  return (
    <Screen title="Planner">
      <View style={layout.between}>
        <AppText variant="h2" style={layout.flex}>
          {view === "day" ? formatDay(day) : `Week of ${monday.format("MMM D")}`}
        </AppText>
        <Segmented<View_>
          style={styles.viewToggle}
          options={[
            { value: "day", label: "Day" },
            { value: "week", label: "Week" },
          ]}
          value={view}
          onChange={setView}
        />
      </View>
      <View style={styles.dayNav}>
        <IconButton
          icon="chevron-left"
          label={`Previous ${view}`}
          onPress={() => setDay(day.subtract(step, "day"))}
        />
        <Button
          compact
          variant="ghost"
          label="Jump to today"
          onPress={() => setDay(dayjs().startOf("day"))}
        />
        <IconButton
          icon="chevron-right"
          label={`Next ${view}`}
          onPress={() => setDay(day.add(step, "day"))}
        />
      </View>

      <Card style={styles.actions}>
        <Button
          label={pending.length ? `Optimize remaining tasks (${pending.length})` : "Optimize remaining tasks"}
          icon="auto-awesome"
          loading={optimize.isPending}
          disabled={!pending.length}
          onPress={() => optimize.mutate()}
          style={styles.actionButton}
        />
        <Button
          label="Reschedule day"
          variant="outline"
          icon="update"
          onPress={() => navigation.navigate("ReviewChanges")}
          style={styles.actionButton}
        />
      </Card>

      {error ? <Message tone="error">{errorMessage(error)}</Message> : null}
      {optimize.data ? (
        <Message>
          {`${optimize.data.scheduled_count} scheduled` +
            (optimize.data.skipped_count
              ? `, ${optimize.data.skipped_count} didn't fit in your planning window.`
              : ".")}
        </Message>
      ) : null}

      {view === "week" ? (
        <Card style={styles.week}>
          <Calendar
            events={calendarEvents}
            date={day.toDate()}
            height={560}
            mode="week"
            weekStartsOn={1}
            theme={CALENDAR_THEME}
            swipeEnabled={false}
            scrollOffsetMinutes={7 * 60}
            onPressEvent={(event) => navigation.navigate("TaskDetails", { eventId: event.id })}
            onPressCell={openAdd}
            eventCellStyle={(event) => ({ backgroundColor: event.accent })}
          />
        </Card>
      ) : (
        <>
          <Card style={layout.between}>
            <View style={layout.flex}>
              <AppText>Show travel blocks</AppText>
              <SampleBadge />
            </View>
            <Toggle label="Show travel blocks" value={showTravel} onChange={setShowTravel} />
          </Card>

          {events.isLoading ? <ActivityIndicator color={colors.primary} /> : null}
          <View>
            {showTravel ? (
              <TimelineRow time={sampleTravel.time} color={colors.travelSlate}>
                <View style={[styles.block, { borderLeftColor: colors.travelSlate }]}>
                  <View style={layout.flex}>
                    <AppText variant="bodyStrong">{sampleTravel.title}</AppText>
                    <AppText variant="caption" color={colors.textMuted}>
                      {sampleTravel.minutes} mins · {sampleTravel.mode}
                    </AppText>
                    <SampleBadge style={styles.blockBadge} />
                  </View>
                  <Icon name="directions-transit" color={colors.travelSlate} />
                </View>
              </TimelineRow>
            ) : null}

            {dayItems.map(({ event, done }) => {
              const category = categoryStyle(event.category);
              return (
                <TimelineRow
                  key={event.id}
                  time={dayjs(event.start_time).format("HH:mm")}
                  color={category.accent}
                >
                  <Pressable
                    accessibilityRole="button"
                    onPress={() => navigation.navigate("TaskDetails", { eventId: event.id })}
                    style={[styles.block, { borderLeftColor: category.accent }]}
                  >
                    <View style={layout.flex}>
                      <AppText
                        variant="bodyStrong"
                        color={done ? colors.textMuted : colors.text}
                        style={done && styles.struck}
                      >
                        {event.task_title}
                      </AppText>
                      <AppText variant="caption" color={colors.textMuted}>
                        {[
                          event.category,
                          formatDuration(minutesBetween(event.start_time, event.end_time)),
                          event.source === "manual" ? "Fixed" : "Flexible",
                        ]
                          .filter(Boolean)
                          .join(" · ")}
                      </AppText>
                    </View>
                    <Icon
                      name={done ? "check-circle-outline" : category.icon}
                      color={category.accent}
                    />
                  </Pressable>
                </TimelineRow>
              );
            })}
          </View>

          {!events.isLoading && !dayItems.length ? (
            <Card>
              <AppText color={colors.textMuted}>Nothing scheduled for this day.</AppText>
            </Card>
          ) : null}
        </>
      )}

      {pending.length ? (
        <View style={styles.pending}>
          <AppText variant="h3">Not scheduled yet</AppText>
          {pending.map((task) => {
            const category = categoryStyle(task.category);
            return (
              <Pressable
                key={task.id}
                accessibilityRole="button"
                accessibilityLabel={`Edit ${task.title}`}
                onPress={() => navigation.navigate("AddTask", { taskId: task.id })}
                style={[
                  styles.suggested,
                  { borderColor: category.accent, backgroundColor: category.tint },
                ]}
              >
                <Icon name={category.icon} color={category.accent} />
                <View style={layout.flex}>
                  <AppText variant="bodyStrong">{task.title}</AppText>
                  <AppText variant="caption" color={colors.textMuted}>
                    {formatDuration(task.estimated_minutes)} · Urgency {task.urgency}/5
                  </AppText>
                </View>
                <Badge label="PENDING" background={colors.surface} style={styles.selfCenter} />
              </Pressable>
            );
          })}
        </View>
      ) : null}
    </Screen>
  );
}

const styles = StyleSheet.create({
  viewToggle: { width: 140 },
  dayNav: {
    flexDirection: "row",
    alignItems: "center",
    justifyContent: "space-between",
    marginTop: -8,
  },
  actions: { gap: 12 },
  actionButton: { borderRadius: radii.md, minHeight: 48 },
  week: { padding: 0, overflow: "hidden" },
  row: { flexDirection: "row", gap: 10 },
  time: { width: 40, paddingTop: 16 },
  rail: { width: 12, alignItems: "center" },
  railLine: {
    position: "absolute",
    top: 0,
    bottom: 0,
    width: 2,
    backgroundColor: colors.surfaceHighest,
  },
  dot: { width: 12, height: 12, borderRadius: 6, marginTop: 19 },
  block: {
    flexDirection: "row",
    alignItems: "center",
    gap: 12,
    padding: 14,
    marginBottom: 14,
    borderRadius: radii.lg,
    borderLeftWidth: 5,
    backgroundColor: colors.surface,
    ...shadows.card,
  },
  blockBadge: { marginTop: 6 },
  struck: { textDecorationLine: "line-through" },
  pending: { gap: 10 },
  suggested: {
    flexDirection: "row",
    alignItems: "center",
    gap: 12,
    padding: 14,
    borderRadius: radii.lg,
    borderWidth: 1.5,
    borderStyle: "dashed",
  },
  selfCenter: { alignSelf: "center" },
});
