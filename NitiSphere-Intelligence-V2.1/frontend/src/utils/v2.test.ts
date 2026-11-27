import { describe, expect, it } from "vitest";
import { initials } from "../components/Avatar";
import data from "../help/articles.json";
import { lcFirst, splitMentions, timeAgo } from "./format";

describe("initials", () => {
  it("uses first and last name", () => expect(initials("Priya Rao Sharma")).toBe("PS"));
  it("falls back to email", () => expect(initials("", "rahul.k@example.com")).toBe("RK"));
  it("handles nothing", () => expect(initials()).toBe("?"));
});
describe("splitMentions", () => {
  it("marks only structured mentions", () => {
    const s = splitMentions("Hi @Priya Rao and @Other", [{ display: "Priya Rao" }]);
    expect(s.filter((x) => x.mention).map((x) => x.text)).toEqual(["@Priya Rao"]);
    expect(s.map((x) => x.text).join("")).toBe("Hi @Priya Rao and @Other");
  });
  it("returns plain text without mentions", () => expect(splitMentions("plain", [])).toEqual([{ text: "plain", mention: false }]));
});
describe("timeAgo", () => {
  const now = Date.parse("2026-01-01T12:00:00Z");
  it("formats minutes and hours", () => {
    expect(timeAgo("2026-01-01T11:55:00Z", now)).toBe("5 min ago");
    expect(timeAgo("2026-01-01T09:00:00Z", now)).toBe("3 h ago");
    expect(timeAgo("2026-01-01T11:59:50Z", now)).toBe("just now");
  });
});
describe("help centre content", () => {
  it("has 29 non-empty articles that never expand the abbreviation", () => {
    expect(data.articles).toHaveLength(29);
    for (const a of data.articles) {
      expect(a.body.length + a.steps.length + a.faq.length).toBeGreaterThan(0);
      expect(JSON.stringify(a)).not.toMatch(/regulat\w*\s+impact\s+(assessment|analysis)/i);
    }
    expect(new Set(data.articles.map((a) => a.id)).size).toBe(29);
  });
});
describe("lcFirst", () => {
  it("lowercases normal words but keeps acronyms", () => { expect(lcFirst("Completed the stage")).toBe("completed the stage"); expect(lcFirst("AI assessment finished")).toBe("AI assessment finished"); });
});
