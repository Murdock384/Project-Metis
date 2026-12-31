import { useNavigation } from "@react-navigation/native";
import dayjs from "dayjs";
import { useState } from "react";
import { ActivityIndicator, Pressable, StyleSheet, View } from "react-native";
import { errorMessage } from "../api/errors";
import {
  AppText,
  Button,
  Card,
  Icon,
  IconButton,
  layout,
  Message,
  ProgressBar,
  SampleBadge,
  Screen,
} from "../components/ui";
import { AgendaItem, toAgenda, tripsOf, useEvents, useTasks, useToggleDone } from "../hooks/useMetisData";
import { sampleBalance, sampleRecommendations, sampleStreak } from "../sample";
import { colors, fonts, radii, shadows } from "../theme";
import { eventStyle, IconName } from "../theme/categories";
import { formatRange, greeting } from "../utils/time";

const MOODS: { icon: IconName; label: string }[] = [
  { icon: "sentiment-satisfied", label: "Check in now" },
  { icon: "sentiment-very-satisfied", label: "High energy" },
  { icon: "sentiment-neutral", label: "Steady" },
  { icon: "sentiment-dissatisfied", label: "Low energy" },
];

function startsIn(item: AgendaItem): string {
  const minutes = dayjs(item.event.start_time).diff(dayjs(), "minute");
  if (minutes <= 0) return "NOW";
  if (minutes < 60) return `IN ${minutes} MIN`;
  if (minutes < 24 * 60) return `IN ${Math.round(minutes / 60)} H`;
  return dayjs(item.event.start_time).format("ddd").toUpperCase();
}

