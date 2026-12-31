import { NavigatorScreenParams } from "@react-navigation/native";

export type TabParamList = {
  Today: undefined;
  /** `date` opens the planner on that day. */
  Planner: { date: string } | undefined;
  AddTab: undefined;
  Insights: undefined;
  Profile: undefined;
};

export interface AddTaskPrefill {
  title?: string;
  category?: string;
  minutes?: number;
  /** Local ISO time. When present the form opens in "fixed time" mode. */
  start?: string;
}

export type RootStackParamList = {
  Welcome: undefined;
  Tabs: NavigatorScreenParams<TabParamList> | undefined;
  AddTask: { prefill?: AddTaskPrefill; taskId?: number; eventId?: number } | undefined;
  Assistant: undefined;
  TaskDetails: { eventId: number };
  Habits: undefined;
  Recommendations: undefined;
  ReviewChanges: undefined;
};

declare global {
  namespace ReactNavigation {
    interface RootParamList extends RootStackParamList {}
  }
}
