import { useMutation, useQueryClient } from "@tanstack/react-query";
import { useState } from "react";
import { ActivityIndicator, StyleSheet, View } from "react-native";
import { errorMessage } from "../api/errors";
import { updatePreferences } from "../api/preferences";
import {
  AppText,
  Badge,
  Button,
  Card,
  Chip,
  Icon,
  Input,
  layout,
  Message,
  SampleBadge,
  Screen,
  Stepper,
} from "../components/ui";
import { usePreferences } from "../hooks/useMetisData";
import { sampleLocations } from "../sample";
import { colors, radii } from "../theme";
import { CATEGORIES, IconName } from "../theme/categories";
import { UserPreference, UserPreferenceUpdate } from "../types";
import { formatDuration } from "../utils/time";

const hourLabel = (hour: number) => `${String(hour).padStart(2, "0")}:00`;
const has = (list: string[], name: string) =>
  list.some((item) => item.toLowerCase() === name.toLowerCase());
const without = (list: string[], name: string) =>
  list.filter((item) => item.toLowerCase() !== name.toLowerCase());

function Section({
  icon,
  title,
  sample = false,
  children,
}: {
  icon: IconName;
  title: string;
  sample?: boolean;
  children: React.ReactNode;
}) {
  return (
    <Card style={styles.section}>
      <View style={layout.row}>
        <View style={styles.sectionIcon}>
          <Icon name={icon} size={20} />
        </View>
        <AppText variant="h3" style={layout.flex}>
          {title}
        </AppText>
        {sample ? <SampleBadge style={styles.selfCenter} /> : null}
      </View>
      {children}
    </Card>
  );
}

function RoutineSettings({ preference }: { preference: UserPreference }) {
  const queryClient = useQueryClient();
  const save = useMutation({
    mutationFn: updatePreferences,
    onSuccess: (data) => queryClient.setQueryData(["preferences"], data),
  });
  const change = (payload: UserPreferenceUpdate) => {
    // Steppers compute from the saved value, so ignore taps mid-save.
    if (!save.isPending) save.mutate(payload);
  };
  const breakStep = preference.slot_minutes;

  const cycleCategory = (name: string) => {
    const liked = has(preference.preferred_categories, name);
    const disliked = has(preference.disliked_categories, name);
    change({
      preferred_categories: [
        ...without(preference.preferred_categories, name),
        ...(!liked && !disliked ? [name] : []),
      ],
      disliked_categories: [
        ...without(preference.disliked_categories, name),
        ...(liked ? [name] : []),
      ],
    });
  };

  return (
    <>
      {save.error ? <Message tone="error">{errorMessage(save.error)}</Message> : null}
      <Section icon="brightness-6" title="Routine Boundaries">
        <View style={layout.between}>
          <AppText variant="caption">Active hours</AppText>
          <AppText variant="caption" color={colors.textMuted}>
            {preference.work_end_hour - preference.work_start_hour}h total
          </AppText>
        </View>
        <View style={styles.pair}>
          <Stepper
            label="Start day"
            value={hourLabel(preference.work_start_hour)}
            onDecrease={() => change({ work_start_hour: preference.work_start_hour - 1 })}
            onIncrease={() => change({ work_start_hour: preference.work_start_hour + 1 })}
          />
          <Stepper
            label="Wind down"
            value={hourLabel(preference.work_end_hour)}
            onDecrease={() => change({ work_end_hour: preference.work_end_hour - 1 })}
            onIncrease={() => change({ work_end_hour: preference.work_end_hour + 1 })}
          />
        </View>
        <AppText variant="caption">High-energy hours</AppText>
        <View style={styles.pair}>
          <Stepper
            label="Focus from"
            value={hourLabel(preference.peak_focus_start_hour)}
            onDecrease={() =>
              change({ peak_focus_start_hour: preference.peak_focus_start_hour - 1 })
            }
            onIncrease={() =>
              change({ peak_focus_start_hour: preference.peak_focus_start_hour + 1 })
            }
          />
          <Stepper
            label="Focus until"
            value={hourLabel(preference.peak_focus_end_hour)}
            onDecrease={() => change({ peak_focus_end_hour: preference.peak_focus_end_hour - 1 })}
            onIncrease={() => change({ peak_focus_end_hour: preference.peak_focus_end_hour + 1 })}
          />
        </View>
        <AppText variant="caption">Pace</AppText>
        <View style={styles.pair}>
          <Stepper
            label="Break"
            value={formatDuration(preference.min_break_minutes)}
            onDecrease={() =>
              change({ min_break_minutes: Math.max(0, preference.min_break_minutes - breakStep) })
            }
            onIncrease={() =>
              change({ min_break_minutes: preference.min_break_minutes + breakStep })
            }
          />
          <Stepper
            label="Daily limit"
            value={formatDuration(preference.max_daily_task_minutes)}
            onDecrease={() =>
              change({ max_daily_task_minutes: preference.max_daily_task_minutes - 30 })
            }
            onIncrease={() =>
              change({ max_daily_task_minutes: preference.max_daily_task_minutes + 30 })
            }
          />
        </View>
      </Section>

      <Section icon="category" title="Categories">
        <AppText variant="caption" color={colors.textMuted}>
          Tap once to prefer a category, twice to avoid it, again to clear it.
        </AppText>
        <View style={layout.wrap}>
          {CATEGORIES.map((name) => {
            const liked = has(preference.preferred_categories, name);
            const disliked = has(preference.disliked_categories, name);
            return (
              <Chip
                key={name}
                label={disliked ? `Avoid ${name}` : name}
                selected={liked}
                icon={liked ? "favorite-border" : disliked ? "block" : undefined}
                onPress={() => cycleCategory(name)}
              />
            );
          })}
        </View>
      </Section>
    </>
  );
}

