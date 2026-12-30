import { NativeStackScreenProps } from "@react-navigation/native-stack";
import { useState } from "react";
import { Pressable, StyleSheet, View } from "react-native";
import {
  AppText,
  Button,
  Card,
  Icon,
  IconButton,
  layout,
  ProgressBar,
  SampleNotice,
  Screen,
} from "../components/ui";
import { RootStackParamList } from "../navigation/types";
import { sampleHabits, sampleHabitSummary } from "../sample";
import { colors, radii } from "../theme";

const WEEK = [0, 1, 2, 3, 4, 5, 6];

export function HabitsScreen({
  navigation,
}: NativeStackScreenProps<RootStackParamList, "Habits">) {
  const [habits, setHabits] = useState(sampleHabits);
  const percent = Math.round((sampleHabitSummary.done / sampleHabitSummary.goal) * 100);

  const toggle = (id: string) =>
    setHabits((current) =>
      current.map((habit) => {
        if (habit.id !== id) return habit;
        const change = habit.doneToday ? -1 : 1;
        return {
          ...habit,
          doneToday: !habit.doneToday,
          streak: habit.streak + change,
          weekDone: habit.weekDone + change,
        };
      }),
    );

  return (
    <Screen
      title="Habits"
      left={<IconButton icon="arrow-back" label="Back" onPress={navigation.goBack} />}
    >
      <View>
        <AppText variant="h1" color={colors.primary}>
          Daily Progress
        </AppText>
        <AppText variant="bodyLg" color={colors.textMuted}>
          Small, steady steps toward balance.
        </AppText>
      </View>
      <SampleNotice>
        Habit tracking isn't connected yet. Changes here are not saved.
      </SampleNotice>

      <View style={styles.pair}>
        <Card style={styles.stat}>
          <AppText variant="label" color={colors.textMuted}>
            WEEKLY GOAL
          </AppText>
          <AppText>
            {sampleHabitSummary.done} / {sampleHabitSummary.goal} Habits
          </AppText>
          <AppText variant="h1" color={colors.primary}>
            {percent}%
          </AppText>
          <ProgressBar value={percent} />
        </Card>
        <Card style={styles.stat}>
          <AppText variant="label" color={colors.textMuted}>
            LONGEST STREAK
          </AppText>
          <AppText variant="h3">{sampleHabitSummary.longestName}</AppText>
          <View style={styles.streak}>
            <Icon name="local-fire-department" size={28} color={colors.breakAccent} />
            <AppText variant="h1">{sampleHabitSummary.longestDays}</AppText>
            <AppText variant="caption" color={colors.textMuted}>
              days
            </AppText>
          </View>
        </Card>
      </View>

      <Card style={styles.reminder}>
        <View style={styles.reminderIcon}>
          <Icon name="psychology" />
        </View>
        <View style={styles.reminderBody}>
          <AppText variant="bodyStrong" color={colors.tertiary}>
            Gentle Reminder
          </AppText>
          <AppText variant="caption" color={colors.textVariant}>
            You missed reading yesterday. No pressure, would you like to pick it up today?
          </AppText>
          <Button
            compact
            variant="outline"
            label="Add to Today"
            style={styles.reminderButton}
            onPress={() =>
              navigation.navigate("AddTask", {
                prefill: { title: "Read 10 pages", category: "Personal", minutes: 20 },
              })
            }
          />
        </View>
      </Card>

      <AppText variant="h2">Today's Habits</AppText>
      {habits.map((habit) => (
        <Card key={habit.id} style={layout.row}>
          <View
            style={[
              styles.habitIcon,
              habit.doneToday && { backgroundColor: colors.habitGreen },
            ]}
          >
            <Icon name={habit.icon} />
          </View>
          <View style={styles.habitBody}>
            <AppText
              color={habit.doneToday ? colors.textMuted : colors.text}
              style={habit.doneToday && styles.struck}
            >
              {habit.name}
            </AppText>
            <View style={styles.week}>
              {WEEK.map((day) => (
                <View
                  key={day}
                  style={[
                    styles.day,
                    day < habit.weekDone && { backgroundColor: colors.secondary },
                  ]}
                />
              ))}
            </View>
          </View>
          <View style={styles.count}>
            <Icon name="local-fire-department" size={16} color={colors.textMuted} />
            <AppText variant="caption">{habit.streak}</AppText>
          </View>
          <Pressable
            accessibilityRole="checkbox"
            accessibilityLabel={`Mark ${habit.name} done`}
            accessibilityState={{ checked: habit.doneToday }}
            hitSlop={8}
            onPress={() => toggle(habit.id)}
            style={[styles.check, habit.doneToday && styles.checkDone]}
          >
            {habit.doneToday ? <Icon name="check" size={20} color={colors.onPrimary} /> : null}
          </Pressable>
        </Card>
      ))}
    </Screen>
  );
}

const styles = StyleSheet.create({
  pair: { flexDirection: "row", gap: 16 },
  stat: { flex: 1, gap: 8 },
  streak: { flexDirection: "row", alignItems: "center", gap: 6 },
  reminder: { flexDirection: "row", gap: 14, backgroundColor: "#fbf6f0" },
  reminderIcon: {
    width: 40,
    height: 40,
    borderRadius: radii.full,
    alignItems: "center",
    justifyContent: "center",
    backgroundColor: colors.surface,
  },
  reminderBody: { flex: 1, gap: 6 },
  reminderButton: { alignSelf: "flex-start", marginTop: 4 },
  habitIcon: {
    width: 48,
    height: 48,
    borderRadius: radii.md,
    alignItems: "center",
    justifyContent: "center",
    backgroundColor: colors.surfaceLow,
  },
  habitBody: { flex: 1, gap: 6 },
  week: { flexDirection: "row", gap: 4 },
  day: { width: 14, height: 5, borderRadius: 3, backgroundColor: colors.surfaceHighest },
  count: { flexDirection: "row", alignItems: "center", gap: 2 },
  check: {
    width: 32,
    height: 32,
    borderRadius: radii.full,
    borderWidth: 2,
    borderColor: colors.outlineVariant,
    alignItems: "center",
    justifyContent: "center",
  },
  checkDone: { backgroundColor: colors.secondary, borderColor: colors.secondary },
  struck: { textDecorationLine: "line-through" },
});
