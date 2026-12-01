import { describe, expect, it } from "vitest";

import { framesToSeconds, framesToTimecode } from "./timecode";

describe("framesToTimecode", () => {
  it("formats the timeline start as one hour", () => {
    expect(framesToTimecode(90000, 25)).toBe("01:00:00:00");
  });

  it("carries frames into seconds", () => {
    expect(framesToTimecode(90125, 25)).toBe("01:00:05:00");
    expect(framesToTimecode(24, 25)).toBe("00:00:00:24");
  });
});

describe("framesToSeconds", () => {
  it("shows one decimal", () => {
    expect(framesToSeconds(125, 25)).toBe("5.0 s");
  });
});
