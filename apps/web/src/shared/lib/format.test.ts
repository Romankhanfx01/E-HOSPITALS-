import { describe, expect, it } from "vitest";

import { formatDate, formatMoney, formatTime, shortId } from "./format";

describe("presentation helpers", () => {
  it("renders DD-MMM-YYYY in Asia/Karachi regardless of the runtime timezone", () => {
    expect(formatDate("2026-12-18T23:30:00Z")).toBe("19-Dec-2026");
    expect(formatDate("2026-01-05T02:10:00Z")).toBe("05-Jan-2026");
    expect(formatDate("not-a-date")).toBe("—");
  });

  it("shows Karachi wall-clock time with an AM/PM marker", () => {
    expect(formatTime("2026-12-18T05:45:00Z")).toMatch(/10:45\s?(AM|am)/);
  });

  it("formats money as fixed-precision PKR and never rounds through float arithmetic", () => {
    expect(formatMoney("1500.5")).toBe("PKR 1,500.50");
    expect(formatMoney(0)).toBe("PKR 0.00");
    expect(formatMoney("oops")).toBe("PKR —");
  });

  it("shortens UUIDs for the top bar", () => {
    expect(shortId("12345678-1111-1111-1111-111111111111")).toBe("12345678");
    expect(shortId("abc")).toBe("abc");
  });
});
