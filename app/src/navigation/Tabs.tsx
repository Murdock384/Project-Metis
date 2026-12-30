import {
  BottomTabBarProps,
  createBottomTabNavigator,
} from "@react-navigation/bottom-tabs";
import { Pressable, StyleSheet, Text, View } from "react-native";
import { useSafeAreaInsets } from "react-native-safe-area-context";
import { Icon } from "../components/ui";
import { InsightsScreen } from "../screens/InsightsScreen";
import { PlannerScreen } from "../screens/PlannerScreen";
import { ProfileScreen } from "../screens/ProfileScreen";
import { TodayScreen } from "../screens/TodayScreen";
import { colors, fonts, radii, shadows } from "../theme";
import { IconName } from "../theme/categories";
import { TabParamList } from "./types";

const Tab = createBottomTabNavigator<TabParamList>();

const ICONS: Record<keyof TabParamList, IconName> = {
  Today: "calendar-today",
  Planner: "event-note",
  AddTab: "add-circle-outline",
  Insights: "insert-chart-outlined",
  Profile: "person-outline",
};

function TabBar({ state, navigation }: BottomTabBarProps) {
  const insets = useSafeAreaInsets();
  return (
    <View style={[styles.bar, { paddingBottom: Math.max(insets.bottom, 12) }]}>
      <View style={styles.inner}>
        {state.routes.map((route, index) => {
          const name = route.name as keyof TabParamList;
          const focused = state.index === index;

          if (name === "AddTab") {
            return (
              <Pressable
                key={route.key}
                accessibilityRole="button"
                accessibilityLabel="Add"
                onPress={() => navigation.navigate("AddTask")}
                style={styles.addItem}
              >
                <View style={styles.addCircle}>
                  <Icon name={ICONS.AddTab} size={28} color={colors.onPrimary} />
                </View>
                <Text style={styles.label}>Add</Text>
              </Pressable>
            );
          }

          const color = focused ? colors.primaryContainer : colors.navInactive;
          return (
            <Pressable
              key={route.key}
              accessibilityRole="tab"
              accessibilityState={{ selected: focused }}
              onPress={() => {
                const event = navigation.emit({
                  type: "tabPress",
                  target: route.key,
                  canPreventDefault: true,
                });
                if (!focused && !event.defaultPrevented) {
                  navigation.navigate(route.name);
                }
              }}
              style={[styles.item, focused && styles.itemFocused]}
            >
              <Icon name={ICONS[name]} color={color} />
              <Text style={[styles.label, { color }]}>{name}</Text>
            </Pressable>
          );
        })}
      </View>
    </View>
  );
}

/** The Add tab only opens the form, so this screen is never shown. */
function AddPlaceholder() {
  return null;
}

export function Tabs() {
  return (
    <Tab.Navigator
      tabBar={(props) => <TabBar {...props} />}
      screenOptions={{ headerShown: false }}
    >
      <Tab.Screen name="Today" component={TodayScreen} />
      <Tab.Screen name="Planner" component={PlannerScreen} />
      <Tab.Screen name="AddTab" component={AddPlaceholder} />
      <Tab.Screen name="Insights" component={InsightsScreen} />
      <Tab.Screen name="Profile" component={ProfileScreen} />
    </Tab.Navigator>
  );
}

const styles = StyleSheet.create({
  bar: {
    backgroundColor: colors.surface,
    borderTopLeftRadius: radii.xxl,
    borderTopRightRadius: radii.xxl,
    paddingTop: 8,
    paddingHorizontal: 12,
    ...shadows.nav,
  },
  inner: {
    width: "100%",
    maxWidth: 480,
    alignSelf: "center",
    flexDirection: "row",
    justifyContent: "space-between",
    alignItems: "flex-end",
  },
  item: {
    flex: 1,
    alignItems: "center",
    paddingVertical: 6,
    borderRadius: radii.xl,
  },
  itemFocused: { backgroundColor: colors.tealTint },
  addItem: { flex: 1, alignItems: "center", marginTop: -24, paddingBottom: 6 },
  addCircle: {
    width: 52,
    height: 52,
    borderRadius: radii.full,
    backgroundColor: colors.primaryContainer,
    alignItems: "center",
    justifyContent: "center",
    ...shadows.hero,
  },
  label: {
    fontFamily: fonts.semibold,
    fontSize: 11,
    lineHeight: 16,
    marginTop: 2,
    color: colors.navInactive,
  },
});
