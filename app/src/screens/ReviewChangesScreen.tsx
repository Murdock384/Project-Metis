import { NativeStackScreenProps } from "@react-navigation/native-stack";
import { StyleSheet, View } from "react-native";
import {
  AppText,
  Badge,
  Button,
  Card,
  Icon,
  IconButton,
  layout,
  SampleNotice,
  Screen,
} from "../components/ui";
import { RootStackParamList } from "../navigation/types";
import { SampleChange, sampleReview } from "../sample";
import { colors, radii } from "../theme";

const TONES: Record<SampleChange["tone"], { accent: string; tint: string }> = {
  task: { accent: colors.taskAccent, tint: "#f5fafe" },
  focus: { accent: colors.travelSlate, tint: colors.surfaceLow },
  break: { accent: colors.breakAccent, tint: "#fffaf3" },
};

export function ReviewChangesScreen({
  navigation,
}: NativeStackScreenProps<RootStackParamList, "ReviewChanges">) {
  return (
    <Screen
      title="Review Changes"
      left={<IconButton icon="arrow-back" label="Back" onPress={navigation.goBack} />}
      footer={
        <>
          <Button label="Accept changes" icon="check" disabled onPress={() => undefined} />
          <Button
            label="Edit manually"
            variant="outline"
            onPress={() => navigation.popTo("Tabs", { screen: "Planner" })}
          />
          <Button compact label="Cancel" variant="ghost" onPress={navigation.goBack} />
        </>
      }
    >
      <SampleNotice>
        This is an example of a reschedule. It can't change your calendar yet, so Accept is
        turned off.
      </SampleNotice>

      <Card style={styles.why}>
        <View style={styles.whyIcon}>
          <Icon name="auto-awesome" size={20} />
        </View>
        <View style={layout.flex}>
          <AppText variant="h3">Why these changes?</AppText>
          <AppText color={colors.textMuted}>{sampleReview.why}</AppText>
        </View>
      </Card>

      <Card style={[styles.plan, styles.before]}>
        <View style={layout.between}>
          <AppText variant="h3" color={colors.textMuted}>
            Original Plan
          </AppText>
          <Badge label="BEFORE" style={styles.selfCenter} />
        </View>
        {sampleReview.before.map((item) => (
          <View key={item.title} style={[styles.item, { borderLeftColor: colors.outlineVariant }]}>
            <AppText variant="caption" color={colors.textMuted} style={styles.struck}>
              {item.time}
            </AppText>
            <AppText color={colors.textMuted} style={styles.struck}>
              {item.title}
            </AppText>
          </View>
        ))}
      </Card>

      <Card style={[styles.plan, styles.after]}>
        <View style={layout.between}>
          <AppText variant="h3">New Proposal</AppText>
          <Badge
            label="AFTER"
            background={colors.primary}
            color={colors.onPrimary}
            style={styles.selfCenter}
          />
        </View>
        {sampleReview.after.map((item) => {
          const tone = TONES[item.tone];
          return (
            <View key={item.title} style={layout.row}>
              <Icon name={item.icon} size={22} color={tone.accent} />
              <View
                style={[
                  styles.item,
                  layout.flex,
                  { borderLeftColor: tone.accent, backgroundColor: tone.tint },
                ]}
              >
                <View style={layout.between}>
                  <AppText variant="bodyStrong">{item.time}</AppText>
                  {item.tag ? (
                    <Badge
                      label={item.tag}
                      background={item.tag === "NEW" ? colors.taskBlue : "#fff3b0"}
                      style={styles.selfCenter}
                    />
                  ) : null}
                </View>
                <AppText>{item.title}</AppText>
              </View>
            </View>
          );
        })}
      </Card>
    </Screen>
  );
}

const styles = StyleSheet.create({
  why: { flexDirection: "row", gap: 14 },
  whyIcon: {
    width: 40,
    height: 40,
    borderRadius: radii.full,
    alignItems: "center",
    justifyContent: "center",
    backgroundColor: colors.secondaryContainer,
  },
  plan: { gap: 12 },
  before: { opacity: 0.8 },
  after: { borderWidth: 2, borderColor: colors.primary },
  item: {
    padding: 12,
    borderRadius: radii.md,
    borderLeftWidth: 4,
    backgroundColor: colors.surfaceLow,
  },
  struck: { textDecorationLine: "line-through" },
  selfCenter: { alignSelf: "center" },
});