function HomeAddress({ preference }: { preference: UserPreference }) {
  const queryClient = useQueryClient();
  const home = preference.home_location;
  const saved = home?.address ?? home?.label ?? "";
  const [address, setAddress] = useState(saved);
  const save = useMutation({
    mutationFn: () => {
      const text = address.trim();
      return updatePreferences({ home_location: text ? { label: "Home", address: text } : null });
    },
    onSuccess: (data) => {
      queryClient.setQueryData(["preferences"], data);
      setAddress(data.home_location?.address ?? "");
      // Travel estimates from the old address are dropped.
      queryClient.invalidateQueries({ queryKey: ["tasks"] });
    },
  });
  const changed = address.trim() !== saved;

  return (
    <Section icon="home" title="Home">
      <AppText variant="caption" color={colors.textMuted}>
        Trips start and end here. Include the city, so Google Maps finds the right place.
      </AppText>
      <Input
        accessibilityLabel="Home address"
        value={address}
        onChangeText={setAddress}
        placeholder="e.g. Rynek 1, Wroclaw"
        maxLength={500}
      />
      {save.error ? <Message tone="error">{errorMessage(save.error)}</Message> : null}
      <Button
        compact
        label={changed || !saved ? "Save home address" : "Saved"}
        icon="check"
        disabled={!changed}
        loading={save.isPending}
        onPress={() => save.mutate()}
      />
    </Section>
  );
}

export function ProfileScreen() {
  const preferences = usePreferences();
  const [route, setRoute] = useState("Fastest route");

  return (
    <Screen title="Profile">
      <Card style={styles.profile}>
        <View style={styles.portrait}>
          <Icon name="person" size={44} color={colors.secondary} />
        </View>
        <AppText variant="h2">Local profile</AppText>
        <AppText variant="caption" color={colors.textMuted}>
          Accounts and sign-in aren't available yet.
        </AppText>
      </Card>

      {preferences.isLoading ? <ActivityIndicator color={colors.primary} /> : null}
      {preferences.error ? (
        <Message tone="error">{errorMessage(preferences.error)}</Message>
      ) : null}
      {preferences.data ? (
        <>
          <HomeAddress preference={preferences.data} />
          <RoutineSettings preference={preferences.data} />
        </>
      ) : null}

      <Section icon="directions-transit" title="Commute Strategy" sample>
        <View style={layout.wrap}>
          {["Fastest route", "Fewer transfers", "Less walking"].map((name) => (
            <Chip key={name} label={name} selected={route === name} onPress={() => setRoute(name)} />
          ))}
        </View>
      </Section>

      <Section icon="sync" title="Connections">
        <View style={styles.listRow}>
          <Icon name="event" color={colors.textMuted} />
          <AppText style={layout.flex}>Google Calendar</AppText>
          <Badge label="NOT AVAILABLE YET" style={styles.selfCenter} />
        </View>
      </Section>

      <Section icon="place" title="Key Locations" sample>
        {sampleLocations.map((place) => (
          <View key={place.name} style={styles.listRow}>
            <Icon name={place.icon} />
            <View style={layout.flex}>
              <AppText>{place.name}</AppText>
              <AppText variant="caption" color={colors.textMuted}>
                {place.address}
              </AppText>
            </View>
          </View>
        ))}
      </Section>
    </Screen>
  );
}

const styles = StyleSheet.create({
  profile: { alignItems: "center", gap: 6, paddingVertical: 24 },
  portrait: {
    width: 88,
    height: 88,
    borderRadius: radii.full,
    alignItems: "center",
    justifyContent: "center",
    backgroundColor: colors.secondaryContainer,
    marginBottom: 6,
  },
  section: { gap: 14 },
  sectionIcon: {
    width: 36,
    height: 36,
    borderRadius: radii.md,
    alignItems: "center",
    justifyContent: "center",
    backgroundColor: colors.surfaceLow,
  },
  pair: { flexDirection: "row", gap: 12 },
  listRow: { flexDirection: "row", alignItems: "center", gap: 14, paddingVertical: 4 },
  selfCenter: { alignSelf: "center" },
});
