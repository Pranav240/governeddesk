"use client";

import { apiPost } from "@/lib/api";
import { Button } from "@/components/ui/button";
import { Notice } from "@/components/notice";
import { useRouter } from "next/navigation";
import { useState } from "react";

// Upgrade phase 5: plan and payment, Razorpay TEST mode (no real money). The API creates the order,
// Razorpay Checkout takes the test payment, then the API checks Razorpay's signature and the payment
// before the plan changes. The page never decides the plan itself.

type Order = { order_id: string; amount: number; currency: string; key_id: string };
type CheckoutResponse = { razorpay_order_id: string; razorpay_payment_id: string; razorpay_signature: string };
type RazorpayCtor = new (options: Record<string, unknown>) => { open: () => void };

const CHECKOUT_JS = "https://checkout.razorpay.com/v1/checkout.js";

function loadCheckout(): Promise<RazorpayCtor> {
  const w = window as unknown as { Razorpay?: RazorpayCtor };
  if (w.Razorpay) return Promise.resolve(w.Razorpay);
  return new Promise((resolve, reject) => {
    const s = document.createElement("script");
    s.src = CHECKOUT_JS;
    s.onload = () => (w.Razorpay ? resolve(w.Razorpay) : reject(new Error("Razorpay Checkout did not load.")));
    s.onerror = () => reject(new Error("Cannot load Razorpay Checkout."));
    document.body.appendChild(s);
  });
}

export function PlanPanel({
  companyId,
  plan,
  limits,
}: {
  companyId: string;
  plan: string;
  limits: { plan: string; daily_usd: number; price_paise: number }[];
}) {
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState<string | null>(null);
  const [done, setDone] = useState<string | null>(null);
  const router = useRouter();
  const pro = limits.find((l) => l.plan === "pro");
  const current = limits.find((l) => l.plan === plan);

  const upgrade = async () => {
    setBusy(true);
    setError(null);
    setDone(null);
    try {
      const [order, Razorpay] = await Promise.all([
        apiPost<Order>("/billing/checkout", { company_id: companyId }),
        loadCheckout(),
      ]);
      new Razorpay({
        key: order.key_id,
        amount: order.amount,
        currency: order.currency,
        order_id: order.order_id,
        name: "GovernedDesk",
        description: "Pro plan (test mode)",
        handler: async (r: CheckoutResponse) => {
          try {
            const res = await apiPost<{ result: string; plan: string }>("/billing/verify", { company_id: companyId, ...r });
            setDone(`Payment checked: ${res.result}. Plan is now ${res.plan}.`);
            router.refresh();
          } catch (e) {
            setError(e instanceof Error ? e.message : "Could not check the payment.");
          } finally {
            setBusy(false);
          }
        },
        modal: { ondismiss: () => setBusy(false) },
      }).open();
    } catch (e) {
      setError(e instanceof Error ? e.message : "Could not start checkout.");
      setBusy(false);
    }
  };

  const downgrade = async () => {
    setBusy(true);
    setError(null);
    setDone(null);
    try {
      await apiPost("/billing/downgrade", { company_id: companyId });
      setDone("Plan is now free.");
      router.refresh();
    } catch (e) {
      setError(e instanceof Error ? e.message : "Could not change the plan.");
    } finally {
      setBusy(false);
    }
  };

  return (
    <div className="flex flex-col gap-4">
      <p className="text-sm">
        Current plan: <span className="font-semibold text-heading">{plan}</span>
        {current && <> (model spend up to ${Number(current.daily_usd).toFixed(2)} per day for the whole company)</>}
      </p>
      <Notice>Test mode: no real money moves. Use Razorpay&apos;s test card or UPI ID (success@razorpay).</Notice>
      {error && <Notice tone="error">{error}</Notice>}
      {done && <Notice tone="success">{done}</Notice>}
      {plan === "free" && pro ? (
        <Button type="button" onClick={upgrade} disabled={busy} className="w-fit">
          {busy ? "Opening checkout..." : `Upgrade to Pro: ₹${pro.price_paise / 100} (test)`}
        </Button>
      ) : (
        <Button type="button" variant="outline" onClick={downgrade} disabled={busy} className="w-fit">
          {busy ? "Saving..." : "Move back to Free"}
        </Button>
      )}
    </div>
  );
}
