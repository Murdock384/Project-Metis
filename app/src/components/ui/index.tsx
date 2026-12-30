import { MaterialIcons } from "@expo/vector-icons";
import { ReactNode, useRef } from "react";
import {
  ActivityIndicator,
  Pressable,
  ScrollView,
  StyleProp,
  StyleSheet,
  Switch,
  Text,
  TextInput,
  TextInputProps,
  TextProps,
  TextStyle,
  View,
  ViewStyle,
} from "react-native";
import { useSafeAreaInsets } from "react-native-safe-area-context";
import {
  colors,
  fonts,
  radii,
  shadows,
  spacing,
  TextVariant,
  typography,
} from "../../theme";
import { IconName } from "../../theme/categories";

export function AppText({
  variant = "body",
  color = colors.text,
  style,
  ...rest
}: TextProps & { variant?: TextVariant; color?: string }) {
  return <Text {...rest} style={[typography[variant], { color }, style]} />;
}

export function Icon({
  name,
  size = 24,
  color = colors.primary,
}: {
  name: IconName;
  size?: number;
  color?: string;
}) {
  return <MaterialIcons name={name} size={size} color={color} />;
}

export function Card({
  children,
  style,
}: {
  children: ReactNode;
  style?: StyleProp<ViewStyle>;
}) {
  return <View style={[styles.card, style]}>{children}</View>;
}

type ButtonVariant = "primary" | "outline" | "tonal" | "ghost" | "danger";

export function Button({
  label,
  onPress,
  variant = "primary",
  icon,
  loading = false,
  disabled = false,
  compact = false,
  style,
}: {
  label: string;
  onPress: () => void;
  variant?: ButtonVariant;
  icon?: IconName;
  loading?: boolean;
  disabled?: boolean;
  compact?: boolean;
  style?: StyleProp<ViewStyle>;
}) {
  const inactive = disabled || loading;
  const foreground = BUTTON_TEXT[variant];
  return (
    <Pressable
      accessibilityRole="button"
      accessibilityState={{ disabled: inactive, busy: loading }}
      onPress={onPress}
      disabled={inactive}
      style={({ pressed }) => [
        styles.button,
        compact && styles.buttonCompact,
        BUTTON_BOX[variant],
        (pressed || inactive) && styles.dimmed,
        style,
      ]}
    >
      {loading ? (
        <ActivityIndicator size="small" color={foreground} />
      ) : icon ? (
        <Icon name={icon} size={compact ? 18 : 20} color={foreground} />
      ) : null}
      <AppText
        variant={compact ? "caption" : "bodyStrong"}
        color={foreground}
        style={compact && { fontFamily: fonts.semibold }}
      >
        {label}
      </AppText>
    </Pressable>
  );
}

const BUTTON_TEXT: Record<ButtonVariant, string> = {
  primary: colors.onPrimary,
  outline: colors.text,
  tonal: colors.primary,
  ghost: colors.textMuted,
  danger: colors.onErrorContainer,
};

const BUTTON_BOX: Record<ButtonVariant, ViewStyle> = {
  primary: { backgroundColor: colors.primary },
  outline: {
    backgroundColor: colors.surface,
    borderWidth: 1,
    borderColor: colors.outlineVariant,
  },
  tonal: { backgroundColor: colors.surfaceLow },
  ghost: { backgroundColor: "transparent" },
  danger: { backgroundColor: colors.errorContainer },
};

export function IconButton({
  icon,
  label,
  onPress,
  color = colors.primaryContainer,
  style,
}: {
  icon: IconName;
  label: string;
  onPress: () => void;
  color?: string;
  style?: StyleProp<ViewStyle>;
}) {
  return (
    <Pressable
      accessibilityRole="button"
      accessibilityLabel={label}
      hitSlop={6}
      onPress={onPress}
      style={({ pressed }) => [styles.iconButton, pressed && styles.dimmed, style]}
    >
      <Icon name={icon} color={color} />
    </Pressable>
  );
}

