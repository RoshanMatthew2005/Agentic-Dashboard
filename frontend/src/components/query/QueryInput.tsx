import {
  useCallback,
  useEffect,
  useRef,
  useState,
  type KeyboardEvent,
} from "react";
import { Loader2, Send } from "lucide-react";
import { useQueryStore } from "@/store/queryStore";

const MAX_CHARS = 2000;

const EXAMPLE_PROMPTS = [
  "How many loan applications by product type?",
  "Show disbursement trends for 2025",
  "What is the average risk score by category?",
  "Top 5 branches by disbursement amount",
];

export function QueryInput() {
  const { isLoading, messages, submitQuery, prompt: storePrompt } =
    useQueryStore();
  const [input, setInput] = useState("");
  const textareaRef = useRef<HTMLTextAreaElement>(null);

  // Sync textarea with externally-set prompt (e.g. follow-up chip or re-run click)
  useEffect(() => {
    if (storePrompt !== "") {
      setInput(storePrompt);
      textareaRef.current?.focus();
    }
  }, [storePrompt]);

  const adjustHeight = useCallback(() => {
    const el = textareaRef.current;
    if (!el) return;
    el.style.height = "auto";
    el.style.height = `${Math.min(el.scrollHeight, 160)}px`;
  }, []);

  useEffect(() => {
    adjustHeight();
  }, [input, adjustHeight]);

  const handleSubmit = useCallback(() => {
    const trimmed = input.trim();
    if (!trimmed || trimmed.length > MAX_CHARS || isLoading) return;
    submitQuery(trimmed);
    setInput("");
  }, [input, isLoading, submitQuery]);

  const handleKeyDown = useCallback(
    (e: KeyboardEvent<HTMLTextAreaElement>) => {
      if (e.key === "Enter" && !e.shiftKey) {
        e.preventDefault();
        handleSubmit();
      }
    },
    [handleSubmit],
  );

  const handleChipClick = useCallback((text: string) => {
    setInput(text);
    textareaRef.current?.focus();
  }, []);

  const charCount = input.length;
  const isOverLimit = charCount > MAX_CHARS;
  const canSubmit = input.trim().length > 0 && !isOverLimit && !isLoading;

  return (
    <div className="space-y-3">
      <div
        className={`relative flex items-end gap-2 rounded-2xl border bg-white p-3 shadow-sm transition-all duration-200 ${
          isOverLimit
            ? "border-red-300 shadow-red-100 ring-2 ring-red-200/50"
            : "border-gray-200 focus-within:border-blue-300 focus-within:shadow-blue-100/80 focus-within:ring-2 focus-within:ring-blue-200/50"
        }`}
      >
        <textarea
          ref={textareaRef}
          value={input}
          onChange={(e) => setInput(e.target.value)}
          onKeyDown={handleKeyDown}
          placeholder="Ask a question about your loan data..."
          disabled={isLoading}
          rows={1}
          className="max-h-40 min-h-[40px] flex-1 resize-none bg-transparent text-sm text-gray-900 placeholder:text-gray-400 focus:outline-none disabled:cursor-not-allowed disabled:opacity-50"
        />

        <div className="flex shrink-0 items-center gap-2">
          <span
            className={`text-xs tabular-nums ${
              isOverLimit ? "font-medium text-red-500" : "text-gray-400"
            }`}
          >
            {charCount > 0 && `${charCount}/${MAX_CHARS}`}
          </span>

          <button
            type="button"
            onClick={handleSubmit}
            disabled={!canSubmit}
            className="flex h-9 w-9 items-center justify-center rounded-xl bg-gradient-to-r from-blue-600 to-violet-600 text-white shadow-sm transition-all duration-200 hover:shadow-md hover:shadow-blue-500/25 active:scale-95 disabled:cursor-not-allowed disabled:opacity-40 disabled:shadow-none"
            title="Send query (Enter)"
          >
            {isLoading ? (
              <Loader2 className="h-4 w-4 animate-spin" />
            ) : (
              <Send className="h-4 w-4" />
            )}
          </button>
        </div>
      </div>

      {messages.length === 0 && input.length === 0 && !isLoading && (
        <div className="space-y-2">
          <div className="flex flex-wrap gap-2">
            {EXAMPLE_PROMPTS.map((prompt) => (
              <button
                type="button"
                key={prompt}
                onClick={() => handleChipClick(prompt)}
                className="rounded-full border border-gray-200 bg-white px-3 py-1.5 text-xs text-gray-600 transition-all duration-200 hover:border-blue-200 hover:bg-blue-50 hover:text-blue-700"
              >
                {prompt}
              </button>
            ))}
          </div>
          <p className="pl-1 text-[11px] text-gray-400">
            Press <kbd className="rounded bg-gray-100 px-1 py-0.5 font-mono text-[10px] text-gray-500">Enter</kbd> to send
            &nbsp;·&nbsp;
            <kbd className="rounded bg-gray-100 px-1 py-0.5 font-mono text-[10px] text-gray-500">Shift+Enter</kbd> for new line
          </p>
        </div>
      )}
    </div>
  );
}
