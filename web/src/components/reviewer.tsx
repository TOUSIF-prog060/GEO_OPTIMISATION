"use client";

import { UserCheck } from "lucide-react";

import { useAuth } from "@/components/auth";

/**
 * Who approvals are recorded against: the signed-in person. Empty for viewers, so approve
 * buttons stay disabled for them (the API refuses them too). The setter is kept so views
 * written for typed initials keep working; it does nothing now.
 */
export function useReviewer() {
  const { me, workspace } = useAuth();
  const canApprove = workspace && workspace.role !== "viewer";
  const reviewer = canApprove ? (me?.user.email ?? "") : "";
  const update = (v: string) => void v;
  return [reviewer, update] as const;
}

export function ReviewerField({ value }: { value: string; onChange?: (v: string) => void }) {
  return (
    <p className="flex items-center gap-2 text-sm text-muted-foreground">
      <UserCheck className="size-4" />
      {value ? (
        <span>
          Approvals are recorded as <span className="font-medium text-foreground">{value}</span>
        </span>
      ) : (
        <span>Viewers can look but not approve. Ask an owner for the editor role.</span>
      )}
    </p>
  );
}
