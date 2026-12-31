import { Linking, StyleSheet, View } from "react-native";
import { errorMessage } from "../api/errors";
import { useTransportEvent } from "../hooks/useMetisData";
import { colors } from "../theme";
import { IconName } from "../theme/categories";
import { RouteStep, TripStatus } from "../types";
import { formatDuration, formatRange } from "../utils/time";
import { AppText, Button, Card, Icon, layout, Message } from "./ui";

const STEP_ICONS: Record<RouteStep["step_type"], IconName> = {
  walk: "directions-walk",
  transit: "directions-transit",
  drive: "directions-car",
  bicycle: "directions-bike",
  wait: "schedule",
};

const WARNINGS: Partial<Record<TripStatus, string>> = {
  estimated: "This is reserved time. Google Maps hasn't given a route for it.",
  too_tight: "The real trip takes longer than the time kept free for it.",
  stale: "This trip was moved, so the route below may no longer be right.",
};

/** The route of one trip, step by step. */
export function TripRoute({ eventId }: { eventId: number }) {
  const { data, error } = useTransportEvent(eventId);
  if (error) return <Message tone="error">{errorMessage(error)}</Message>;
  if (!data) return <Message>Loading the route...</Message>;

  const { summary, steps, navigation_url: url } = data.route_plan;
  const warning = WARNINGS[data.status];
  return (
    <>
      {warning ? <Message>{warning}</Message> : null}
      <Card style={styles.route}>
        <AppText variant="h3">{summary}</AppText>
        {steps.map((step, index) => (
          <View key={index} style={layout.row}>
            <Icon name={STEP_ICONS[step.step_type]} size={22} color={colors.travelSlate} />
            <View style={layout.flex}>
              <AppText>{step.instruction}</AppText>
              <AppText variant="caption" color={colors.textMuted}>
                {[
                  step.start_time && step.end_time
                    ? formatRange(step.start_time, step.end_time)
                    : formatDuration(step.duration_minutes),
                  step.start_name && step.end_name && `${step.start_name} → ${step.end_name}`,
                ]
                  .filter(Boolean)
                  .join(" · ")}
              </AppText>
            </View>
          </View>
        ))}
      </Card>
      {url ? (
        <Button
          variant="outline"
          icon="map"
          label="Open in Google Maps"
          onPress={() => Linking.openURL(url)}
        />
      ) : null}
      <AppText variant="caption" color={colors.textMuted}>
        Metis planned this trip around an activity. It moves when the activity does.
      </AppText>
    </>
  );
}

const styles = StyleSheet.create({ route: { gap: 14 } });
