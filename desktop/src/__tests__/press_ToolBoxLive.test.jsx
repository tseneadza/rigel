// PRESS round 1 (live-view-v8 AC8): adversarial checks of the Live-view embed and its open-link filter.
import { describe, it, expect, vi, afterEach } from "vitest";
import { render, screen, act, cleanup } from "@testing-library/react";
import ToolBoxLive, { openRequest, toolboxBase, DEFAULT_TOOLBOX_BASE } from "../components/ToolBoxLive.jsx";

afterEach(() => {
  cleanup();
  vi.useRealTimers();
  vi.unstubAllGlobals();
});

const base = "http://127.0.0.1:8795";
const win = {};
const msg = (path, over = {}) => ({ source: win, origin: base, data: { type: "toolbox:open", path }, ...over });

describe("openRequest: whatever it accepts stays on ToolBox's origin", () => {
  const tricky = [
    "/%2F%2Fevil.com", "/%2f%2fevil.com", "/%5Cevil.com", "/..", "/../..//evil.com", "/./", "/\t", "/\tevil",
    "/\n//evil.com", "/\r", "/ ", "/ ", "/﻿", "/é", "/日本", "/@evil.com", "/:@evil.com",
    "/?next=//evil.com", "/#//evil.com", "/%00", "/%0a", "/x%20y", "/ ", "/　", "/\\/evil.com",
    "//", "///evil.com", "/∕∕evil.com", "/／／evil.com", "", "evil.com", "javascript:alert(1)",
  ];
  for (const path of tricky) {
    it(`path ${JSON.stringify(path)}`, () => {
      const out = openRequest(msg(path), win, base);
      if (out !== null) {
        expect(new URL(base + out).origin).toBe(base);
        expect(out.startsWith("/") && !out.startsWith("//")).toBe(true);
      }
    });
  }

  it("refuses whitespace and line breaks of every kind", () => {
    for (const path of ["/\t", "/a\nb", "/\r", "/ ", "/ ", "/ ", "/﻿", "/　", "/\v", "/\f"]) {
      expect(openRequest(msg(path), win, base)).toBeNull();
    }
  });

  it("refuses control characters, like the Rust check (toolbox_link.rs: c.is_control())", () => {
    for (const path of ["/\u0000", "/x\u0007", "/\u001b[2J", "/\u007f", "/\u0085", "/\u009b"]) {
      expect(openRequest(msg(path), win, base)).toBeNull();
    }
  });

  it("keeps the 300-character limit exact", () => {
    expect(openRequest(msg("/" + "a".repeat(299)), win, base)).toBe("/" + "a".repeat(299));
    expect(openRequest(msg("/" + "a".repeat(300)), win, base)).toBeNull();
  });

  it("refuses malformed data and lookalike origins", () => {
    const ok = { type: "toolbox:open", path: "/" };
    for (const data of [null, undefined, "toolbox:open", ["toolbox:open", "/"], { type: "toolbox:open" },
      { type: "toolbox:open", path: new String("/") }, { type: "TOOLBOX:OPEN", path: "/" }, { path: "/" }]) {
      expect(openRequest({ source: win, origin: base, data }, win, base)).toBeNull();
    }
    for (const origin of ["http://127.0.0.1:8796", "http://localhost:8795", "https://127.0.0.1:8795",
      "http://127.0.0.1:8795.evil.com", "null", "", base + "/"]) {
      expect(openRequest({ source: win, origin, data: ok }, win, base)).toBeNull();
    }
    expect(openRequest({ source: undefined, origin: base, data: ok }, undefined, base)).toBeNull();
    expect(openRequest({ source: win, origin: base, data: ok }, win, "not a url")).toBeNull();
  });

  it("checks the origin of the base, not the base string", () => {
    expect(openRequest(msg("/"), win, "http://127.0.0.1:8795/")).toBe("/");
    expect(openRequest(msg("/", { origin: "http://toolbox" }), win, "http://toolbox:80")).toBe("/");
  });
});

describe("toolboxBase", () => {
  it("normalizes odd inputs", () => {
    expect(toolboxBase("  http://127.0.0.1:8795/mcp/  ")).toBe("http://127.0.0.1:8795");
    expect(toolboxBase("http://127.0.0.1:8795///")).toBe("http://127.0.0.1:8795");
    expect(toolboxBase("")).toBe(DEFAULT_TOOLBOX_BASE);
    expect(toolboxBase("   ")).toBe(DEFAULT_TOOLBOX_BASE);
    expect(toolboxBase(null)).toBe(DEFAULT_TOOLBOX_BASE);
  });
});

