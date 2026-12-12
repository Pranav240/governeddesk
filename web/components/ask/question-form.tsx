import { Button } from "@/components/ui/button";
import { Label } from "@/components/ui/label";
import { Textarea } from "@/components/ui/textarea";
import { Notice } from "@/components/notice";
import { Send } from "lucide-react";

// The question box. The parent owns the state and the request.
export function QuestionForm({
  question,
  onChange,
  onSubmit,
  error,
  busy,
}: {
  question: string;
  onChange: (q: string) => void;
  onSubmit: (e: React.SubmitEvent<HTMLFormElement>) => void;
  error: string | null;
  busy: boolean;
}) {
  return (
    <form onSubmit={onSubmit} className="flex flex-col gap-4">
      <Label htmlFor="question" className="sr-only">
        Question
      </Label>
      <Textarea
        id="question"
        rows={4}
        maxLength={1000}
        value={question}
        onChange={(e) => onChange(e.target.value)}
        placeholder="How many days does a customer have to return an item?"
      />
      {error && <Notice tone="error">{error}</Notice>}
      <Button type="submit" disabled={busy} className="w-fit">
        <Send aria-hidden />
        {busy ? "Thinking..." : "Ask"}
      </Button>
    </form>
  );
}