export function TodayScreen() {
  const navigation = useNavigation();
  const events = useEvents();
  const tasks = useTasks();
  const toggleDone = useToggleDone();
  const [mood, setMood] = useState(0);

  const agenda = toAgenda(events.data, tasks.data);
  const now = dayjs();
  const today = agenda.filter((item) => dayjs(item.event.start_time).isSame(now, "day"));
  // A trip is shown as the time to leave for the event it belongs to.
  const nextUp = agenda.find(
    (item) =>
      !item.done &&
      item.event.trip?.direction !== "there" &&
      dayjs(item.event.end_time).isAfter(now),
  );
  const tripThere = tripsOf(events.data, nextUp?.event.id).there;
  const pendingCount = (tasks.data ?? []).filter((task) => task.status === "pending").length;
  const error = events.error ?? tasks.error ?? toggleDone.error;
  const recommendation = sampleRecommendations[0];

  return (
    <Screen
      title={greeting()}
      subtitle={now.format("dddd, MMM D")}
      right={
        <IconButton
          icon="auto-awesome"
          label="Open assistant"
          onPress={() => navigation.navigate("Assistant")}
        />
      }
    >
      {error ? <Message tone="error">{errorMessage(error)}</Message> : null}

      <View style={styles.statRow}>
        <Card style={styles.stat}>
          <View style={styles.statBlob} />
          <AppText variant="label" color={colors.textMuted}>
            ROUTINE BALANCE
          </AppText>
          <View style={styles.score}>
            <AppText variant="h1">{sampleBalance}</AppText>
            <AppText variant="caption" color={colors.textMuted}>
              /100
            </AppText>
          </View>
          <ProgressBar value={sampleBalance} />
          <SampleBadge />
        </Card>
        <Card style={styles.stat}>
          <AppText variant="label" color={colors.textMuted}>
            ENERGY
          </AppText>
          <Pressable
            accessibilityRole="button"
            accessibilityLabel={`Energy: ${MOODS[mood].label}. Tap to change`}
            onPress={() => setMood((mood % (MOODS.length - 1)) + 1)}
            style={styles.mood}
          >
            <View style={styles.moodCircle}>
              <Icon name={MOODS[mood].icon} size={26} color={colors.tertiary} />
            </View>
            <AppText variant="caption" color={colors.primary}>
              {MOODS[mood].label}
            </AppText>
          </Pressable>
          <SampleBadge />
        </Card>
      </View>

      <Pressable
        accessibilityRole="button"
        disabled={!nextUp}
        onPress={() => nextUp && navigation.navigate("TaskDetails", { eventId: nextUp.event.id })}
        style={styles.hero}
      >
        {nextUp ? (
          <>
            <View style={styles.heroTop}>
              <View style={layout.flex}>
                <View style={styles.inline}>
                  <Icon name="schedule" size={16} color={colors.secondaryContainer} />
                  <AppText variant="caption" color={colors.secondaryContainer}>
                    {formatRange(nextUp.event.start_time, nextUp.event.end_time)}
                  </AppText>
                </View>
                <AppText variant="h2" color={colors.onPrimary}>
                  {nextUp.event.title}
                </AppText>
                {nextUp.event.category ? (
                  <AppText variant="caption" color={colors.primaryFixedDim}>
                    {nextUp.event.category}
                  </AppText>
                ) : null}
              </View>
              <View style={styles.heroPill}>
                <AppText variant="label" color={colors.onPrimary}>
                  {startsIn(nextUp)}
                </AppText>
              </View>
            </View>
            {tripThere ? (
              <View style={styles.leaveBy}>
                <Icon name="directions-bus" size={20} color={colors.breakOrange} />
                <AppText variant="caption" color={colors.onPrimary} style={layout.flex}>
                  {tripThere.trip?.status === "planned" ? "Leave by" : "Leave by (estimate)"}
                </AppText>
                <AppText variant="bodyStrong" color={colors.onPrimary}>
                  {dayjs(tripThere.start_time).format("HH:mm")}
                </AppText>
              </View>
            ) : null}
          </>
        ) : (
          <View style={styles.heroEmpty}>
            <AppText variant="h2" color={colors.onPrimary}>
              {events.isLoading ? "Loading your day" : "Nothing coming up"}
            </AppText>
            <AppText variant="caption" color={colors.primaryFixedDim}>
              {pendingCount
                ? `${pendingCount} waiting to be scheduled in Planner.`
                : "Add something when you're ready."}
            </AppText>
          </View>
        )}
      </Pressable>

      <View style={layout.between}>
        <AppText variant="h2">Today's Plan</AppText>
        {pendingCount ? (
          <Button
            compact
            variant="ghost"
            label={`${pendingCount} unscheduled`}
            onPress={() => navigation.navigate("Tabs", { screen: "Planner" })}
          />
        ) : null}
      </View>
      {events.isLoading ? <ActivityIndicator color={colors.primary} /> : null}
      {!events.isLoading && !today.length ? (
        <Card>
          <AppText color={colors.textMuted}>Nothing on today's calendar.</AppText>
        </Card>
      ) : null}
      <View style={styles.list}>
        {today.map(({ task, ...item }) => (
          <View
            key={item.event.id}
            style={[styles.task, { borderLeftColor: eventStyle(item.event).tint }]}
          >
            {task ? (
              <Pressable
                accessibilityRole="checkbox"
                accessibilityLabel={`Mark ${item.event.title} done`}
                accessibilityState={{ checked: item.done }}
                hitSlop={10}
                disabled={toggleDone.isPending}
                onPress={() => toggleDone.mutate({ taskId: task.id, done: !item.done })}
                style={[styles.checkbox, item.done && styles.checkboxDone]}
              >
                {item.done ? <Icon name="check" size={16} color={colors.onPrimary} /> : null}
              </Pressable>
            ) : (
              <Icon
                name={eventStyle(item.event).icon}
                size={24}
                color={eventStyle(item.event).accent}
              />
            )}
            <Pressable
              accessibilityRole="button"
              style={layout.flex}
              onPress={() => navigation.navigate("TaskDetails", { eventId: item.event.id })}
            >
              <AppText
                numberOfLines={1}
                color={item.done ? colors.textMuted : colors.text}
                style={item.done && styles.struck}
              >
                {item.event.title}
              </AppText>
              <AppText variant="caption" color={colors.textMuted}>
                {formatRange(item.event.start_time, item.event.end_time)}
              </AppText>
            </Pressable>
          </View>
        ))}
      </View>

      <Card style={styles.stack}>
        <View style={layout.between}>
          <View style={styles.inline}>
            <Icon name="directions-walk" size={22} color={colors.activityAccent} />
            <AppText variant="label" color={colors.textMuted}>
              RECOMMENDED
            </AppText>
          </View>
          <SampleBadge style={styles.selfCenter} />
        </View>
        <AppText variant="bodyStrong">
          {recommendation.minutes}-min {recommendation.title.toLowerCase()}
        </AppText>
        <AppText variant="caption" color={colors.textMuted}>
          Clear your head before dinner.
        </AppText>
        <Button
          compact
          variant="tonal"
          label="See recommendations"
          onPress={() => navigation.navigate("Recommendations")}
        />
      </Card>

      <Pressable accessibilityRole="button" onPress={() => navigation.navigate("Habits")}>
        <Card style={styles.stack}>
          <View style={layout.between}>
            <View style={styles.inline}>
              <Icon name="local-fire-department" size={22} color={colors.habitAccent} />
              <AppText variant="label" color={colors.textMuted}>
                STREAKS
              </AppText>
            </View>
            <SampleBadge style={styles.selfCenter} />
          </View>
          <View style={layout.between}>
            <View>
              <AppText variant="bodyStrong">{sampleStreak.name}</AppText>
              <AppText variant="caption" color={colors.textMuted}>
                {sampleStreak.days} days strong
              </AppText>
            </View>
            <View style={styles.streakRing}>
              <AppText variant="bodyStrong" color={colors.primary}>
                {sampleStreak.days}
              </AppText>
            </View>
          </View>
        </Card>
      </Pressable>

      <Button
        label="Reschedule remaining day"
        variant="outline"
        icon="update"
        onPress={() => navigation.navigate("ReviewChanges")}
      />
    </Screen>
  );
}

