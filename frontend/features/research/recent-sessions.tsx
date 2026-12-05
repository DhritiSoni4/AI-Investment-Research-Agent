"use client";

import { ChevronRight } from "lucide-react";
import React from "react";
import { useQuery } from "@tanstack/react-query";
import { listSessions } from "@/lib/api";
import { shortDate } from "@/lib/format";

export function RecentSessions({ onOpen }: { onOpen: (id: string) => void }) {
  const { data, isError } = useQuery({ queryKey: ["sessions"], queryFn: listSessions, retry: false });
  return (
    <section aria-label="Recent research" className="rounded-xl border border-[#26324c] bg-[#11182b] p-5">
      <p className="text-sm font-semibold">Recent research</p>
      <ul className="mt-3 space-y-1.5">
        {(data ?? []).slice(0, 6).map((s) => (
          <li key={s.id}>
            <button onClick={() => onOpen(s.id)} className="flex w-full items-center gap-3 rounded-lg px-2 py-2 text-left text-sm hover:bg-white/5">
              <span className="min-w-0 flex-1 truncate">{s.query}</span>
              <span className="text-[11px] text-[#7f8fae]">{shortDate(s.created_at)}</span>
              <span className={`rounded-full px-2 py-0.5 text-[10px] ${s.status === "completed" ? "bg-teal-300/10 text-teal-200" : "bg-white/5 text-[#91a0bb]"}`}>{s.status.replace("_", " ")}</span>
              <ChevronRight size={14} className="text-[#51607c]" />
            </button>
          </li>
        ))}
        {isError && <li className="px-2 py-2 text-xs text-[#7f8fae]">History is unavailable while the API is offline.</li>}
        {data && data.length === 0 && <li className="px-2 py-2 text-xs text-[#7f8fae]">No research yet. Start with a company above.</li>}
      </ul>
    </section>
  );
}
