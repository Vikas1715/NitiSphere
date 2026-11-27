import { describe, expect, it } from "vitest";
import { errorMessage } from "./api";

describe("errorMessage", () => {
  it("handles string, validation and server errors", () => {
    expect(errorMessage({ detail: "Nope" }, 403)).toBe("Nope");
    expect(errorMessage({ detail: [{ loc: ["body", "title"], msg: "too short" }] }, 422)).toBe("title: too short");
    expect(errorMessage(null, 500)).toMatch(/saved work is safe/);
    expect(errorMessage(null, 429)).toMatch(/Too many/);
  });
});
