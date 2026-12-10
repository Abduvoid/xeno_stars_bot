"use client";
import type { ReactNode } from "react";
import { AdminTabs, Forbidden } from "@/components/admin";
import { useAuth } from "@/hooks/useAuth";

/** UI gate only: every admin endpoint is independently protected by the backend (staff / superadmin). */
export default function AdminLayout({ children }: { children: ReactNode }) {
  const { profile } = useAuth();
  if (!profile?.is_staff) return <Forbidden />;
  return (
    <div>
      <div className="mb-3 flex items-baseline justify-between">
        <h1 className="font-display text-2xl font-bold">Admin panel</h1>
        <span className="text-xs text-white/45">{profile.is_superuser ? "Bosh admin" : "Moderator"}</span>
      </div>
      <AdminTabs />
      {children}
    </div>
  );
}
