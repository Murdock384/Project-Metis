import { apiClient } from "./client";
import { UserPreference, UserPreferenceUpdate } from "../types";

export async function fetchPreferences(): Promise<UserPreference> {
  const { data } = await apiClient.get<UserPreference>("/preferences");
  return data;
}

export async function updatePreferences(
  payload: UserPreferenceUpdate,
): Promise<UserPreference> {
  const { data } = await apiClient.patch<UserPreference>("/preferences", payload);
  return data;
}
