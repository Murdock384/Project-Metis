/**
 * Placeholder content for features that have no backend yet. Every place that
 * renders something from this file must also render a SampleBadge/SampleNotice.
 */
import { ImageSourcePropType } from "react-native";
import { IconName } from "../theme/categories";

export const sampleBalance = 78;

export const sampleTravel = {
  title: "Commute to Office",
  time: "08:00",
  leaveBy: "16:20",
  minutes: 35,
  mode: "Train",
};

export const sampleStreak = { name: "Read 10 pages", days: 5 };

export interface SampleHabit {
  id: string;
  name: string;
  icon: IconName;
  streak: number;
  weekDone: number;
  doneToday: boolean;
}

export const sampleHabits: SampleHabit[] = [
  { id: "hydration", name: "Hydration", icon: "water-drop", streak: 3, weekDone: 3, doneToday: false },
  { id: "meditation", name: "Morning Meditation", icon: "self-improvement", streak: 14, weekDone: 4, doneToday: true },
  { id: "walk", name: "Evening Walk", icon: "directions-walk", streak: 0, weekDone: 0, doneToday: false },
];

export const sampleHabitSummary = {
  done: 18,
  goal: 24,
  longestName: "Meditation",
  longestDays: 14,
};

export type RecommendationFilter = "now" | "short" | "health" | "creative";

export interface SampleRecommendation {
  id: string;
  title: string;
  category: string;
  minutes: number;
  reason: string;
  image: ImageSourcePropType;
}

export const sampleRecommendations: SampleRecommendation[] = [
  {
    id: "walk",
    title: "Mindful Walk",
    category: "Health",
    minutes: 20,
    reason: "Recommended because you have a 45-minute free gap before your next meeting.",
    image: require("../../assets/stitch/recommendations-1.png"),
  },
  {
    id: "sketch",
    title: "Quick Sketch Session",
    category: "Creative",
    minutes: 15,
    reason: "Recommended to break up your sustained screen time this afternoon.",
    image: require("../../assets/stitch/recommendations-2.png"),
  },
];

export const sampleInsights = {
  completion: 72,
  stability: 8.5,
  categories: [
    { name: "Deep Work", percent: 80, color: "#003434" },
    { name: "Wellness", percent: 65, color: "#7fcaca" },
    { name: "Admin", percent: 40, color: "#8fd3ae" },
  ],
  pattern:
    "You were more consistent on days with scheduled travel blocks. Planning transit time seems to protect your energy.",
};

export interface SampleChange {
  time: string;
  title: string;
  icon: IconName;
  tag?: "NEW" | "MOVED";
  tone: "task" | "focus" | "break";
}

export const sampleReview = {
  why: "Adding the Team Sync at 14:00 created a conflict. To keep your day balanced, Deep Work was shifted to later in the afternoon, and your scheduled break was adjusted.",
  before: [
    { time: "14:00 - 15:30", title: "Deep Work" },
    { time: "15:30 - 16:00", title: "Break" },
  ],
  after: [
    { time: "14:00 - 15:00", title: "Team Sync", icon: "groups", tag: "NEW", tone: "task" },
    { time: "15:00 - 16:30", title: "Deep Work", icon: "psychology", tag: "MOVED", tone: "focus" },
    { time: "16:30 - 17:00", title: "Break", icon: "free-breakfast", tone: "break" },
  ] as SampleChange[],
};

export const sampleLocations: { name: string; address: string; icon: IconName }[] = [
  { name: "Home", address: "420 Paper St", icon: "home" },
  { name: "University", address: "Main campus", icon: "school" },
  { name: "Gym", address: "Downtown Center, Level 2", icon: "fitness-center" },
];
