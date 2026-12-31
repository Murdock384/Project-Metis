import { MaterialIcons } from "@expo/vector-icons";
import { ComponentProps } from "react";
import { ScheduledEvent } from "../types";
import { colors } from "./index";

export type IconName = ComponentProps<typeof MaterialIcons>["name"];

export const CATEGORIES = [
  "Study",
  "Work",
  "Health",
  "Creative",
  "Social",
  "Personal",
  "Errand",
  "Relaxation",
  "Other",
] as const;

export interface CategoryStyle {
  accent: string;
  tint: string;
  icon: IconName;
}

const FALLBACK: CategoryStyle = {
  accent: colors.secondary,
  tint: colors.surfaceContainer,
  icon: "event-note",
};

const STYLES: Record<string, CategoryStyle> = {
  study: { accent: colors.taskAccent, tint: colors.taskBlue, icon: "menu-book" },
  work: { accent: colors.primaryContainer, tint: colors.secondaryContainer, icon: "work-outline" },
  health: { accent: colors.habitAccent, tint: colors.habitGreen, icon: "directions-walk" },
  creative: { accent: colors.breakAccent, tint: colors.breakOrange, icon: "brush" },
  social: { accent: colors.activityAccent, tint: colors.activityPurple, icon: "groups" },
  personal: { accent: colors.secondary, tint: colors.surfaceContainer, icon: "person-outline" },
  errand: { accent: colors.travelSlate, tint: colors.surfaceContainer, icon: "shopping-bag" },
  relaxation: { accent: colors.habitAccent, tint: colors.habitGreen, icon: "self-improvement" },
};

/** Categories are free text on the backend, so unknown ones need a default. */
export function categoryStyle(category: string | null | undefined): CategoryStyle {
  return STYLES[(category ?? "").trim().toLowerCase()] ?? FALLBACK;
}

const TRIP: CategoryStyle = {
  accent: colors.travelSlate,
  tint: colors.surfaceContainer,
  icon: "directions-transit",
};

export function eventStyle(event: ScheduledEvent): CategoryStyle {
  return event.event_type === "transport" ? TRIP : categoryStyle(event.category);
}