export function Chip({
  label,
  selected = false,
  onPress,
  icon,
}: {
  label: string;
  selected?: boolean;
  onPress: () => void;
  icon?: IconName;
}) {
  const color = selected ? colors.onPrimary : colors.textVariant;
  return (
    <Pressable
      accessibilityRole="button"
      accessibilityState={{ selected }}
      onPress={onPress}
      style={[styles.chip, selected && styles.chipSelected]}
    >
      {icon ? <Icon name={icon} size={18} color={color} /> : null}
      <AppText variant="caption" color={color}>
        {label}
      </AppText>
    </Pressable>
  );
}

export function Segmented<T extends string | number>({
  options,
  value,
  onChange,
  style,
}: {
  options: readonly { value: T; label: string }[];
  value: T;
  onChange: (value: T) => void;
  style?: StyleProp<ViewStyle>;
}) {
  return (
    <View style={[styles.segmented, style]}>
      {options.map((option) => {
        const selected = option.value === value;
        return (
          <Pressable
            key={String(option.value)}
            accessibilityRole="button"
            accessibilityState={{ selected }}
            onPress={() => onChange(option.value)}
            style={[styles.segment, selected && styles.segmentSelected]}
          >
            <AppText
              variant="caption"
              color={selected ? colors.primary : colors.textMuted}
              style={selected && { fontFamily: fonts.bold }}
            >
              {option.label}
            </AppText>
          </Pressable>
        );
      })}
    </View>
  );
}

export function ProgressBar({
  value,
  color = colors.primary,
}: {
  value: number;
  color?: string;
}) {
  const percent = Math.max(0, Math.min(100, value));
  return (
    <View
      style={styles.progressTrack}
      accessibilityRole="progressbar"
      accessibilityValue={{ min: 0, max: 100, now: percent }}
    >
      <View
        style={[styles.progressFill, { width: `${percent}%`, backgroundColor: color }]}
      />
    </View>
  );
}

export function Badge({
  label,
  background = colors.surfaceContainer,
  color = colors.textVariant,
  style,
}: {
  label: string;
  background?: string;
  color?: string;
  style?: StyleProp<ViewStyle>;
}) {
  return (
    <View style={[styles.badge, { backgroundColor: background }, style]}>
      <Text style={[styles.badgeText, { color }]}>{label}</Text>
    </View>
  );
}

/** Marks anything on screen that does not come from the user's own data. */
export function SampleBadge({ style }: { style?: StyleProp<ViewStyle> }) {
  return (
    <Badge label="SAMPLE" background={colors.breakOrange} color="#8a4b00" style={style} />
  );
}

export function SampleNotice({ children }: { children: string }) {
  return (
    <View style={styles.sampleNotice}>
      <SampleBadge />
      <AppText variant="caption" color="#6b4a1c" style={styles.flex}>
        {children}
      </AppText>
    </View>
  );
}

export function Field({
  label,
  note,
  children,
}: {
  label: string;
  note?: string;
  children: ReactNode;
}) {
  return (
    <View style={styles.field}>
      <View style={styles.fieldHeader}>
        <AppText variant="caption" style={{ fontFamily: fonts.semibold }}>
          {label}
        </AppText>
        {note ? <Badge label={note} /> : null}
      </View>
      {children}
    </View>
  );
}

export function Input({ style, ...rest }: TextInputProps) {
  return (
    <TextInput
      placeholderTextColor={colors.outline}
      {...rest}
      style={[styles.input, rest.multiline && styles.inputMultiline, style]}
    />
  );
}

export function Toggle({
  value,
  onChange,
  label,
}: {
  value: boolean;
  onChange: (value: boolean) => void;
  label: string;
}) {
  return (
    <Switch
      accessibilityLabel={label}
      value={value}
      onValueChange={onChange}
      trackColor={{ true: colors.primary, false: colors.outlineVariant }}
      thumbColor={colors.surface}
      // react-native-web ignores thumbColor while the switch is on.
      {...({ activeThumbColor: colors.surface } as object)}
    />
  );
}

