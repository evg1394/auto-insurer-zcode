/* Temporary compatibility layer for the client phone mask.
 * Keeps +7 as a fixed prefix and treats only the following 10 digits as user input.
 * This can be folded back into app.js when the contact UI is refactored.
 */
(function () {
    function phoneDigits(value) {
        const raw = String(value || '').trim();
        let digits;

        if (raw.startsWith('+7')) {
            digits = raw.slice(2).replace(/\D/g, '');
        } else {
            digits = raw.replace(/\D/g, '');
            if (digits.length === 11 && (digits.startsWith('7') || digits.startsWith('8'))) {
                digits = digits.slice(1);
            }
        }

        return digits.slice(0, 10);
    }

    function formatPhone(value) {
        const digits = phoneDigits(value);
        if (!digits) return '+7 ';

        let result = '+7 (' + digits.slice(0, 3);
        if (digits.length >= 3) result += ') ';
        if (digits.length > 3) result += digits.slice(3, 6);
        if (digits.length >= 6) result += '-';
        if (digits.length > 6) result += digits.slice(6, 8);
        if (digits.length >= 8) result += '-';
        if (digits.length > 8) result += digits.slice(8, 10);
        return result;
    }

    function normalizePhone(value) {
        const digits = phoneDigits(value);
        return digits.length === 10 ? `+7${digits}` : '';
    }

    function caretForDigits(formatted, count) {
        if (count <= 0) return 3;
        let seen = 0;
        for (let index = 3; index < formatted.length; index += 1) {
            if (/\d/.test(formatted[index])) {
                seen += 1;
                if (seen === count) return index + 1;
            }
        }
        return formatted.length;
    }

    function formatInput(input) {
        const raw = input.value;
        const cursor = input.selectionStart ?? raw.length;
        const digitsBeforeCursor = phoneDigits(raw.slice(0, cursor)).length;
        const formatted = formatPhone(raw);

        input.value = formatted;
        try {
            const nextCursor = caretForDigits(formatted, digitsBeforeCursor);
            input.setSelectionRange(nextCursor, nextCursor);
        } catch (_) {
            // Some input types/browsers may not allow selection updates here.
        }
    }

    // app.js is a classic script, so these top-level function names are global
    // bindings. Replacing them fixes both the formatter and duplicate lookup logic.
    globalThis.phoneDigits = phoneDigits;
    globalThis.formatPhone = formatPhone;
    globalThis.normalizePhone = normalizePhone;

    // Repair the initial field created by the server-rendered HTML.
    document.querySelectorAll('.phone-input').forEach((input) => formatInput(input));

    // Capture phase makes the corrected value available before app.js handles input.
    document.addEventListener('input', (event) => {
        const input = event.target;
        if (input instanceof HTMLInputElement && input.classList.contains('phone-input')) {
            formatInput(input);
        }
    }, true);
})();
