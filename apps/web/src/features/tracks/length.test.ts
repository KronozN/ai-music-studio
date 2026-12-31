import { expect, it } from "vitest";

import { formatLength, parseLength } from "./length";

it.each([
  ["3:45", 225],
  [" 0:07 ", 7],
  ["225", 225],
  ["75:00", 4500],
  ["1440:00", 86_400],
])("reads %j as %i seconds", (text, seconds) => {
  expect(parseLength(text)).toBe(seconds);
});

it.each(["", "0", "0:00", "3:60", "3:5", "3:455", "-3", "3.5", "abc", "1440:01"])("refuses %j", (text) => {
  expect(parseLength(text)).toBeNull();
});

it("writes minutes and seconds", () => {
  expect([7, 225, 4500].map(formatLength)).toEqual(["0:07", "3:45", "75:00"]);
});
