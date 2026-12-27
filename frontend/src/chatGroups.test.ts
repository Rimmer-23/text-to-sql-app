import { describe, expect, it } from "vitest";

import { groupChatsByAge } from "./chatGroups";

const at = (...date: [number, number, number, number]) => ({
  id: date.join("-"),
  title: "",
  updated_at: new Date(...date).toISOString(),
});

describe("groupChatsByAge", () => {
  it("groups by calendar day, not by 24-hour periods", () => {
    const now = new Date(2026, 2, 10, 0, 30); // half past midnight
    const groups = groupChatsByAge(
      [at(2026, 2, 10, 0), at(2026, 2, 9, 23), at(2026, 2, 9, 1), at(2026, 2, 8, 23)].concat(
        at(2026, 2, 3, 12),
        at(2026, 2, 2, 12),
      ),
      now,
    );
    expect(groups.map(({ label, chats }) => [label, chats.length])).toEqual([
      ["Today", 1],
      ["Yesterday", 2],
      ["Previous 7 days", 2],
      ["Older", 1],
    ]);
  });

  it("treats a clock that runs ahead as today", () => {
    const [group] = groupChatsByAge([at(2026, 2, 11, 1)], new Date(2026, 2, 10, 23));
    expect(group!.label).toBe("Today");
  });
});
