import { useEffect, useRef } from "react";
import { AlertCircle } from "lucide-react";
import { InsightPanel } from "@/components/insights/InsightPanel";
import { ResponseText } from "@/components/query/ResponseText";
import { WidgetRenderer } from "@/components/widgets/WidgetRenderer";
import { useQueryStore } from "@/store/queryStore";
import type { ChatAssistantMessage, ChatMessage } from "@/types/api";

function UserBubble({ content }: { content: string }) {
  return (
    <div className="flex justify-end">
      <div className="max-w-[85%] rounded-2xl rounded-br-md bg-gradient-to-br from-blue-600 to-violet-600 px-4 py-2.5 text-sm leading-relaxed text-white shadow-sm">
        {content}
      </div>
    </div>
  );
}

function AssistantBlock({ msg }: { msg: ChatAssistantMessage }) {
  if (msg.kind === "error") {
    return (
      <div className="flex justify-start">
        <div className="flex max-w-[90%] gap-2 rounded-2xl border border-red-100 bg-red-50/90 px-4 py-3 text-sm text-red-800">
          <AlertCircle className="mt-0.5 h-4 w-4 shrink-0" />
          <span>{msg.error}</span>
        </div>
      </div>
    );
  }

  if (msg.kind === "history") {
    return (
      <div className="space-y-3">
        <ResponseText
          text={msg.text}
          qualitySummary={null}
          durationMs={0}
          showMeta={false}
        />
        {msg.widget_type && (
          <p className="rounded-lg border border-amber-100 bg-amber-50/80 px-3 py-2 text-xs text-amber-900">
            Saved reply included a{" "}
            <span className="font-medium">{msg.widget_type.replace(/_/g, " ")}</span>
            . Charts are not stored; ask again in this chat to regenerate the
            visualization.
          </p>
        )}
      </div>
    );
  }

  const { result } = msg;
  const widgetType = result.widget?.type ?? "data_table";
  const widgetSpec =
    result.widget?.spec &&
    typeof result.widget.spec === "object" &&
    !Array.isArray(result.widget.spec)
      ? (result.widget.spec as Record<string, unknown>)
      : {};
  const widgetTitle =
    typeof widgetSpec.title === "string" ? widgetSpec.title : "";
  const topApprovedAmountTable =
    widgetType === "data_table" &&
    /top\s*40/i.test(widgetTitle) &&
    /approved amount/i.test(widgetTitle);

  const widgetCard = (
    <div className="min-w-0 self-start rounded-2xl border border-gray-100/80 bg-white/90 p-4 shadow-sm backdrop-blur-sm">
      <WidgetRenderer
        key={result.run_id}
        type={widgetType}
        spec={widgetSpec}
        payload={result.widget?.payload ?? {}}
      />
    </div>
  );

  const insightCard = (
    <div className="w-full rounded-2xl border border-gray-100/80 bg-white/90 p-4 shadow-sm backdrop-blur-sm">
      <InsightPanel
        insights={result.insights ?? []}
        widgetType={widgetType}
      />
    </div>
  );

  return (
    <div className="animate-fade-in space-y-4">
      <ResponseText
        text={result.text}
        qualitySummary={result.quality_summary}
        durationMs={result.duration_ms}
      />
      {topApprovedAmountTable ? (
        <div className="space-y-4">
          {widgetCard}
          {insightCard}
        </div>
      ) : (
        <div className="grid grid-cols-1 items-start gap-4 lg:grid-cols-5">
          <div className="lg:col-span-3">{widgetCard}</div>
          <div className="lg:col-span-2">
            {insightCard}
          </div>
        </div>
      )}
    </div>
  );
}

export function ChatThread({ messages }: { messages: ChatMessage[] }) {
  const isLoading = useQueryStore((s) => s.isLoading);
  const bottomRef = useRef<HTMLDivElement>(null);

  useEffect(() => {
    bottomRef.current?.scrollIntoView({ behavior: "smooth" });
  }, [messages.length, isLoading]);

  return (
    <div className="space-y-6 pb-2">
      {messages.map((m) =>
        m.role === "user" ? (
          <UserBubble key={m.id} content={m.content} />
        ) : (
          <div key={m.id} className="flex justify-start">
            <div className="w-full max-w-full">
              <AssistantBlock msg={m} />
            </div>
          </div>
        ),
      )}
      <div ref={bottomRef} className="h-px w-full shrink-0" aria-hidden />
    </div>
  );
}
