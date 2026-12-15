"use client";
import { Check, Clock3, Copy, Link2, Send, ShoppingBag, UserPlus, Users } from "lucide-react";
import { useState } from "react";
import { GemStar, RewardArt } from "@/components/Art";
import { Avatar, ErrorState, Skeleton } from "@/components/ui";
import { useAsync } from "@/hooks/useAsync";
import { useToast } from "@/hooks/useToast";
import { api } from "@/services/api";
import { openLink, tap } from "@/services/telegram";
import type { Referrals } from "@/types";

const SHARE_TEXT = "RMR STARS — Stars, Premium va Gift'larni tez va qulay oling!";

// [left %, top %, size, rotation, twinkle delay]
const STARS = [[7, 13, 34, -14, 0], [80, 9, 42, 12, .9], [13, 37, 20, 10, 1.6], [84, 36, 22, -10, .4], [30, 6, 14, 18, 2.1], [71, 30, 12, -20, 1.2]];

function Hero({ goal }: { goal: number }) {
  return (
    <div className="shine enter relative overflow-hidden rounded-[28px] border border-white/[.1] px-5 pb-6 pt-5 text-center"
      style={{
        background: "radial-gradient(60% 46% at 50% 34%, rgba(245,176,46,.42) 0%, transparent 72%), radial-gradient(90% 70% at 0% 0%, rgba(88,70,255,.38) 0%, transparent 70%), radial-gradient(90% 70% at 100% 100%, rgba(190,40,255,.30) 0%, transparent 70%), linear-gradient(180deg, #120C33 0%, #1B0C3A 100%)",
        boxShadow: "inset 0 1px 0 rgba(255,255,255,.12), 0 24px 64px -18px rgba(0,0,0,.9)",
      }}>
      <div className="pointer-events-none absolute left-1/2 top-[34%] h-[460px] w-[460px] -translate-x-1/2 -translate-y-1/2"
        style={{
          background: "repeating-conic-gradient(rgba(255,214,120,.11) 0deg 7deg, transparent 7deg 20deg)",
          WebkitMaskImage: "radial-gradient(circle, #000 8%, transparent 62%)", maskImage: "radial-gradient(circle, #000 8%, transparent 62%)",
        }} />
      {STARS.map(([x, y, size, rot, delay]) => (
        <span key={`${x}-${y}`} className="absolute" style={{ left: `${x}%`, top: `${y}%`, transform: `rotate(${rot}deg)` }}>
          <span className={size < 18 ? "twinkle block" : "float block"} style={{ animationDelay: `-${delay}s` }}><GemStar size={size} /></span>
        </span>
      ))}
      <div className="relative z-[2]">
        <div className="pop mx-auto w-fit"><RewardArt size={138} className="float" /></div>
        <h1 className="mt-3 font-display text-[26px] font-extrabold leading-[1.12] tracking-tight">
          {goal} ta do&apos;st uchun<br /><span className="gold-text text-[34px]">gift oling!</span>
        </h1>
        <p className="mx-auto mt-2 max-w-[290px] text-[13px] leading-relaxed text-white/65">
          Do&apos;stlaringizni taklif qiling. Har {goal} tasi xarid qilganda sizga bitta Telegram gift yuboramiz
        </p>
      </div>
    </div>
  );
}

function Progress({ d }: { d: Referrals }) {
  const left = d.goal - d.progress;
  return (
    <div className="card enter enter-1 p-4">
      <div className="flex items-baseline justify-between">
        <p className="font-display text-[16px] font-bold">Keyingi sovg&apos;agacha</p>
        <p className="font-display text-[15px] font-bold"><span className="text-gold-400">{d.progress}</span><span className="text-white/40">/{d.goal}</span></p>
      </div>
      <div className="relative mt-4 flex items-center justify-between">
        <div className="absolute inset-x-5 h-1 rounded-full bg-white/[.08]" />
        <div className="absolute inset-x-5 h-1">
          <div className="h-full rounded-full" style={{ width: `${(d.progress / d.goal) * 100}%`, background: "linear-gradient(90deg,#A78BFA,#F5C451)" }} />
        </div>
        {Array.from({ length: d.goal }, (_, i) => {
          const done = i < d.progress;
          return (
            <span key={i} className={`relative flex h-10 w-10 items-center justify-center rounded-full border ${done ? "pop border-gold-200/60 text-ink-950" : "border-dashed border-white/20 bg-ink-800 text-white/35"}`}
              style={done ? { background: "linear-gradient(135deg,#FDE9A8,#F5C451 50%,#E5A91F)", boxShadow: "0 0 20px -4px rgba(245,196,81,.7)" } : undefined}>
              {done ? <Check className="h-5 w-5" strokeWidth={3} /> : <UserPlus className="h-[18px] w-[18px]" />}
            </span>
          );
        })}
        <span className="relative flex h-14 w-14 items-center justify-center rounded-2xl border border-electric-400/40"
          style={{ background: "linear-gradient(160deg,#3B1D78,#1B1240)", boxShadow: "0 0 24px -6px rgba(167,139,250,.75)" }}>
          <RewardArt size={42} />
        </span>
      </div>
      <p className="mt-3.5 text-[13px] text-white/60">Yana <b className="text-white">{left} ta do&apos;stingiz</b> xarid qilsa, gift sizniki</p>
      {d.rewards_pending > 0 && (
        <p className="mt-3 flex items-center gap-2 rounded-xl bg-gold-400/10 px-3 py-2.5 text-[12.5px] text-gold-200">
          <Clock3 className="h-4 w-4 shrink-0" />{d.rewards_pending} ta sovg&apos;angiz yuborilishini kutmoqda
        </p>
      )}
    </div>
  );
}

