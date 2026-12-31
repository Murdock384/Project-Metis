import { NativeStackScreenProps } from "@react-navigation/native-stack";
import { useMutation } from "@tanstack/react-query";
import axios from "axios";
import { useEffect, useState } from "react";
import { ActivityIndicator, Pressable, StyleSheet, View } from "react-native";
import { errorMessage } from "../api/errors";
import { approveProposal, previewPlan, rejectProposal } from "../api/proposals";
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
import { useRefresh } from "../hooks/useMetisData";
import { RootStackParamList } from "../navigation/types";
import { colors, radii } from "../theme";
import {
  ProposalOption,
  ProposalOptionId,
  ProposedChange,
  ProposedLeftover,
  TimeSpan,
} from "../types";
import { formatDay, formatDuration, formatRange } from "../utils/time";

const OPTION_TEXT: Partial<Record<ProposalOptionId, { title: string; detail: string }>> = {
  longer_days: {
    title: "Work longer days",
    detail: "Goes over your daily limit for a while to fit more before the deadlines.",
  },
  protect_important: {
    title: "Protect the most important",
    detail: "Keeps your hours. The most important deadlines come first.",
  },
  fit_most: {
    title: "Fit the most",
    detail: "Keeps your hours. Gets as much done as possible overall.",
  },
  normal_hours: { title: "Keep my hours", detail: "Stays within your daily limit." },
};

const TAGS: Record<ProposedChange["type"], { label: string; background: string }> = {
  added: { label: "NEW", background: colors.taskBlue },
  moved: { label: "MOVED", background: "#fff3b0" },
  resized: { label: "RESIZED", background: "#fff3b0" },
  removed: { label: "REMOVED", background: colors.errorContainer },
};

const REASONS: Record<ProposedLeftover["reason"], string> = {
  deadline_passed: "its deadline has passed",
  needs_splitting: "it is too long for one day",
  no_room_before_deadline: "there is no room before its deadline",
  no_room_in_horizon: "there is no room in the days Metis plans ahead",
};

const status = (error: unknown) => (axios.isAxiosError(error) ? error.response?.status : undefined);

const when = (span: TimeSpan) => `${formatDay(span.start)} · ${formatRange(span.start, span.end)}`;

function Change({ change }: { change: ProposedChange }) {
  const tag = TAGS[change.type];
  return (
    <View style={styles.item}>
      <View style={layout.between}>
        <AppText variant="bodyStrong" style={layout.flex}>
          {change.title}
        </AppText>
        <Badge label={tag.label} background={tag.background} style={styles.selfCenter} />
      </View>
      {change.before ? (
        <AppText variant="caption" color={colors.textMuted} style={styles.struck}>
          {when(change.before)}
        </AppText>
      ) : null}
      {change.after ? <AppText>{when(change.after)}</AppText> : null}
      {change.trips.map((trip) => (
        <AppText key={trip.direction} variant="caption" color={colors.travelSlate}>
          {trip.direction === "there" ? "Trip there" : "Trip home"}{" "}
          {formatRange(trip.start, trip.end)}
          {trip.source === "user" ? "" : " (estimate)"}
        </AppText>
      ))}
    </View>
  );
}

function OptionDetails({ option }: { option: ProposalOption }) {
  const deadlines = option.deadlines.filter((item) => item.status !== "on_track");
  return (
    <>
      <Card style={styles.plan}>
        <View style={layout.between}>
          <AppText variant="h3">Changes</AppText>
          <Badge label={`COMFORT ${option.comfort_percent}%`} style={styles.selfCenter} />
        </View>
        {option.longer_days ? (
          <AppText variant="caption" color={colors.textMuted}>
            Up to {formatDuration(option.longer_days.extra_minutes_per_day)} extra a day until{" "}
            {formatDay(option.longer_days.until)}.
          </AppText>
        ) : null}
        {option.changes.length ? (
          option.changes.map((change, index) => <Change key={index} change={change} />)
        ) : (
          <AppText color={colors.textMuted}>Nothing could be placed on your calendar.</AppText>
        )}
      </Card>
      {deadlines.map((item) => (
        <Message key={item.task_id} tone={item.status === "wont_fit" ? "error" : "info"}>
          {item.status === "wont_fit"
            ? `${item.title}: ${formatDuration(item.missing_minutes)} won't fit before the deadline, ${formatDay(item.deadline)}.`
            : `${item.title} needs the day it is due, ${formatDay(item.deadline)}.`}
        </Message>
      ))}
      {option.unscheduled
        .filter((item) => !deadlines.some((deadline) => deadline.task_id === item.task_id))
        .map((item) => (
          <Message key={item.task_id}>
            {`${item.title}: ${formatDuration(item.minutes)} left out, because ${REASONS[item.reason]}.`}
          </Message>
        ))}
    </>
  );
}

