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

  it("shows a warning badge and disables every button while Touch ID is up", () => {
    const { container } = render(
      <ToolBoxApproval approvals={[approval({ status: "confirming", detail: "Waiting for Touch ID…" })]} voiceStatus="listening" />,
    );
    expect(screen.getByText("Waiting for Touch ID…")).toBeTruthy();
    expect(container.querySelector(".tb-confirming")).toBeTruthy();
    const buttons = container.querySelectorAll(".tb-btns button");
    expect(buttons.length).toBe(4);
    buttons.forEach((b) => expect(b.disabled).toBe(true));
    expect(screen.queryByText(/listening for your answer/)).toBeNull();
    fireEvent.click(screen.getByText("Approve"));
    expect(answerToolboxApproval).not.toHaveBeenCalled();
  });

  it("has no badge and live buttons while pending", () => {
    const { container } = render(<ToolBoxApproval approvals={[approval()]} />);
    expect(container.querySelector(".tb-confirming")).toBeNull();
    container.querySelectorAll(".tb-btns button").forEach((b) => expect(b.disabled).toBe(false));
  });

  it("hands a confirming answer to the app instead of treating it as a problem", async () => {
    answerToolboxApproval.mockResolvedValue({ id: "A1", status: "confirming", outcome: "confirming", detail: "Waiting for Touch ID…" });
    const onAnswered = vi.fn();
    render(<ToolBoxApproval approvals={[approval()]} onAnswered={onAnswered} />);
    fireEvent.click(screen.getByText("Approve"));
    await waitFor(() => expect(onAnswered).toHaveBeenCalledWith(expect.objectContaining({ status: "confirming" })));
  });

  it("shows the final outcome notice (Touch ID cancelled)", () => {
    render(<ToolBoxApproval approvals={[]} notice="Touch ID cancelled — not run." />);
    expect(screen.getByText("Touch ID cancelled — not run.")).toBeTruthy();
  });
  it("shows server and 'one of N concurrent calls' for an ambiguous approval, with no grant buttons", () => {
    const { container } = render(
      <ToolBoxApproval approvals={[approval({
        tool: "osa-system", target: "osa-system (one of 3 concurrent calls)", ambiguous: 3, grantable: true,
      })]} />,
    );
    const head = container.querySelector(".tb-card-hd").textContent;
    expect(head).toContain("osa-system (one of 3 concurrent calls)");
    expect(container.textContent).not.toMatch(/undefined|osa-system\.\s/);
    expect(screen.queryByText("Allow 5 min")).toBeNull();
    expect(screen.queryByText("Allow 10 min")).toBeNull();
    expect(screen.getByText("Approve")).toBeTruthy();
    expect(container.querySelector("[role=alertdialog]").getAttribute("aria-label"))
      .toBe("Approval needed: osa-system (one of 3 concurrent calls)");
  });

  it("an empty tool without ambiguity is still never shown as undefined or blank", () => {
    const { container } = render(<ToolBoxApproval approvals={[approval({ tool: "", target: "osa-system", grantable: false })]} />);
    expect(container.textContent).not.toMatch(/undefined/);
    expect(container.querySelector("[role=alertdialog]").getAttribute("aria-label")).toBe("Approval needed: osa-system");
  });

  it("a 429 keeps the card pending and shows 'Too many requests — try again in N seconds'", async () => {
    answerToolboxApproval.mockResolvedValue({
      id: "A1", status: "pending", outcome: "busy", retry_after: 7,
      detail: "Too many requests — try again in 7 seconds.",
    });
    const onAnswered = vi.fn();
    render(<ToolBoxApproval approvals={[approval()]} onAnswered={onAnswered} />);
    fireEvent.click(screen.getByText("Approve"));
    await screen.findByText("Too many requests — try again in 7 seconds.");
    expect(onAnswered).not.toHaveBeenCalled();
    expect(screen.getByText("Approve").disabled).toBe(false);   // still pending: can try again
  });
});
