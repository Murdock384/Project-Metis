import { TextStyle, ViewStyle } from "react-native";

/** Tokens from the Stitch "Metis Design System". */
export const colors = {
  primary: "#003434",
  primaryContainer: "#004d4d",
  onPrimary: "#ffffff",
  onPrimaryContainer: "#80bdbc",
  primaryFixedDim: "#94d1d1",
  secondary: "#406565",
  secondaryContainer: "#c2eaea",
  onSecondaryContainer: "#274d4d",
  tertiary: "#053523",
  tertiaryFixed: "#beedd2",

  background: "#f8faf9",
  backgroundAsh: "#f2f4f4",
  surface: "#ffffff",
  surfaceLow: "#f2f4f3",
  surfaceContainer: "#eceeed",
  surfaceHighest: "#e1e3e2",

  text: "#1a1c1e",
  textVariant: "#3f4848",
  textMuted: "#56707c",
  navInactive: "#7a8ba0",
  outline: "#6f7978",
  outlineVariant: "#bfc8c8",
  outlineSoft: "#e0e0e0",

  error: "#ba1a1a",
  errorContainer: "#ffdad6",
  onErrorContainer: "#93000a",

  travelSlate: "#475569",
  taskBlue: "#e3f2fd",
  taskAccent: "#1e88e5",
  habitGreen: "#e8f5e9",
  habitAccent: "#43a047",
  breakOrange: "#fff3e0",
  breakAccent: "#fb8c00",
  activityPurple: "#f3e5f5",
  activityAccent: "#8e24aa",
  tealTint: "#f0fdfa",
} as const;

export const fonts = {
  regular: "Manrope_400Regular",
  medium: "Manrope_500Medium",
  semibold: "Manrope_600SemiBold",
  bold: "Manrope_700Bold",
  extrabold: "Manrope_800ExtraBold",
} as const;

export const typography = {
  h1: { fontFamily: fonts.bold, fontSize: 28, lineHeight: 36, letterSpacing: -0.56 },
  h2: { fontFamily: fonts.semibold, fontSize: 22, lineHeight: 28 },
  h3: { fontFamily: fonts.semibold, fontSize: 18, lineHeight: 26 },
  bodyLg: { fontFamily: fonts.regular, fontSize: 18, lineHeight: 26 },
  body: { fontFamily: fonts.regular, fontSize: 16, lineHeight: 24 },
  bodyStrong: { fontFamily: fonts.semibold, fontSize: 16, lineHeight: 24 },
  label: { fontFamily: fonts.bold, fontSize: 12, lineHeight: 16, letterSpacing: 0.6 },
  caption: { fontFamily: fonts.medium, fontSize: 13, lineHeight: 18 },
} satisfies Record<string, TextStyle>;

export type TextVariant = keyof typeof typography;

export const spacing = {
  margin: 20,
  cardGap: 16,
  section: 24,
  component: 12,
  gutter: 12,
} as const;

export const radii = { sm: 4, md: 8, lg: 12, xl: 16, xxl: 24, full: 999 } as const;

export const shadows = {
  card: { boxShadow: "0px 4px 20px rgba(0, 0, 0, 0.04)" },
  hero: { boxShadow: "0px 8px 30px rgba(0, 52, 52, 0.15)" },
  nav: { boxShadow: "0px -4px 20px rgba(0, 0, 0, 0.05)" },
} satisfies Record<string, ViewStyle>;
