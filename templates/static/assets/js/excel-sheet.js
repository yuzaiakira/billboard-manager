(function () {
    'use strict';

    var MAX_ROWS = 500;
    var MAX_COLS = 50;

    function readSheetData() {
        var el = document.getElementById('excel-sheet-data');
        if (!el) return null;
        try {
            return JSON.parse(el.textContent || '{}');
        } catch (e) {
            return null;
        }
    }

    function getCookie(name) {
        var match = document.cookie.match(new RegExp('(^| )' + name + '=([^;]+)'));
        return match ? decodeURIComponent(match[2]) : '';
    }

    function columnLetter(index) {
        var n = index + 1;
        var label = '';
        while (n > 0) {
            var rem = (n - 1) % 26;
            label = String.fromCharCode(65 + rem) + label;
            n = Math.floor((n - 1) / 26);
        }
        return label;
    }

    function cloneMatrix(headers, rows) {
        return {
            headers: (headers || []).slice(),
            rows: (rows || []).map(function (row) {
                return (row || []).slice();
            })
        };
    }

    function initExcelSheet() {
        var data = readSheetData();
        var tableHead = document.getElementById('excel-sheet-head');
        var tableBody = document.getElementById('excel-sheet-body');
        var banner = document.getElementById('excel-draft-banner');
        if (!data || !tableHead || !tableBody) return;

        var original = cloneMatrix(data.headers, data.rows);
        var state = cloneMatrix(data.headers, data.rows);
        var selected = { row: 0, col: 0, header: false };
        var storageKey = 'watchlist-excel-draft:' + data.userId + ':' + data.columnKey;

        function persistDraft() {
            try {
                localStorage.setItem(storageKey, JSON.stringify({
                    headers: state.headers,
                    rows: state.rows,
                    style: !!data.style
                }));
            } catch (e) {
                // Ignore quota / private-mode failures; editing still works in memory.
            }
        }

        function restoreDraft() {
            try {
                var raw = localStorage.getItem(storageKey);
                if (!raw) return false;
                var parsed = JSON.parse(raw);
                if (!parsed || !Array.isArray(parsed.headers) || !Array.isArray(parsed.rows)) {
                    return false;
                }
                if (!parsed.headers.length) return false;
                state = cloneMatrix(parsed.headers, parsed.rows);
                return true;
            } catch (e) {
                return false;
            }
        }

        function emptyRow() {
            var row = [];
            for (var i = 0; i < state.headers.length; i += 1) row.push('');
            return row;
        }

        function markSelected() {
            var cells = document.querySelectorAll('#excel-sheet-table .is-selected');
            for (var i = 0; i < cells.length; i += 1) {
                cells[i].classList.remove('is-selected');
            }
            var selector = selected.header
                ? '[data-header-col="' + selected.col + '"]'
                : '[data-row="' + selected.row + '"][data-col="' + selected.col + '"]';
            var cell = document.querySelector(selector);
            if (cell) cell.classList.add('is-selected');
        }

        function bindCell(input, rowIndex, colIndex, isHeader) {
            input.addEventListener('focus', function () {
                selected = { row: rowIndex, col: colIndex, header: isHeader };
                markSelected();
            });
            input.addEventListener('input', function () {
                if (isHeader) {
                    state.headers[colIndex] = input.value;
                } else {
                    state.rows[rowIndex][colIndex] = input.value;
                }
                persistDraft();
            });
        }

        function render() {
            tableHead.innerHTML = '';
            tableBody.innerHTML = '';

            var headRow = document.createElement('tr');
            var corner = document.createElement('th');
            corner.className = 'excel-corner';
            corner.textContent = '';
            headRow.appendChild(corner);

            state.headers.forEach(function (header, colIndex) {
                var th = document.createElement('th');
                th.setAttribute('data-header-col', String(colIndex));
                var letter = document.createElement('span');
                letter.className = 'excel-col-letter';
                letter.textContent = columnLetter(colIndex);
                var input = document.createElement('input');
                input.type = 'text';
                input.value = header;
                input.setAttribute('aria-label', 'عنوان ستون ' + columnLetter(colIndex));
                bindCell(input, -1, colIndex, true);
                th.appendChild(letter);
                th.appendChild(input);
                headRow.appendChild(th);
            });
            tableHead.appendChild(headRow);

            if (!state.rows.length) {
                var emptyTr = document.createElement('tr');
                var emptyTd = document.createElement('td');
                emptyTd.colSpan = state.headers.length + 1;
                emptyTd.className = 'px-4 py-8 text-center text-gray-500';
                emptyTd.textContent = 'ردیفی وجود ندارد. با «افزودن ردیف» شروع کنید.';
                emptyTr.appendChild(emptyTd);
                tableBody.appendChild(emptyTr);
            } else {
                state.rows.forEach(function (row, rowIndex) {
                    var tr = document.createElement('tr');
                    var rowHead = document.createElement('th');
                    rowHead.className = 'excel-row-head';
                    rowHead.textContent = String(rowIndex + 1);
                    tr.appendChild(rowHead);
                    state.headers.forEach(function (_header, colIndex) {
                        var td = document.createElement('td');
                        td.setAttribute('data-row', String(rowIndex));
                        td.setAttribute('data-col', String(colIndex));
                        var input = document.createElement('input');
                        input.type = 'text';
                        input.value = row[colIndex] == null ? '' : String(row[colIndex]);
                        input.setAttribute('aria-label', 'سلول ' + (rowIndex + 1) + '، ' + columnLetter(colIndex));
                        bindCell(input, rowIndex, colIndex, false);
                        td.appendChild(input);
                        tr.appendChild(td);
                    });
                    tableBody.appendChild(tr);
                });
            }
            markSelected();
        }

        function addRow() {
            if (state.rows.length >= MAX_ROWS) {
                alert('حداکثر تعداد ردیف مجاز است.');
                return;
            }
            var insertAt = selected.header ? state.rows.length : Math.min(selected.row + 1, state.rows.length);
            state.rows.splice(insertAt, 0, emptyRow());
            selected = { row: insertAt, col: selected.col, header: false };
            persistDraft();
            render();
        }

        function addColumn() {
            if (state.headers.length >= MAX_COLS) {
                alert('حداکثر تعداد ستون مجاز است.');
                return;
            }
            var insertAt = Math.min(selected.col + 1, state.headers.length);
            var title = 'ستون ' + (state.headers.length + 1);
            state.headers.splice(insertAt, 0, title);
            state.rows.forEach(function (row) {
                row.splice(insertAt, 0, '');
            });
            selected = { row: selected.row, col: insertAt, header: true };
            persistDraft();
            render();
        }

        function deleteRow() {
            if (!state.rows.length) return;
            var index = selected.header ? 0 : selected.row;
            if (index < 0 || index >= state.rows.length) index = state.rows.length - 1;
            state.rows.splice(index, 1);
            selected.row = Math.max(0, Math.min(index, state.rows.length - 1));
            selected.header = false;
            persistDraft();
            render();
        }

        function deleteColumn() {
            if (state.headers.length <= 1) {
                alert('حداقل یک ستون باید باقی بماند.');
                return;
            }
            var index = selected.col;
            if (index < 0 || index >= state.headers.length) index = state.headers.length - 1;
            state.headers.splice(index, 1);
            state.rows.forEach(function (row) {
                row.splice(index, 1);
            });
            selected.col = Math.max(0, Math.min(index, state.headers.length - 1));
            persistDraft();
            render();
        }

        function resetSheet() {
            if (!confirm('پیش‌نویس پاک شود و جدول به داده اصلی برگردد؟')) return;
            try {
                localStorage.removeItem(storageKey);
            } catch (e) {}
            state = cloneMatrix(original.headers, original.rows);
            selected = { row: 0, col: 0, header: false };
            if (banner) banner.classList.add('hidden');
            render();
        }

        function downloadSheet() {
            var btn = document.getElementById('excel-download');
            if (!data.downloadUrl) return;
            if (btn) {
                btn.disabled = true;
                btn.dataset.originalText = btn.innerHTML;
                btn.textContent = 'در حال ساخت Excel...';
            }
            persistDraft();
            fetch(data.downloadUrl, {
                method: 'POST',
                credentials: 'same-origin',
                headers: {
                    'Content-Type': 'application/json',
                    'X-CSRFToken': getCookie('csrftoken') || ((document.querySelector('[name=csrfmiddlewaretoken]') || {}).value || '')
                },
                body: JSON.stringify({
                    headers: state.headers,
                    rows: state.rows,
                    style: !!data.style
                })
            }).then(function (response) {
                if (!response.ok) {
                    return response.text().then(function (text) {
                        throw new Error(text || ('HTTP ' + response.status));
                    });
                }
                return response.blob();
            }).then(function (blob) {
                var link = document.createElement('a');
                var objectUrl = URL.createObjectURL(blob);
                link.href = objectUrl;
                link.download = 'billboard-list.xlsx';
                document.body.appendChild(link);
                link.click();
                link.remove();
                URL.revokeObjectURL(objectUrl);
            }).catch(function (err) {
                alert('خطا در دانلود Excel: ' + (err && err.message ? err.message : err));
            }).finally(function () {
                if (btn) {
                    btn.disabled = false;
                    btn.innerHTML = btn.dataset.originalText || 'دانلود Excel';
                }
            });
        }

        var restored = restoreDraft();
        if (restored && banner) banner.classList.remove('hidden');
        render();

        var addRowBtn = document.getElementById('excel-add-row');
        var addColBtn = document.getElementById('excel-add-col');
        var delRowBtn = document.getElementById('excel-del-row');
        var delColBtn = document.getElementById('excel-del-col');
        var resetBtn = document.getElementById('excel-reset');
        var downloadBtn = document.getElementById('excel-download');
        if (addRowBtn) addRowBtn.addEventListener('click', addRow);
        if (addColBtn) addColBtn.addEventListener('click', addColumn);
        if (delRowBtn) delRowBtn.addEventListener('click', deleteRow);
        if (delColBtn) delColBtn.addEventListener('click', deleteColumn);
        if (resetBtn) resetBtn.addEventListener('click', resetSheet);
        if (downloadBtn) downloadBtn.addEventListener('click', downloadSheet);
    }

    if (document.readyState === 'loading') {
        document.addEventListener('DOMContentLoaded', initExcelSheet);
    } else {
        initExcelSheet();
    }
})();
