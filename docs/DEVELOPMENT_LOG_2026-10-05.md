# Development log — 2026-10-05

## Client contact validation / phone mask

### Observed bug

The first client-card implementation had a faulty phone formatter. A new phone field initially became `+7 (7`, each typed digit introduced another `7`, and deletion did not work as expected.

### Fix

Added `src/auto_insurer/web/static/phone-mask-fix.js` and loaded it after `app.js`.

The compatibility layer now:

- keeps `+7` as a fixed prefix;
- treats only the following 10 digits as user input;
- formats the number as `+7 (XXX) XXX-XX-XX`;
- supports deletion back to `+7 ` without reintroducing the country-code digit;
- normalizes pasted `7XXXXXXXXXX` / `8XXXXXXXXXX` values correctly;
- preserves the approximate caret position while formatting;
- replaces the global `phoneDigits`, `formatPhone` and `normalizePhone` functions used by the current `app.js`, so live duplicate lookup receives the correct local digits;
- repairs the initially rendered phone field as well as dynamically created phone fields.

The script passes `node --check` syntax validation and the formatter logic was manually exercised against empty, partial, formatted, and pasted phone values.

### Existing validation status

The Python test suite remains green: 13 tests passed for contact validation.

### Next verification on the development PC

Run `git pull`, restart `auto-insurer`, and use Ctrl+F5 in the browser. Verify:

1. New client opens with exactly `+7 ` in the phone field.
2. Typing `7771234567` produces `+7 (777) 123-45-67`.
3. Backspace/delete works normally and does not turn deleted digits into `7`.
4. Existing-phone live duplicate lookup still works while typing.
5. Editing an existing client still saves the normalized phone.