describe("ToolBoxLive message listener lifecycle", () => {
  const data = { type: "toolbox:open", path: "/#settings" };

  it("ignores links while ToolBox is down and after unmount", async () => {
    vi.useFakeTimers();
    let up = true;
    const openLink = vi.fn().mockResolvedValue(undefined);
    const { unmount } = render(<ToolBoxLive baseUrl={base} probe={vi.fn(async () => up)} openLink={openLink} retryMs={1000} />);
    await act(async () => {});
    const frame = screen.getByTitle("ToolBox Live view");
    const src = frame.contentWindow;
    up = false;
    await act(async () => { vi.advanceTimersByTime(1000); });
    expect(screen.queryByTitle("ToolBox Live view")).toBeNull();
    await act(async () => {
      window.dispatchEvent(new MessageEvent("message", { data, origin: base, source: src }));
    });
    expect(openLink).not.toHaveBeenCalled();
    up = true;
    await act(async () => { vi.advanceTimersByTime(1000); });
    const fresh = screen.getByTitle("ToolBox Live view");
    // the old frame's window is not the new frame's: a message from it is refused
    if (src !== fresh.contentWindow) {
      await act(async () => {
        window.dispatchEvent(new MessageEvent("message", { data, origin: base, source: src }));
      });
      expect(openLink).not.toHaveBeenCalled();
    }
    const fresh_win = fresh.contentWindow;
    unmount();
    await act(async () => {
      window.dispatchEvent(new MessageEvent("message", { data, origin: base, source: fresh_win }));
    });
    expect(openLink).not.toHaveBeenCalled();
  });

  it("after the base changes, messages from the old origin are refused", async () => {
    const openLink = vi.fn().mockResolvedValue(undefined);
    const probe = vi.fn().mockResolvedValue(true);
    const { rerender } = render(<ToolBoxLive baseUrl={base} probe={probe} openLink={openLink} />);
    await screen.findByTitle("ToolBox Live view");
    rerender(<ToolBoxLive baseUrl="http://localhost:9000" probe={probe} openLink={openLink} />);
    const frame = await screen.findByTitle("ToolBox Live view");
    await act(async () => {});
    expect(frame).toHaveAttribute("src", "http://localhost:9000/live");
    await act(async () => {
      window.dispatchEvent(new MessageEvent("message", { data, origin: base, source: frame.contentWindow }));
    });
    expect(openLink).not.toHaveBeenCalled();
    await act(async () => {
      window.dispatchEvent(new MessageEvent("message", { data, origin: "http://localhost:9000", source: frame.contentWindow }));
    });
    expect(openLink).toHaveBeenCalledWith("http://localhost:9000", "/#settings");
  });

  it("a failing or throwing open command doesn't break the view", async () => {
    const openLink = vi.fn().mockRejectedValue(new Error("boom"));   // openInBrowser is async: it rejects, never throws
    render(<ToolBoxLive baseUrl={base} probe={vi.fn().mockResolvedValue(true)} openLink={openLink} />);
    const frame = await screen.findByTitle("ToolBox Live view");
    await act(async () => {
      window.dispatchEvent(new MessageEvent("message", { data, origin: base, source: frame.contentWindow }));
    });
    expect(openLink).toHaveBeenCalledTimes(1);
    expect(screen.getByTitle("ToolBox Live view")).toBeInTheDocument();
  });

  it("a probe that throws shows the message, not a blank or a crash", async () => {
    render(<ToolBoxLive baseUrl={base} probe={vi.fn().mockRejectedValue(new Error("x"))} />);
    expect(await screen.findByText("ToolBox isn't running")).toBeInTheDocument();
  });

  it("a slow first probe from an old base can't flip the state for the new base", async () => {
    let resolveOld;
    const probe = vi.fn((b) => (b === base ? new Promise((r) => { resolveOld = r; }) : Promise.resolve(false)));
    const { rerender } = render(<ToolBoxLive baseUrl={base} probe={probe} />);
    rerender(<ToolBoxLive baseUrl="http://localhost:9000" probe={probe} />);
    expect(await screen.findByText("ToolBox isn't running")).toBeInTheDocument();
    await act(async () => { resolveOld(true); });
    expect(screen.queryByTitle("ToolBox Live view")).toBeNull();
  });
});
