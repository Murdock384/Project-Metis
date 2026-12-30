import { NativeStackScreenProps } from "@react-navigation/native-stack";
import dayjs from "dayjs";
import { useState } from "react";
import { Image, StyleSheet, View } from "react-native";
import {
  AppText,
  Badge,
  Button,
  Card,
  Chip,
  Icon,
  IconButton,
  layout,
  SampleNotice,
  Screen,
} from "../components/ui";
import { RootStackParamList } from "../navigation/types";
import {
  RecommendationFilter,
  SampleRecommendation,
  sampleRecommendations,
} from "../sample";
import { colors, radii } from "../theme";
import { categoryStyle, IconName } from "../theme/categories";
import { toLocalIso } from "../utils/time";

const FILTERS: {
  value: RecommendationFilter;
  label: string;
  icon?: IconName;
  matches: (item: SampleRecommendation) => boolean;
}[] = [
  { value: "now", label: "For now", matches: () => true },
  { value: "short", label: "Under 30 min", matches: (item) => item.minutes < 30 },
  { value: "health", label: "Health", icon: "favorite-border", matches: (item) => item.category === "Health" },
  { value: "creative", label: "Creative", icon: "brush", matches: (item) => item.category === "Creative" },
];

export function RecommendationsScreen({
  navigation,
}: NativeStackScreenProps<RootStackParamList, "Recommendations">) {
  const [filter, setFilter] = useState<RecommendationFilter>("now");
  const active = FILTERS.find((item) => item.value === filter) ?? FILTERS[0];

  // Both actions open the Add form, so nothing is created without a review.
  const add = (item: SampleRecommendation, today: boolean) => {
    const now = dayjs().second(0);
    const start = now.add(15 - (now.minute() % 15), "minute");
    navigation.navigate("AddTask", {
      prefill: {
        title: item.title,
        category: item.category,
        minutes: item.minutes,
        start: today ? toLocalIso(start) : undefined,
      },
    });
  };

  return (
    <Screen
      title="Recommendations"
      left={<IconButton icon="arrow-back" label="Back" onPress={navigation.goBack} />}
    >
      <View>
        <AppText variant="h1">Find your flow today</AppText>
        <AppText variant="bodyLg" color={colors.textMuted}>
          Some suggestions to balance your schedule.
        </AppText>
      </View>
      <SampleNotice>
        These suggestions are examples and don't look at your calendar yet.
      </SampleNotice>
      <View style={layout.wrap}>
        {FILTERS.map((item) => (
          <Chip
            key={item.value}
            label={item.label}
            icon={item.icon}
            selected={item.value === filter}
            onPress={() => setFilter(item.value)}
          />
        ))}
      </View>

      {sampleRecommendations.filter(active.matches).map((item) => (
        <Card key={item.id} style={styles.card}>
          <View style={styles.top}>
            <Image source={item.image} style={styles.image} resizeMode="cover" alt="" />
            <View style={styles.titleBlock}>
              <View style={styles.meta}>
                <Badge
                  label={item.category.toUpperCase()}
                  background={categoryStyle(item.category).tint}
                />
                <Icon name="schedule" size={16} color={colors.textMuted} />
                <AppText variant="caption" color={colors.textMuted}>
                  {item.minutes}m
                </AppText>
              </View>
              <AppText variant="h2">{item.title}</AppText>
            </View>
          </View>
          <View style={styles.reason}>
            <Icon name="auto-awesome" size={20} />
            <AppText variant="caption" color={colors.textVariant} style={layout.flex}>
              {item.reason}
            </AppText>
          </View>
          <View style={styles.actions}>
            <Button label="Add today" onPress={() => add(item, true)} style={styles.action} />
            <Button
              label="Schedule later"
              variant="outline"
              onPress={() => add(item, false)}
              style={styles.action}
            />
          </View>
        </Card>
      ))}
    </Screen>
  );
}

const styles = StyleSheet.create({
  card: { gap: 16 },
  top: { flexDirection: "row", gap: 16, alignItems: "center" },
  image: { width: 84, height: 84, borderRadius: radii.lg },
  titleBlock: { flex: 1, gap: 4 },
  meta: { flexDirection: "row", alignItems: "center", gap: 6 },
  reason: {
    flexDirection: "row",
    gap: 12,
    padding: 14,
    borderRadius: radii.md,
    backgroundColor: colors.surfaceLow,
  },
  actions: { flexDirection: "row", gap: 12 },
  action: { flex: 1, minHeight: 46, paddingHorizontal: 8 },
});
