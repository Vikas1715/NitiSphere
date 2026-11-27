import { describe, expect, it } from "vitest";
import { fmtSize, parseBody, titleCase } from "./format";

describe("format utils", () => {
  it("parses report body markup", () => {
    const b = parseBody("Intro line\ncontinued\n\n### Head\n- one\n- two\n\nEnd");
    expect(b.map((x) => x.kind)).toEqual(["p", "h", "b", "b", "p"]);
    expect(b[0].text).toBe("Intro line continued");
  });
  it("formats", () => {
    expect(titleCase("in_review")).toBe("In Review");
    expect(fmtSize(2 * 1048576)).toBe("2.0 MB");
  });
});
