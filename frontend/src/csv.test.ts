import { describe, expect, it } from "vitest";

import { toCsv } from "./csv";

describe("toCsv", () => {
  it("writes a header and one line per row, with NULL as an empty cell", () => {
    expect(
      toCsv(
        ["city", "total"],
        [
          ["Brno", 310.25],
          ["Prague", null],
        ],
      ),
    ).toBe("city,total\r\nBrno,310.25\r\nPrague,\r\n");
  });

  it("quotes commas, quotes and line breaks", () => {
    expect(toCsv(['a,"b"'], [["one\ntwo"], ["plain text"]])).toBe(
      '"a,""b"""\r\n"one\ntwo"\r\nplain text\r\n',
    );
  });
});
