import { StyleSheet, View } from "react-native";
import {
  AppText,
  Card,
  Icon,
  layout,
  ProgressBar,
  SampleNotice,
  Screen,
} from "../components/ui";
import { sampleInsights } from "../sample";
import { colors, fonts, radii } from "../theme";

export function InsightsScreen() {
  const total = sampleInsights.categories.reduce((sum, item) => sum + item.percent, 0);

  return (
    <Screen title="Insights">
      <View>
        <AppText variant="h1">Weekly Balance</AppText>
        <AppText variant="bodyLg" color={colors.textMuted}>
          You're finding a steady rhythm. Keeping up with breaks is paying off.
        </AppText>
      </View>
      <SampleNotice>
        These figures are examples. They are not calculated from your tasks yet.
      </SampleNotice>

      <Card style={styles.stack}>
        <View style={layout.between}>
          <View style={layout.flex}>
            <AppText variant="label" color={colors.textMuted}>
              COMPLETION RATE
            </AppText>
            <AppText>Consistency is key.</AppText>
          </View>
          <AppText style={styles.big} color={colors.primary}>
            {sampleInsights.completion}
            <AppText variant="h2" color={colors.textMuted}>
              %
            </AppText>
          </AppText>
        </View>
        <ProgressBar value={sampleInsights.completion} />
      </Card>

      <View style={styles.pair}>
        <Card style={styles.stat}>
          <View style={styles.inline}>
            <Icon name="waves" size={18} color={colors.textMuted} />
            <AppText variant="caption" color={colors.textMuted}>
              Stability Score
            </AppText>
          </View>
          <View>
            <AppText variant="h1">{sampleInsights.stability}</AppText>
            <AppText variant="caption" color={colors.textMuted}>
              Out of 10
            </AppText>
          </View>
        </Card>
        <Card style={styles.stat}>
          <View style={styles.inline}>
            <Icon name="pie-chart-outline" size={18} color={colors.textMuted} />
            <AppText variant="caption" color={colors.textMuted}>
              Focus Mix
            </AppText>
          </View>
          <View style={styles.mix}>
            {sampleInsights.categories.map((item) => (
              <View
                key={item.name}
                style={{ flex: item.percent / total, backgroundColor: item.color }}
              />
            ))}
          </View>
        </Card>
      </View>

      <Card style={styles.stack}>
        <AppText variant="h2">Category Breakdown</AppText>
        {sampleInsights.categories.map((item) => (
          <View key={item.name} style={styles.category}>
            <View style={layout.between}>
              <View style={styles.inline}>
                <View style={[styles.dot, { backgroundColor: item.color }]} />
                <AppText variant="caption">{item.name}</AppText>
              </View>
              <AppText variant="caption" color={colors.textMuted}>
                {item.percent}%
              </AppText>
            </View>
            <ProgressBar value={item.percent} color={item.color} />
          </View>
        ))}
      </Card>

      <Card style={styles.pattern}>
        <View style={styles.bulb}>
          <Icon name="lightbulb-outline" />
        </View>
        <View style={layout.flex}>
          <AppText variant="caption" style={{ fontFamily: fonts.bold }}>
            Pattern Detected
          </AppText>
          <AppText>{sampleInsights.pattern}</AppText>
        </View>
      </Card>
    </Screen>
  );
}

const styles = StyleSheet.create({
  stack: { gap: 14 },
  big: { fontFamily: fonts.extrabold, fontSize: 44, lineHeight: 52 },
  pair: { flexDirection: "row", gap: 16 },
  stat: { flex: 1, minHeight: 140, justifyContent: "space-between", gap: 12 },
  inline: { flexDirection: "row", alignItems: "center", gap: 8 },
  mix: {
    height: 28,
    flexDirection: "row",
    borderRadius: radii.md,
    overflow: "hidden",
    gap: 2,
    marginBottom: 12,
  },
  category: { gap: 8 },
  dot: { width: 12, height: 12, borderRadius: 6 },
  pattern: { flexDirection: "row", gap: 14, backgroundColor: colors.secondaryContainer },
  bulb: {
    width: 44,
    height: 44,
    borderRadius: radii.full,
    alignItems: "center",
    justifyContent: "center",
    backgroundColor: "rgba(255,255,255,0.6)",
  },
});
