import { describe, it, expect, vi, beforeEach } from "vitest";
import { render, screen, fireEvent, waitFor } from "@testing-library/react";

vi.mock("../api.js", () => ({ answerToolboxApproval: vi.fn() }));

import { answerToolboxApproval } from "../api.js";
import ToolBoxApproval from "../components/ToolBoxApproval.jsx";

const MSG = "Send email?\nTo: bob@example.com\nSubject: <b>hi</b>\nLine three\nLine four\nLine five\nLine six";
const approval = (over = {}) => ({
  id: "A1", tool: "osa-system.send_email", server: "osa-system", message: MSG, spoken: "x",
  status: "pending", remote: true, grantable: true, deadline: null, ...over,
});

beforeEach(() => vi.clearAllMocks());

describe("ToolBoxApproval (channel approvals)", () => {
  it("shows ToolBox's exact text, untrimmed and as text", () => {
    const { container } = render(<ToolBoxApproval approvals={[approval()]} />);
    expect(container.querySelector("pre").textContent).toBe(MSG);
    expect(container.querySelector("b")).toBeNull();
  });

  it("offers Allow 5/10 min only when grantable", () => {
    const { rerender } = render(<ToolBoxApproval approvals={[approval()]} />);
    expect(screen.getByText("Allow 5 min")).toBeTruthy();
    rerender(<ToolBoxApproval approvals={[approval({ grantable: false })]} />);
    expect(screen.queryByText("Allow 5 min")).toBeNull();
  });

  it("sends the grant with the click answer", async () => {
    answerToolboxApproval.mockResolvedValue({ id: "A1", status: "approved", outcome: "ok" });
    const onAnswered = vi.fn();
    render(<ToolBoxApproval approvals={[approval()]} onAnswered={onAnswered} />);
    fireEvent.click(screen.getByText("Allow 10 min"));
    await waitFor(() => expect(onAnswered).toHaveBeenCalled());
    expect(answerToolboxApproval).toHaveBeenCalledWith("A1", "approve", "click", 10);
  });

  it("keeps the card and says why when ToolBox didn't take the answer", async () => {
    answerToolboxApproval.mockResolvedValue({ id: "A1", status: "pending", outcome: "error", detail: "Couldn't reach ToolBox" });
    const onAnswered = vi.fn();
    render(<ToolBoxApproval approvals={[approval()]} onAnswered={onAnswered} />);
    fireEvent.click(screen.getByText("Approve"));
    await screen.findByText("Couldn't reach ToolBox");
    expect(onAnswered).not.toHaveBeenCalled();
  });

  it("shows a notice with no card (resolved elsewhere / too late)", () => {
    render(<ToolBoxApproval approvals={[]} notice="Answered on the ToolBox dashboard." />);
    expect(screen.getByText("Answered on the ToolBox dashboard.")).toBeTruthy();
  });

  it("counts down to the deadline", () => {
    render(<ToolBoxApproval approvals={[approval({ deadline: Date.now() / 1000 + 30 })]} />);
    expect(screen.getByText(/\d+s left/)).toBeTruthy();
  });
});