export function Stepper({
  label,
  value,
  onDecrease,
  onIncrease,
}: {
  label: string;
  value: string;
  onDecrease: () => void;
  onIncrease: () => void;
}) {
  return (
    <View style={styles.stepper}>
      <AppText variant="caption" color={colors.textMuted}>
        {label}
      </AppText>
      <View style={styles.stepperRow}>
        <IconButton
          icon="remove"
          label={`Decrease ${label}`}
          onPress={onDecrease}
          style={styles.stepperButton}
        />
        <AppText variant="bodyStrong" style={styles.stepperValue}>
          {value}
        </AppText>
        <IconButton
          icon="add"
          label={`Increase ${label}`}
          onPress={onIncrease}
          style={styles.stepperButton}
        />
      </View>
    </View>
  );
}

export function Message({
  tone = "info",
  children,
}: {
  tone?: "info" | "error";
  children: string;
}) {
  const isError = tone === "error";
  return (
    <View
      accessibilityLiveRegion="polite"
      style={[
        styles.message,
        { backgroundColor: isError ? colors.errorContainer : colors.secondaryContainer },
      ]}
    >
      <Icon
        name={isError ? "error-outline" : "info-outline"}
        size={20}
        color={isError ? colors.onErrorContainer : colors.onSecondaryContainer}
      />
      <AppText
        variant="caption"
        color={isError ? colors.onErrorContainer : colors.onSecondaryContainer}
        style={styles.flex}
      >
        {children}
      </AppText>
    </View>
  );
}

export function Screen({
  title,
  subtitle,
  left,
  right,
  footer,
  followContent = false,
  children,
}: {
  title: string;
  subtitle?: string;
  left?: ReactNode;
  right?: ReactNode;
  footer?: ReactNode;
  /** Scroll to the bottom as content is added, as a chat does. */
  followContent?: boolean;
  children: ReactNode;
}) {
  const insets = useSafeAreaInsets();
  const scroll = useRef<ScrollView>(null);
  return (
    <View style={styles.screen}>
      <View style={[styles.header, { paddingTop: insets.top + 12 }]}>
        <View style={styles.headerInner}>
          {left ?? (
            <View style={styles.avatar}>
              <Icon name="person-outline" size={20} />
            </View>
          )}
          <View style={styles.flex}>
            <Text style={styles.headerTitle} numberOfLines={1}>
              {title}
            </Text>
            {subtitle ? (
              <AppText variant="caption" color={colors.textMuted}>
                {subtitle}
              </AppText>
            ) : null}
          </View>
          {right}
        </View>
      </View>
      <ScrollView
        ref={scroll}
        onContentSizeChange={() => {
          if (followContent) scroll.current?.scrollToEnd({ animated: true });
        }}
        style={styles.flex}
        contentContainerStyle={styles.content}
        keyboardShouldPersistTaps="handled"
      >
        {children}
      </ScrollView>
      {footer ? (
        <View style={[styles.footer, { paddingBottom: insets.bottom + 12 }]}>
          <View style={styles.footerInner}>{footer}</View>
        </View>
      ) : null}
    </View>
  );
}

export const layout = StyleSheet.create({
  row: { flexDirection: "row", alignItems: "center", gap: spacing.gutter },
  between: {
    flexDirection: "row",
    alignItems: "center",
    justifyContent: "space-between",
    gap: spacing.gutter,
  },
  wrap: { flexDirection: "row", flexWrap: "wrap", gap: 8 },
  flex: { flex: 1 },
});

const column: ViewStyle = { width: "100%", maxWidth: 480, alignSelf: "center" };
const headerTitle: TextStyle = {
  fontFamily: fonts.extrabold,
  fontSize: 20,
  lineHeight: 28,
  color: colors.primaryContainer,
};