const styles = StyleSheet.create({
  statRow: { flexDirection: "row", gap: 16 },
  stat: { flex: 1, gap: 10, overflow: "hidden", justifyContent: "space-between" },
  statBlob: {
    position: "absolute",
    right: -24,
    bottom: -24,
    width: 96,
    height: 96,
    borderRadius: 48,
    backgroundColor: colors.secondaryContainer,
    opacity: 0.3,
  },
  score: { flexDirection: "row", alignItems: "baseline", gap: 4 },
  mood: { alignItems: "center", gap: 6 },
  moodCircle: {
    width: 48,
    height: 48,
    borderRadius: radii.full,
    backgroundColor: colors.breakOrange,
    alignItems: "center",
    justifyContent: "center",
  },
  hero: {
    backgroundColor: colors.primary,
    borderRadius: radii.lg,
    padding: 16,
    gap: 16,
    ...shadows.hero,
  },
  heroTop: { flexDirection: "row", alignItems: "flex-start", gap: 12 },
  heroPill: {
    backgroundColor: "rgba(255,255,255,0.2)",
    borderRadius: radii.full,
    paddingHorizontal: 12,
    paddingVertical: 6,
  },
  heroEmpty: { gap: 4, paddingVertical: 12 },
  leaveBy: {
    flexDirection: "row",
    alignItems: "center",
    gap: 10,
    padding: 12,
    borderRadius: radii.md,
    backgroundColor: "rgba(255,255,255,0.1)",
  },
  inline: { flexDirection: "row", alignItems: "center", gap: 8 },
  selfCenter: { alignSelf: "center" },
  list: { gap: 8 },
  task: {
    flexDirection: "row",
    alignItems: "center",
    gap: 14,
    padding: 12,
    borderRadius: radii.md,
    borderLeftWidth: 4,
    backgroundColor: colors.surface,
    ...shadows.card,
  },
  checkbox: {
    width: 24,
    height: 24,
    borderRadius: 5,
    borderWidth: 2,
    borderColor: colors.outlineVariant,
    alignItems: "center",
    justifyContent: "center",
  },
  checkboxDone: { backgroundColor: colors.primary, borderColor: colors.primary },
  struck: { textDecorationLine: "line-through", fontFamily: fonts.regular },
  stack: { gap: 10 },
  streakRing: {
    width: 44,
    height: 44,
    borderRadius: radii.full,
    borderWidth: 2,
    borderStyle: "dashed",
    borderColor: colors.primary,
    backgroundColor: colors.surfaceContainer,
    alignItems: "center",
    justifyContent: "center",
  },
});