export function ReviewChangesScreen({
  navigation,
}: NativeStackScreenProps<RootStackParamList, "ReviewChanges">) {
  const refresh = useRefresh();
  const [chosen, setChosen] = useState<ProposalOptionId | null>(null);

  const preview = useMutation({ mutationFn: previewPlan });
  const approve = useMutation({
    mutationFn: (vars: { id: number; option: ProposalOption }) =>
      approveProposal(vars.id, vars.option.id),
    onSuccess: async (_, { option }) => {
      await refresh();
      const starts = option.changes.flatMap((change) => change.after?.start ?? []).sort();
      navigation.popTo("Tabs", {
        screen: "Planner",
        params: starts[0] ? { date: starts[0] } : undefined,
      });
    },
  });
  const reject = useMutation({ mutationFn: rejectProposal, onSuccess: navigation.goBack });

  const load = () => {
    setChosen(null);
    approve.reset();
    reject.reset();
    preview.mutate();
  };
  const { mutate } = preview;
  useEffect(() => mutate(), [mutate]);

  const proposal = preview.data;
  const options = proposal?.options ?? [];
  // With several options the choice is the user's, so none is preselected.
  const option = options.length === 1 ? options[0] : options.find((item) => item.id === chosen);
  const nothingToPlan = status(preview.error) === 422;
  const failure = approve.error ?? reject.error ?? (nothingToPlan ? null : preview.error);
  const isOutdated = status(approve.error ?? reject.error) === 409;
  const isAnswering = approve.isPending || reject.isPending;

  return (
    <Screen
      title="Review Changes"
      left={<IconButton icon="arrow-back" label="Back" onPress={navigation.goBack} />}
      footer={
        <>
          {failure ? <Message tone="error">{errorMessage(failure)}</Message> : null}
          {isOutdated || (preview.isError && !nothingToPlan) ? (
            <Button label="Make a new plan" icon="refresh" onPress={load} />
          ) : proposal ? (
            <>
              <Button
                label="Accept changes"
                icon="check"
                loading={approve.isPending}
                disabled={!option?.changes.length || isAnswering}
                onPress={() => option && approve.mutate({ id: proposal.id, option })}
              />
              <Button
                label="Reject"
                variant="outline"
                loading={reject.isPending}
                disabled={isAnswering}
                onPress={() => reject.mutate(proposal.id)}
              />
            </>
          ) : null}
        </>
      }
    >
      {preview.isPending ? (
        <Card style={styles.loading}>
          <ActivityIndicator color={colors.primary} />
          <AppText color={colors.textMuted}>Looking for the best times...</AppText>
        </Card>
      ) : null}
      {nothingToPlan ? (
        <Message>Everything already has a place, so there is nothing to change.</Message>
      ) : null}

      {proposal ? (
        <Card style={styles.why}>
          <View style={styles.whyIcon}>
            <Icon name="auto-awesome" size={20} />
          </View>
          <View style={layout.flex}>
            <AppText variant="h3">
              {options.length > 1 ? "Time is tight. What should give way?" : "Suggested plan"}
            </AppText>
            <AppText color={colors.textMuted}>
              Your calendar stays as it is until you accept. Anything not listed doesn't move.
            </AppText>
          </View>
        </Card>
      ) : null}

      {options.length > 1
        ? options.map((item) => {
            const text = OPTION_TEXT[item.id];
            const selected = item.id === chosen;
            return (
              <Pressable
                key={item.id}
                accessibilityRole="radio"
                accessibilityState={{ checked: selected }}
                disabled={isAnswering}
                onPress={() => setChosen(item.id)}
              >
                <Card style={[styles.option, selected && styles.selected]}>
                  <AppText variant="bodyStrong">{text?.title ?? item.id}</AppText>
                  <AppText variant="caption" color={colors.textMuted}>
                    {text?.detail}
                  </AppText>
                </Card>
              </Pressable>
            );
          })
        : null}

      {option ? <OptionDetails option={option} /> : null}
    </Screen>
  );
}

const styles = StyleSheet.create({
  loading: { alignItems: "center", gap: 12 },
  why: { flexDirection: "row", gap: 14 },
  whyIcon: {
    width: 40,
    height: 40,
    borderRadius: radii.full,
    alignItems: "center",
    justifyContent: "center",
    backgroundColor: colors.secondaryContainer,
  },
  option: { gap: 4, borderWidth: 2, borderColor: "transparent" },
  selected: { borderColor: colors.primary },
  plan: { gap: 12, borderWidth: 2, borderColor: colors.primary },
  item: {
    gap: 2,
    padding: 12,
    borderRadius: radii.md,
    borderLeftWidth: 4,
    borderLeftColor: colors.taskAccent,
    backgroundColor: colors.surfaceLow,
  },
  struck: { textDecorationLine: "line-through" },
  selfCenter: { alignSelf: "center" },
});
