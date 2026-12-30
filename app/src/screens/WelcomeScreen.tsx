import AsyncStorage from "@react-native-async-storage/async-storage";
import { NativeStackScreenProps } from "@react-navigation/native-stack";
import { useState } from "react";
import { Image, StyleSheet, View } from "react-native";
import { useSafeAreaInsets } from "react-native-safe-area-context";
import { AppText, Button, Message } from "../components/ui";
import { RootStackParamList } from "../navigation/types";
import { colors, radii, shadows, spacing } from "../theme";

export const WELCOME_SEEN_KEY = "metis.welcomeSeen";

export function WelcomeScreen({
  navigation,
}: NativeStackScreenProps<RootStackParamList, "Welcome">) {
  const insets = useSafeAreaInsets();
  const [showAccountNote, setShowAccountNote] = useState(false);

  const start = () => {
    // Losing this flag only means Welcome shows again, so don't block on it.
    AsyncStorage.setItem(WELCOME_SEEN_KEY, "true").catch(() => undefined);
    navigation.replace("Tabs");
  };

  return (
    <View style={styles.screen}>
      <View style={[styles.hero, { paddingTop: insets.top + 24 }]}>
        <Image
          source={require("../../assets/stitch/metis_welcome-1.png")}
          style={styles.image}
          resizeMode="cover"
          accessibilityIgnoresInvertColors
          alt=""
        />
      </View>
      <View style={[styles.sheet, { paddingBottom: insets.bottom + 24 }]}>
        <View style={styles.inner}>
          <AppText variant="h1" style={styles.center}>
            Metis
          </AppText>
          <AppText variant="bodyLg" color={colors.textMuted} style={styles.center}>
            Build balanced routines around your real life.
          </AppText>
          <View style={styles.actions}>
            <Button label="Get started" onPress={start} />
            <Button
              label="I already have an account"
              variant="ghost"
              onPress={() => setShowAccountNote(true)}
            />
          </View>
          {showAccountNote ? (
            <Message>
              Sign-in isn't available yet. Metis uses one local profile for now, so tap Get
              started to continue.
            </Message>
          ) : null}
        </View>
      </View>
    </View>
  );
}

const styles = StyleSheet.create({
  screen: { flex: 1, backgroundColor: colors.backgroundAsh },
  hero: {
    flex: 1,
    width: "100%",
    maxWidth: 480,
    alignSelf: "center",
    paddingHorizontal: 32,
    paddingBottom: 32,
  },
  image: { flex: 1, width: "100%", height: "100%", borderRadius: radii.xxl },
  sheet: {
    backgroundColor: colors.surface,
    borderTopLeftRadius: 32,
    borderTopRightRadius: 32,
    paddingHorizontal: spacing.section,
    paddingTop: 32,
    ...shadows.nav,
  },
  inner: { width: "100%", maxWidth: 432, alignSelf: "center", gap: 10 },
  center: { textAlign: "center" },
  actions: { marginTop: 24, gap: 8 },
});