function Share({ link, onRetry }: { link: string; onRetry: () => void }) {
  const [copied, setCopied] = useState(false);
  const toast = useToast();
  if (!link) return <ErrorState text="Havolani olib bo'lmadi" onRetry={onRetry} />;
  const copy = async () => {
    try { await navigator.clipboard.writeText(link); setCopied(true); toast("ok", "Havola nusxalandi"); setTimeout(() => setCopied(false), 1800); }
    catch { toast("err", "Nusxalab bo'lmadi. Havolani bosib turib nusxalang."); }
  };
  return (
    <div className="card enter enter-2 p-4">
      <p className="flex items-center gap-2 font-display text-[16px] font-bold"><Link2 className="h-[18px] w-[18px] text-gold-400" />Sizning havolangiz</p>
      <div className="mt-3 flex items-center gap-2 rounded-2xl border border-white/10 bg-ink-950/70 py-1.5 pl-3.5 pr-1.5">
        <p className="min-w-0 flex-1 select-all truncate text-[13.5px] text-sky-100/85">{link.replace("https://", "")}</p>
        <button onClick={copy} aria-label="Havolani nusxalash" className="press flex h-11 w-11 shrink-0 items-center justify-center rounded-xl bg-white/[.08]">
          {copied ? <Check className="h-5 w-5 text-emerald-400" /> : <Copy className="h-[18px] w-[18px]" />}
        </button>
      </div>
      <button className="btn-primary mt-3 w-full"
        onClick={() => { tap(); openLink(`https://t.me/share/url?url=${encodeURIComponent(link)}&text=${encodeURIComponent(SHARE_TEXT)}`); }}>
        <Send className="h-[18px] w-[18px]" />Do&apos;stlarga yuborish
      </button>
    </div>
  );
}

const steps = (goal: number) => [
  { Icon: Send, title: "Havolani yuboring", text: "Do'stingiz botga birinchi marta shu havola orqali kirsin" },
  { Icon: ShoppingBag, title: "Do'stingiz xarid qilsin", text: "Stars, Gift yoki Premium: istalgan bitta xarid yetarli" },
  { Icon: Check, title: "Giftni qabul qiling", text: `${goal} ta do'st to'lganda bot giftni profilingizga yuboradi` },
];

export default function InvitePage() {
  const r = useAsync(() => api<Referrals>("/api/user/referrals/"));
  if (r.loading && !r.data) return <div className="space-y-3.5"><Skeleton className="h-[310px]" /><Skeleton className="h-40" /><Skeleton className="h-40" /></div>;
  if (!r.data) return <ErrorState text="Yuklanmadi" onRetry={r.reload} />;
  const d = r.data;
  return (
    <div className="space-y-3.5">
      <Hero goal={d.goal} />
      <Progress d={d} />
      <Share link={d.link} onRetry={r.reload} />

      <div className="enter enter-3 grid grid-cols-3 gap-2">
        {[["Taklif qilingan", d.invited, ""], ["Xarid qilgan", d.qualified, ""], ["Olingan gift", d.rewards_sent, "text-gold-400"]].map(([k, v, c]) => (
          <div key={k} className="rounded-2xl border border-white/[.06] bg-ink-900/90 px-1.5 py-3 text-center">
            <p className={`font-display text-[20px] font-bold leading-none ${c}`}>{v}</p>
            <p className="mt-1.5 text-[11px] text-white/50">{k}</p>
          </div>
        ))}
      </div>

      <div className="card enter enter-4 p-4">
        <p className="font-display text-[16px] font-bold">Qanday ishlaydi?</p>
        <ol className="mt-3.5 space-y-4">
          {steps(d.goal).map(({ Icon, title, text }) => (
            <li key={title} className="flex items-start gap-3">
              <span className="flex h-10 w-10 shrink-0 items-center justify-center rounded-xl bg-electric-400/[.13]"><Icon className="h-[18px] w-[18px] text-electric-300" /></span>
              <div><p className="text-[14.5px] font-semibold">{title}</p><p className="mt-0.5 text-[12.5px] leading-snug text-white/55">{text}</p></div>
            </li>
          ))}
        </ol>
      </div>

      <div className="card enter enter-4 p-4">
        <p className="flex items-center gap-2 font-display text-[16px] font-bold"><Users className="h-[18px] w-[18px] text-electric-300" />Do&apos;stlaringiz</p>
        {d.friends.length === 0 ? (
          <p className="mt-2 text-[13px] text-white/55">Hali hech kim qo&apos;shilmagan. Havolangizni birinchi do&apos;stingizga yuboring!</p>
        ) : (
          <ul className="mt-2 divide-y divide-white/[.06]">
            {d.friends.map((f, i) => (
              <li key={i} className="flex items-center gap-3 py-2.5">
                <Avatar name={f.name.replace(/^@/, "")} size={36} />
                <p className="min-w-0 flex-1 truncate text-[14px] font-medium">{f.name}</p>
                <span className={`shrink-0 rounded-full px-2.5 py-1 text-[11px] font-semibold ${f.qualified ? "bg-emerald-400/10 text-emerald-300" : "bg-amber-400/10 text-amber-300"}`}>
                  {f.qualified ? "Hisoblandi" : "Xarid kutilmoqda"}
                </span>
              </li>
            ))}
          </ul>
        )}
      </div>
    </div>
  );
}
