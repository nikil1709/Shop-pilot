"use client";

import { useState } from "react";
import {
  Bot,
  Database,
  Lock,
  MessageSquareText,
  Send,
  Sparkles,
} from "lucide-react";

import { AppShell } from "@/components/layout/app-shell";
import { useShop } from "@/components/providers/shop-provider";
import {
  Badge,
  Button,
  Card,
  CardContent,
  CardHeader,
  ErrorBanner,
} from "@/components/ui/primitives";
import { shopPilotApi } from "@/lib/api";
import { UI_COPY } from "@/lib/i18n";
import type { CopilotResponse } from "@/types/api";

interface ChatMessage {
  id: string;
  role: "user" | "assistant";
  text: string;
  meta?: CopilotResponse;
}

const SUGGESTED_PROMPTS = [
  "Which products should I reorder today?",
  "How much can I spend today?",
  "Which products are approaching expiry?",
  "What changes if I reduce my budget?",
  "Which items are moving slowly?",
  "இந்த வாரம் என்ன பொருட்கள் வாங்க வேண்டும்?",
];

export default function CopilotPage() {
  const { activeShop, language } = useShop();
  const copy = UI_COPY[language];

  const [messages, setMessages] = useState<ChatMessage[]>([]);
  const [question, setQuestion] = useState("");
  const [askLang, setAskLang] = useState<"auto" | "en" | "ta">("auto");
  const [loading, setLoading] = useState(false);
  const [error, setError] = useState<string | null>(null);

  async function sendQuestion(text: string) {
    if (!activeShop || !text.trim() || loading) return;
    const trimmed = text.trim();
    const userMsg: ChatMessage = {
      id: `u-${Date.now()}`,
      role: "user",
      text: trimmed,
    };
    setMessages((prev) => [...prev, userMsg]);
    setQuestion("");
    setLoading(true);
    setError(null);

    try {
      const resp = await shopPilotApi.askCopilot(activeShop.id, {
        question: trimmed,
        language: askLang,
      });
      setMessages((prev) => [
        ...prev,
        {
          id: `a-${Date.now()}`,
          role: "assistant",
          text: resp.answer,
          meta: resp,
        },
      ]);
    } catch (err) {
      setError(
        err instanceof Error ? err.message : "Failed to reach AI Copilot.",
      );
    } finally {
      setLoading(false);
    }
  }

  return (
    <AppShell
      title="AI Business Copilot"
      subtitle="Read-only English & Tamil assistant backed by verified shop records"
      actions={
        <div className="flex items-center gap-2 text-xs">
          <Badge variant="emerald">
            <Lock className="h-3 w-3" />
            Read-Only Verified DB Mode
          </Badge>
          <select
            value={askLang}
            onChange={(e) =>
              setAskLang(e.target.value as "auto" | "en" | "ta")
            }
            className="h-8 rounded-md border border-[#D9D7CC] bg-[#FFFEFA] px-2.5 text-xs text-[#222923] dark:border-[#2C3B32] dark:bg-[#19251F] dark:text-[#F4F1E9]"
          >
            <option value="auto">Auto (EN / தமிழ்)</option>
            <option value="en">English</option>
            <option value="ta">தமிழ் (Tamil)</option>
          </select>
        </div>
      }
    >
      <div className="grid gap-6 lg:grid-cols-12">
        {/* Suggested Prompts */}
        <Card className="lg:col-span-4">
          <CardHeader>
            <div className="flex items-center gap-2">
              <Sparkles className="h-4 w-4 text-[#B58B64]" />
              <h2 className="font-editorial text-xl text-[#19251F] dark:text-[#F4F1E9]">
                Suggested Questions
              </h2>
            </div>
          </CardHeader>
          <CardContent className="space-y-2">
            {SUGGESTED_PROMPTS.map((prompt) => (
              <button
                key={prompt}
                type="button"
                onClick={() => void sendQuestion(prompt)}
                disabled={loading || !activeShop}
                className="flex w-full items-start gap-2.5 rounded-md border border-[#D9D7CC] bg-[#F4F1E9]/55 p-3 text-left text-xs font-medium text-[#222923] transition-colors hover:border-[#527464] hover:bg-[#F4F1E9] dark:border-[#2C3B32] dark:bg-[#121A16] dark:text-[#F4F1E9]"
              >
                <MessageSquareText className="mt-0.5 h-3.5 w-3.5 shrink-0 text-[#527464]" />
                <span>{prompt}</span>
              </button>
            ))}
          </CardContent>
        </Card>

        {/* Chat Thread */}
        <Card className="flex min-h-[540px] flex-col justify-between lg:col-span-8">
          <CardHeader>
            <div className="flex items-center gap-2">
              <Bot className="h-4 w-4 text-[#527464]" />
              <h2 className="font-editorial text-xl text-[#19251F] dark:text-[#F4F1E9]">
                {activeShop?.name ?? "Shop"} Copilot Thread
              </h2>
            </div>
            <Badge variant="copper">Adaption / Deterministic Grounded</Badge>
          </CardHeader>

          <CardContent className="flex flex-1 flex-col justify-between gap-4">
            {error && <ErrorBanner message={error} />}

            <div className="flex-1 space-y-4 overflow-y-auto pr-1">
              {messages.length === 0 ? (
                <div className="flex h-full flex-col items-center justify-center py-12 text-center">
                  <div className="flex h-11 w-11 items-center justify-center rounded-md bg-[#19251F] text-[#B58B64]">
                    <Bot className="h-5 w-5" />
                  </div>
                  <h3 className="mt-3 text-sm font-semibold text-[#19251F] dark:text-[#F4F1E9]">
                    Ask ShopPilot Copilot in English or Tamil
                  </h3>
                  <p className="mt-1 max-w-md text-xs text-[#68736B]">
                    Every answer cites verified inventory, expiry, sales, and
                    spendable budget records without modifying shop data.
                  </p>
                </div>
              ) : (
                messages.map((msg) => (
                  <div
                    key={msg.id}
                    className={`flex ${
                      msg.role === "user" ? "justify-end" : "justify-start"
                    }`}
                  >
                    <div
                      className={`max-w-[85%] rounded-lg px-4 py-3 text-xs leading-relaxed sm:text-sm ${
                        msg.role === "user"
                          ? "bg-[#19251F] text-[#FFFEFA]"
                          : "border border-[#D9D7CC] bg-[#F4F1E9]/65 text-[#222923] dark:border-[#2C3B32] dark:bg-[#121A16] dark:text-[#F4F1E9]"
                      }`}
                    >
                      <p>{msg.text}</p>
                      {msg.meta && (
                        <div className="mt-3 space-y-2 border-t border-[#D9D7CC] pt-2.5 text-[11px] dark:border-[#2C3B32]">
                          <div className="flex flex-wrap items-center gap-1.5">
                            <Badge variant="emerald">
                              lang: {msg.meta.language}
                            </Badge>
                            <Badge variant="copper">
                              provider: {msg.meta.provider}
                            </Badge>
                            <Badge variant="neutral">
                              <Database className="h-3 w-3" />
                              {msg.meta.facts_used.length} verified fact(s)
                            </Badge>
                          </div>
                          {msg.meta.facts_used.slice(0, 4).map((f, idx) => (
                            <div
                              key={idx}
                              className="text-[#68736B] dark:text-[#A6B2A9]"
                            >
                              • [{f.entity_type}] {f.fact}
                            </div>
                          ))}
                        </div>
                      )}
                    </div>
                  </div>
                ))
              )}
              {loading && (
                <div className="text-xs text-[#68736B]">
                  Verifying store snapshot and drafting answer...
                </div>
              )}
            </div>

            <form
              onSubmit={(e) => {
                e.preventDefault();
                void sendQuestion(question);
              }}
              className="flex gap-2 border-t border-[#D9D7CC] pt-3 dark:border-[#2C3B32]"
            >
              <input
                value={question}
                onChange={(e) => setQuestion(e.target.value)}
                placeholder={copy.askCopilotPlaceholder}
                className="h-10 flex-1 rounded-md border border-[#D9D7CC] bg-[#FFFEFA] px-3.5 text-xs text-[#222923] focus:border-[#527464] focus:outline-none dark:border-[#2C3B32] dark:bg-[#121A16] dark:text-[#F4F1E9] sm:text-sm"
              />
              <Button
                type="submit"
                variant="emerald"
                disabled={loading || !question.trim() || !activeShop}
              >
                <Send className="h-4 w-4" />
                Ask
              </Button>
            </form>
          </CardContent>
        </Card>
      </div>
    </AppShell>
  );
}
