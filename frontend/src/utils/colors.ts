/**
 * Chart palette and UI colors — mirrors backend/models/widget.py DEFAULT_COLORS.
 */

export const CHART_COLORS = [
  "#3B82F6",
  "#10B981",
  "#F59E0B",
  "#EF4444",
  "#8B5CF6",
  "#EC4899",
  "#06B6D4",
  "#84CC16",
] as const;

export const SEVERITY_COLORS = {
  positive: "#10B981",
  negative: "#EF4444",
  neutral: "#6B7280",
  warning: "#F59E0B",
} as const;

export const SEVERITY_BG_COLORS = {
  positive: "#ECFDF5",
  negative: "#FEF2F2",
  neutral: "#F9FAFB",
  warning: "#FFFBEB",
} as const;

export const DELTA_COLORS = {
  up: "#10B981",
  down: "#EF4444",
  flat: "#6B7280",
} as const;

export const QUALITY_COLORS = {
  excellent: "#10B981",
  good: "#3B82F6",
  fair: "#F59E0B",
  poor: "#EF4444",
  empty: "#6B7280",
} as const;

export function getChartColors(count: number): string[] {
  const colors: string[] = [];
  for (let i = 0; i < count; i++) {
    colors.push(CHART_COLORS[i % CHART_COLORS.length]!);
  }
  return colors;
}

export function getSeverityColor(severity: string): string {
  return (
    SEVERITY_COLORS[severity as keyof typeof SEVERITY_COLORS] ??
    SEVERITY_COLORS.neutral
  );
}

export function getSeverityBgColor(severity: string): string {
  return (
    SEVERITY_BG_COLORS[severity as keyof typeof SEVERITY_BG_COLORS] ??
    SEVERITY_BG_COLORS.neutral
  );
}

export function getQualityColor(grade: string): string {
  return (
    QUALITY_COLORS[grade as keyof typeof QUALITY_COLORS] ?? QUALITY_COLORS.empty
  );
}
