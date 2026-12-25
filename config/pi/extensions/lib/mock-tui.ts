import { mock } from "bun:test";

// Bun shares module mocks across suites. Pi supplies the real terminal components at runtime.
mock.module("@earendil-works/pi-tui", () => ({
  visibleWidth: (text: string) => [...text].length,
  truncateToWidth: (text: string, width: number, ellipsis = "...") =>
    [...text].length <= width
      ? text
      : [...text].slice(0, width - [...ellipsis].length).join("") + ellipsis,
  Text: class {
    constructor(private text: string) {}
    render() {
      return this.text.split("\n");
    }
  },
}));