const styles = StyleSheet.create({
  flex: { flex: 1 },
  dimmed: { opacity: 0.6 },
  card: {
    backgroundColor: colors.surface,
    borderRadius: radii.lg,
    padding: 16,
    ...shadows.card,
  },
  button: {
    minHeight: 52,
    borderRadius: radii.full,
    paddingHorizontal: 20,
    flexDirection: "row",
    alignItems: "center",
    justifyContent: "center",
    gap: 8,
  },
  buttonCompact: { minHeight: 40, paddingHorizontal: 14, borderRadius: radii.md },
  iconButton: {
    width: 40,
    height: 40,
    borderRadius: radii.full,
    alignItems: "center",
    justifyContent: "center",
  },
  chip: {
    minHeight: 38,
    paddingHorizontal: 16,
    borderRadius: radii.full,
    borderWidth: 1,
    borderColor: colors.outlineVariant,
    backgroundColor: colors.surface,
    flexDirection: "row",
    alignItems: "center",
    gap: 6,
  },
  chipSelected: { backgroundColor: colors.primary, borderColor: colors.primary },
  segmented: {
    flexDirection: "row",
    backgroundColor: colors.surfaceContainer,
    borderRadius: radii.lg,
    padding: 4,
  },
  segment: {
    flex: 1,
    minHeight: 36,
    paddingHorizontal: 8,
    borderRadius: radii.md,
    alignItems: "center",
    justifyContent: "center",
  },
  segmentSelected: { backgroundColor: colors.surface, ...shadows.card },
  progressTrack: {
    height: 8,
    borderRadius: radii.full,
    backgroundColor: colors.surfaceHighest,
    overflow: "hidden",
  },
  progressFill: { height: 8, borderRadius: radii.full },
  badge: {
    alignSelf: "flex-start",
    borderRadius: radii.sm,
    paddingHorizontal: 7,
    paddingVertical: 2,
  },
  badgeText: { fontFamily: fonts.bold, fontSize: 10, lineHeight: 14, letterSpacing: 0.5 },
  sampleNotice: {
    flexDirection: "row",
    alignItems: "center",
    gap: 10,
    padding: 12,
    borderRadius: radii.lg,
    borderWidth: 1,
    borderStyle: "dashed",
    borderColor: "#e8c48f",
    backgroundColor: "#fffaf2",
  },
  field: { gap: 8 },
  fieldHeader: { flexDirection: "row", alignItems: "center", gap: 8 },
  input: {
    minHeight: 48,
    borderWidth: 1,
    borderColor: colors.outlineVariant,
    borderRadius: radii.lg,
    paddingHorizontal: 16,
    paddingVertical: 12,
    backgroundColor: colors.surface,
    fontFamily: fonts.regular,
    fontSize: 16,
    color: colors.text,
  },
  inputMultiline: { minHeight: 88, textAlignVertical: "top" },
  stepper: {
    flex: 1,
    alignItems: "center",
    gap: 4,
    padding: 10,
    borderRadius: radii.md,
    backgroundColor: colors.surfaceLow,
  },
  stepperRow: { flexDirection: "row", alignItems: "center" },
  stepperButton: { width: 32, height: 32 },
  stepperValue: { minWidth: 56, textAlign: "center" },
  message: {
    flexDirection: "row",
    alignItems: "center",
    gap: 10,
    padding: 12,
    borderRadius: radii.lg,
  },
  screen: { flex: 1, backgroundColor: colors.background },
  header: {
    backgroundColor: colors.backgroundAsh,
    paddingHorizontal: spacing.margin,
    paddingBottom: 12,
  },
  headerInner: { ...column, flexDirection: "row", alignItems: "center", gap: 12 },
  headerTitle,
  avatar: {
    width: 36,
    height: 36,
    borderRadius: radii.full,
    alignItems: "center",
    justifyContent: "center",
    backgroundColor: colors.surfaceHighest,
  },
  content: {
    ...column,
    padding: spacing.margin,
    paddingBottom: 40,
    gap: spacing.cardGap,
  },
  footer: {
    backgroundColor: colors.surface,
    paddingHorizontal: spacing.margin,
    paddingTop: 12,
    ...shadows.nav,
  },
  footerInner: { ...column, gap: 10 },
});
