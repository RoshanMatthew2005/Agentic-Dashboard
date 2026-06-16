import { Activity, Minus, TrendingDown, TrendingUp } from "lucide-react";
import { CHART_COLORS } from "@/utils/colors";

interface KPICard {
  title: string;
  value: string;
  delta: string | number | null;
  deltaDirection: "up" | "down" | "flat" | null;
}

interface Props {
  cards: KPICard[];
  colorScheme: string[];
}

function normalizePercentageCardValue(title: string, value: string): string {
  const match = value.match(/^\s*([+-]?\d*\.?\d+)\s*%\s*$/);
  if (!match) return value;

  const numeric = Number(match[1]);
  if (!Number.isFinite(numeric)) return value;
  if (Math.abs(numeric) > 1) return value;

  const lowerTitle = title.toLowerCase();
  const isRateLike =
    lowerTitle.includes("rate") ||
    lowerTitle.includes("ratio") ||
    lowerTitle.includes("conversion");
  if (!isRateLike) return value;

  const scaled = numeric * 100;
  return Number.isInteger(scaled) ? `${scaled.toFixed(0)}%` : `${scaled.toFixed(1)}%`;
}

const DELTA_CONFIG = {
  up: {
    icon: TrendingUp,
    text: "text-emerald-600",
    bg: "bg-emerald-50",
    border: "border-emerald-100",
  },
  down: {
    icon: TrendingDown,
    text: "text-red-500",
    bg: "bg-red-50",
    border: "border-red-100",
  },
  flat: {
    icon: Minus,
    text: "text-gray-400",
    bg: "bg-gray-50",
    border: "border-gray-100",
  },
} as const;

/** Palette of accent gradient stops for each card position */
const ACCENT_GRADIENTS = [
  "from-blue-500 to-violet-500",
  "from-violet-500 to-purple-500",
  "from-emerald-500 to-teal-500",
  "from-amber-500 to-orange-500",
];

export function KPICardWidget({ cards, colorScheme }: Props) {
  const gridCols =
    cards.length === 1
      ? "grid-cols-1"
      : cards.length === 2
        ? "grid-cols-1 sm:grid-cols-2"
        : cards.length === 3
          ? "grid-cols-1 sm:grid-cols-3"
          : "grid-cols-1 sm:grid-cols-2 lg:grid-cols-4";

  return (
    <div className={`grid gap-4 ${gridCols}`}>
      {cards.map((card, i) => {
        const dir = card.deltaDirection ?? "flat";
        const config = DELTA_CONFIG[dir] ?? DELTA_CONFIG.flat;
        const Icon = config.icon;
        const displayValue = normalizePercentageCardValue(card.title, card.value);
        const accentGradient =
          ACCENT_GRADIENTS[i % ACCENT_GRADIENTS.length] ??
          ACCENT_GRADIENTS[0];
        const accentColor =
          (colorScheme.length > 0
            ? colorScheme[i % colorScheme.length]
            : undefined) ?? CHART_COLORS[i % CHART_COLORS.length];

        return (
          <div
            key={i}
            className="group relative flex flex-col overflow-hidden rounded-2xl border border-gray-100/80 bg-white shadow-sm transition-all duration-200 hover:border-gray-200 hover:shadow-md"
          >
            {/* Top gradient accent bar */}
            <div
              className={`h-1 w-full bg-gradient-to-r ${accentGradient} opacity-90`}
            />

            <div className="flex flex-1 flex-col gap-3 p-5">
              {/* Icon + title row */}
              <div className="flex items-start justify-between gap-2">
                <span className="text-xs font-semibold uppercase tracking-wider text-gray-400">
                  {card.title}
                </span>
                <div
                  className="flex h-8 w-8 shrink-0 items-center justify-center rounded-xl"
                  style={{ backgroundColor: `${accentColor}18` }}
                >
                  <Activity
                    className="h-4 w-4"
                    style={{ color: accentColor }}
                  />
                </div>
              </div>

              {/* Value */}
              <span className="text-3xl font-bold tracking-tight text-gray-900">
                {displayValue}
              </span>

              {/* Delta badge */}
              {card.delta != null && (
                <span
                  className={`inline-flex w-fit items-center gap-1.5 rounded-full border px-2.5 py-1 text-xs font-semibold ${config.bg} ${config.text} ${config.border}`}
                >
                  <Icon className="h-3 w-3" />
                  {card.delta}
                </span>
              )}
            </div>
          </div>
        );
      })}
    </div>
  );
}
