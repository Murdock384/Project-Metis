import {
  Manrope_400Regular,
  Manrope_500Medium,
  Manrope_600SemiBold,
  Manrope_700Bold,
  Manrope_800ExtraBold,
  useFonts,
} from "@expo-google-fonts/manrope";
import AsyncStorage from "@react-native-async-storage/async-storage";
import { DefaultTheme, NavigationContainer } from "@react-navigation/native";
import { createNativeStackNavigator } from "@react-navigation/native-stack";
import { QueryClient, QueryClientProvider } from "@tanstack/react-query";
import { StatusBar } from "expo-status-bar";
import { useEffect, useState } from "react";
import { ActivityIndicator, View } from "react-native";
import { SafeAreaProvider } from "react-native-safe-area-context";
import { AssistantProvider } from "./src/hooks/useAssistant";
import { Tabs } from "./src/navigation/Tabs";
import { RootStackParamList } from "./src/navigation/types";
import { AddTaskScreen } from "./src/screens/AddTaskScreen";
import { AssistantScreen } from "./src/screens/AssistantScreen";
import { HabitsScreen } from "./src/screens/HabitsScreen";
import { RecommendationsScreen } from "./src/screens/RecommendationsScreen";
import { ReviewChangesScreen } from "./src/screens/ReviewChangesScreen";
import { TaskDetailsScreen } from "./src/screens/TaskDetailsScreen";
import { WELCOME_SEEN_KEY, WelcomeScreen } from "./src/screens/WelcomeScreen";
import { colors } from "./src/theme";

const queryClient = new QueryClient();
const Stack = createNativeStackNavigator<RootStackParamList>();

const navigationTheme = {
  ...DefaultTheme,
  colors: {
    ...DefaultTheme.colors,
    primary: colors.primary,
    background: colors.background,
  },
};

export default function App() {
  const [fontsLoaded, fontError] = useFonts({
    Manrope_400Regular,
    Manrope_500Medium,
    Manrope_600SemiBold,
    Manrope_700Bold,
    Manrope_800ExtraBold,
  });
  const [welcomeSeen, setWelcomeSeen] = useState<boolean | null>(null);

  useEffect(() => {
    AsyncStorage.getItem(WELCOME_SEEN_KEY)
      .then((value) => setWelcomeSeen(value === "true"))
      .catch(() => setWelcomeSeen(false));
  }, []);

  if ((!fontsLoaded && !fontError) || welcomeSeen === null) {
    return (
      <View
        style={{
          flex: 1,
          alignItems: "center",
          justifyContent: "center",
          backgroundColor: colors.background,
        }}
      >
        <ActivityIndicator color={colors.primary} />
      </View>
    );
  }

  return (
    <SafeAreaProvider>
      <QueryClientProvider client={queryClient}>
        <AssistantProvider>
          <NavigationContainer
            theme={navigationTheme}
            documentTitle={{ formatter: () => "Metis" }}
          >
            <Stack.Navigator
              initialRouteName={welcomeSeen ? "Tabs" : "Welcome"}
              screenOptions={{ headerShown: false }}
            >
              <Stack.Screen name="Welcome" component={WelcomeScreen} />
              <Stack.Screen name="Tabs" component={Tabs} />
              <Stack.Screen
                name="AddTask"
                component={AddTaskScreen}
                options={{ presentation: "modal" }}
              />
              <Stack.Screen name="Assistant" component={AssistantScreen} />
              <Stack.Screen name="TaskDetails" component={TaskDetailsScreen} />
              <Stack.Screen name="Habits" component={HabitsScreen} />
              <Stack.Screen name="Recommendations" component={RecommendationsScreen} />
              <Stack.Screen name="ReviewChanges" component={ReviewChangesScreen} />
            </Stack.Navigator>
          </NavigationContainer>
        </AssistantProvider>
        <StatusBar style="dark" />
      </QueryClientProvider>
    </SafeAreaProvider>
  );
}
