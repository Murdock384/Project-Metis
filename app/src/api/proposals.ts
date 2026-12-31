import { Proposal, ProposalOptionId } from "../types";
import { apiClient } from "./client";

/** Suggests a plan. The calendar doesn't change until it is approved. */
export async function previewPlan(): Promise<Proposal> {
  const { data } = await apiClient.post<Proposal>("/plans/preview");
  return data;
}

export async function approveProposal(
  id: number,
  optionId: ProposalOptionId,
): Promise<Proposal> {
  const { data } = await apiClient.post<Proposal>(`/proposals/${id}/approve`, {
    option_id: optionId,
  });
  return data;
}

export async function rejectProposal(id: number): Promise<Proposal> {
  const { data } = await apiClient.post<Proposal>(`/proposals/${id}/reject`);
  return data;
}
