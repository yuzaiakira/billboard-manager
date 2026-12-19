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
        var originalKeys = Array.isArray(data.columnKeys) ? data.columnKeys.slice() : [];
        var originalRowIds = Array.isArray(data.rowIds) ? data.rowIds.slice() : [];
        var columnKeys = originalKeys.slice();
        var rowIds = originalRowIds.slice();
        var selected = { row: 0, col: 0, header: false };
        var dragSession = { kind: '', index: -1 };
        var storageKey = 'watchlist-excel-draft:' + data.userId + ':' + data.columnKey;
        var picker = document.getElementById('excel-col-picker');
        var pickerList = document.getElementById('excel-col-picker-list');
        var sourceById = {};
        (data.sourceRows || []).forEach(function (row) {
            if (row && row.billboardId != null) {
                sourceById[String(row.billboardId)] = row.values || {};
            }
        });

        function persistDraft() {
            try {
                localStorage.setItem(storageKey, JSON.stringify({
                    headers: state.headers,
                    rows: state.rows,
                    columnKeys: columnKeys,
                    rowIds: rowIds,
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
                if (Array.isArray(parsed.columnKeys) && parsed.columnKeys.length === state.headers.length) {
                    columnKeys = parsed.columnKeys.slice();
                } else {
                    columnKeys = inferColumnKeys(state.headers);
                }
                if (Array.isArray(parsed.rowIds) && parsed.rowIds.length === state.rows.length) {
                    rowIds = parsed.rowIds.slice();
                } else {
                    rowIds = originalRowIds.slice(0, state.rows.length);
                    while (rowIds.length < state.rows.length) rowIds.push(null);
                }
                return true;
            } catch (e) {
                return false;
            }
        }

        function inferColumnKeys(headers) {
            return (headers || []).map(function (header) {
                var fields = data.availableFields || [];
                for (var i = 0; i < fields.length; i += 1) {
                    if (fields[i].header === header || fields[i].persian === header || fields[i].english === header) {
                        return fields[i].key;
                    }
                }
                return null;
            });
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

        function moveItem(list, fromIndex, toIndex) {
            if (fromIndex === toIndex) return;
            if (fromIndex < 0 || toIndex < 0 || fromIndex >= list.length || toIndex >= list.length) return;
            var item = list.splice(fromIndex, 1)[0];
            list.splice(toIndex, 0, item);
        }

        function prefersReducedMotion() {
            return window.matchMedia && window.matchMedia('(prefers-reduced-motion: reduce)').matches;
        }

        function clearDropTargets() {
            var targets = document.querySelectorAll(
                '#excel-sheet-table .is-drop-target, #excel-sheet-table .is-dragging, #excel-sheet-table .is-col-drop-target, #excel-sheet-table .is-col-dragging'
            );
            for (var i = 0; i < targets.length; i += 1) {
                targets[i].classList.remove('is-drop-target');
                targets[i].classList.remove('is-dragging');
                targets[i].classList.remove('is-col-drop-target');
                targets[i].classList.remove('is-col-dragging');
            }
        }

        function sourceIndexAfterMove(newIndex, fromIndex, toIndex) {
            if (newIndex === toIndex) return fromIndex;
            if (fromIndex < toIndex && newIndex >= fromIndex && newIndex < toIndex) return newIndex + 1;
            if (fromIndex > toIndex && newIndex > toIndex && newIndex <= fromIndex) return newIndex - 1;
            return newIndex;
        }

        function captureRowRects() {
            return Array.prototype.map.call(tableBody.querySelectorAll('tr'), function (tr) {
                return tr.getBoundingClientRect();
            });
        }

        function captureColumnRects() {
            return Array.prototype.map.call(tableHead.querySelectorAll('th[data-header-col]'), function (th) {
                return th.getBoundingClientRect();
            });
        }

        function columnNodes(colIndex) {
            return document.querySelectorAll(
                '#excel-sheet-table [data-header-col="' + colIndex + '"], #excel-sheet-table [data-col="' + colIndex + '"]'
            );
        }

        function clearMoveAnimation(nodes) {
            for (var i = 0; i < nodes.length; i += 1) {
                nodes[i].classList.remove('is-animating');
                nodes[i].classList.remove('is-just-moved');
                nodes[i].style.transform = '';
                nodes[i].style.transition = '';
            }
        }

        function animateRowMove(beforeRects, fromIndex, toIndex) {
            var rows = tableBody.querySelectorAll('tr');
            if (!rows.length || beforeRects.length !== rows.length) return;
            clearMoveAnimation(rows);
            if (rows[toIndex]) rows[toIndex].classList.add('is-just-moved');
            if (prefersReducedMotion()) return;

            for (var n = 0; n < rows.length; n += 1) {
                var oldIndex = sourceIndexAfterMove(n, fromIndex, toIndex);
                var dy = beforeRects[oldIndex].top - rows[n].getBoundingClientRect().top;
                if (Math.abs(dy) < 0.5) continue;
                rows[n].classList.add('is-animating');
                rows[n].style.transition = 'none';
                rows[n].style.transform = 'translateY(' + dy + 'px)';
            }
            tableBody.offsetHeight;
            window.requestAnimationFrame(function () {
                for (var n = 0; n < rows.length; n += 1) {
                    rows[n].style.transition = '';
                    rows[n].style.transform = '';
                }
            });
            window.setTimeout(function () {
                clearMoveAnimation(rows);
            }, 740);
        }

        function animateColumnMove(beforeRects, fromIndex, toIndex) {
            var headers = tableHead.querySelectorAll('th[data-header-col]');
            if (!headers.length || beforeRects.length !== headers.length) return;
            var allNodes = document.querySelectorAll('#excel-sheet-table th, #excel-sheet-table td');
            clearMoveAnimation(allNodes);
            var moved = columnNodes(toIndex);
            for (var m = 0; m < moved.length; m += 1) moved[m].classList.add('is-just-moved');
            if (prefersReducedMotion()) return;

            for (var n = 0; n < headers.length; n += 1) {
                var oldIndex = sourceIndexAfterMove(n, fromIndex, toIndex);
                var dx = beforeRects[oldIndex].left - headers[n].getBoundingClientRect().left;
                if (Math.abs(dx) < 0.5) continue;
                var nodes = columnNodes(n);
                for (var i = 0; i < nodes.length; i += 1) {
                    nodes[i].classList.add('is-animating');
                    nodes[i].style.transition = 'none';
                    nodes[i].style.transform = 'translateX(' + dx + 'px)';
                }
            }
            tableHead.offsetHeight;
            window.requestAnimationFrame(function () {
                for (var n = 0; n < headers.length; n += 1) {
                    var nodes = columnNodes(n);
                    for (var i = 0; i < nodes.length; i += 1) {
                        nodes[i].style.transition = '';
                        nodes[i].style.transform = '';
                    }
                }
            });
            window.setTimeout(function () {
                clearMoveAnimation(allNodes);
            }, 740);
        }

        function highlightColumn(colIndex, className) {
            var nodes = columnNodes(colIndex);
            for (var i = 0; i < nodes.length; i += 1) {
                nodes[i].classList.add(className);
            }
        }

        function moveRow(fromIndex, toIndex) {
            if (!state.rows.length) return;
            if (fromIndex === toIndex) return;
            if (fromIndex < 0 || toIndex < 0 || fromIndex >= state.rows.length || toIndex >= state.rows.length) return;
            var beforeRects = captureRowRects();
            moveItem(state.rows, fromIndex, toIndex);
            moveItem(rowIds, fromIndex, toIndex);
            selected = { row: toIndex, col: selected.col, header: false };
            persistDraft();
            render();
            animateRowMove(beforeRects, fromIndex, toIndex);
        }

        function moveColumn(fromIndex, toIndex) {
            if (fromIndex === toIndex) return;
            if (fromIndex < 0 || toIndex < 0 || fromIndex >= state.headers.length || toIndex >= state.headers.length) return;
            var beforeRects = captureColumnRects();
            moveItem(state.headers, fromIndex, toIndex);
            moveItem(columnKeys, fromIndex, toIndex);
            state.rows.forEach(function (row) {
                moveItem(row, fromIndex, toIndex);
            });
            selected = { row: selected.row, col: toIndex, header: true };
            persistDraft();
            render();
            animateColumnMove(beforeRects, fromIndex, toIndex);
        }

        function moveSelectedRow(delta) {
            if (!state.rows.length) return;
            moveRow(selected.row, selected.row + delta);
        }

        function moveSelectedColumn(delta) {
            moveColumn(selected.col, selected.col + delta);
        }

        function bindRowDrag(rowHead, tr, rowIndex) {
            rowHead.draggable = true;
            rowHead.title = 'برای جابه‌جایی ردیف بکشید';
            rowHead.setAttribute('aria-label', 'ردیف ' + (rowIndex + 1) + '، برای جابه‌جایی بکشید');
            rowHead.addEventListener('click', function () {
                selected = { row: rowIndex, col: selected.col < 0 ? 0 : selected.col, header: false };
                markSelected();
            });
            rowHead.addEventListener('dragstart', function (event) {
                event.dataTransfer.setData('text/plain', 'row:' + rowIndex);
                event.dataTransfer.effectAllowed = 'move';
                dragSession = { kind: 'row', index: rowIndex };
                tr.classList.add('is-dragging');
                selected = { row: rowIndex, col: selected.col, header: false };
            });
            rowHead.addEventListener('dragend', function () {
                dragSession = { kind: '', index: -1 };
                clearDropTargets();
            });
            tr.addEventListener('dragover', function (event) {
                if (dragSession.kind !== 'row') return;
                event.preventDefault();
                event.dataTransfer.dropEffect = 'move';
                clearDropTargets();
                var source = tableBody.querySelectorAll('tr')[dragSession.index];
                if (source) source.classList.add('is-dragging');
                if (dragSession.index !== rowIndex) tr.classList.add('is-drop-target');
            });
            tr.addEventListener('drop', function (event) {
                event.preventDefault();
                var payload = event.dataTransfer.getData('text/plain') || '';
                dragSession = { kind: '', index: -1 };
                clearDropTargets();
                if (payload.indexOf('row:') !== 0) return;
                moveRow(parseInt(payload.slice(4), 10), rowIndex);
            });
        }

        function bindColumnDrag(letter, headerCell, colIndex) {
            letter.draggable = true;
            letter.title = 'برای جابه‌جایی ستون بکشید';
            letter.setAttribute('aria-label', 'ستون ' + columnLetter(colIndex) + '، برای جابه‌جایی بکشید');
            letter.addEventListener('click', function () {
                selected = { row: selected.row, col: colIndex, header: true };
                markSelected();
            });
            letter.addEventListener('dragstart', function (event) {
                event.dataTransfer.setData('text/plain', 'col:' + colIndex);
                event.dataTransfer.effectAllowed = 'move';
                dragSession = { kind: 'col', index: colIndex };
                highlightColumn(colIndex, 'is-col-dragging');
                headerCell.classList.add('is-dragging');
                selected = { row: selected.row, col: colIndex, header: true };
            });
            letter.addEventListener('dragend', function () {
                dragSession = { kind: '', index: -1 };
                clearDropTargets();
            });
            headerCell.addEventListener('dragover', function (event) {
                if (dragSession.kind !== 'col') return;
                event.preventDefault();
                event.dataTransfer.dropEffect = 'move';
                clearDropTargets();
                highlightColumn(dragSession.index, 'is-col-dragging');
                if (dragSession.index !== colIndex) {
                    highlightColumn(colIndex, 'is-col-drop-target');
                    headerCell.classList.add('is-drop-target');
                }
            });
            headerCell.addEventListener('drop', function (event) {
                event.preventDefault();
                var payload = event.dataTransfer.getData('text/plain') || '';
                dragSession = { kind: '', index: -1 };
                clearDropTargets();
                if (payload.indexOf('col:') !== 0) return;
                moveColumn(parseInt(payload.slice(4), 10), colIndex);
            });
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
                bindColumnDrag(letter, th, colIndex);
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
                    bindRowDrag(rowHead, tr, rowIndex);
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
            rowIds.splice(insertAt, 0, null);
            selected = { row: insertAt, col: selected.col, header: false };
            persistDraft();
            render();
        }

        function closeColumnPicker() {
            if (picker) picker.classList.add('hidden');
        }

        function unusedFields() {
            var used = {};
            columnKeys.forEach(function (key) {
                if (key) used[key] = true;
            });
            return (data.availableFields || []).filter(function (field) {
                return field && field.key && !used[field.key];
            });
        }

        function insertColumn(title, key, values) {
            if (state.headers.length >= MAX_COLS) {
                alert('حداکثر تعداد ستون مجاز است.');
                return;
            }
            var insertAt = Math.min(selected.col + 1, state.headers.length);
            state.headers.splice(insertAt, 0, title);
            columnKeys.splice(insertAt, 0, key || null);
            state.rows.forEach(function (row, rowIndex) {
                var value = '';
                if (values && rowIds[rowIndex] != null) {
                    var source = values[String(rowIds[rowIndex])];
                    value = source == null ? '' : String(source);
                }
                row.splice(insertAt, 0, value);
            });
            selected = { row: selected.row, col: insertAt, header: true };
            persistDraft();
            render();
        }

        function addBlankColumn() {
            insertColumn('ستون ' + (state.headers.length + 1), null, null);
            closeColumnPicker();
        }

        function addFieldColumn(field) {
            var values = {};
            Object.keys(sourceById).forEach(function (billboardId) {
                values[billboardId] = sourceById[billboardId][field.key];
            });
            insertColumn(field.header, field.key, values);
            closeColumnPicker();
        }

        function openColumnPicker() {
            if (state.headers.length >= MAX_COLS) {
                alert('حداکثر تعداد ستون مجاز است.');
                return;
            }
            if (!picker || !pickerList) {
                addBlankColumn();
                return;
            }
            var blankBtn = document.getElementById('excel-col-picker-blank');
            pickerList.innerHTML = '';
            var fields = unusedFields();
            if (!fields.length) {
                var empty = document.createElement('p');
                empty.className = 'col-span-full text-sm text-gray-500 px-1 py-2';
                empty.textContent = 'همه فیلدهای موجود در جدول هستند. می‌توانید ستون خالی اضافه کنید.';
                pickerList.appendChild(empty);
            } else {
                fields.forEach(function (field) {
                    var btn = document.createElement('button');
                    btn.type = 'button';
                    btn.className = 'btn-hover text-right bg-white border border-gray-200 hover:border-primary hover:bg-light text-dark font-medium py-2 px-3 rounded-lg transition duration-300';
                    btn.textContent = field.header;
                    btn.addEventListener('click', function () {
                        addFieldColumn(field);
                    });
                    pickerList.appendChild(btn);
                });
            }
            if (blankBtn) pickerList.appendChild(blankBtn);
            picker.classList.remove('hidden');
        }

        function deleteRow() {
            if (!state.rows.length) return;
            var index = selected.header ? 0 : selected.row;
            if (index < 0 || index >= state.rows.length) index = state.rows.length - 1;
            state.rows.splice(index, 1);
            rowIds.splice(index, 1);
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
            columnKeys.splice(index, 1);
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
            columnKeys = originalKeys.slice();
            rowIds = originalRowIds.slice();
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
        if (columnKeys.length !== state.headers.length) {
            columnKeys = inferColumnKeys(state.headers);
        }
        if (rowIds.length !== state.rows.length) {
            rowIds = originalRowIds.slice(0, state.rows.length);
            while (rowIds.length < state.rows.length) rowIds.push(null);
        }
        render();

        var addRowBtn = document.getElementById('excel-add-row');
        var addColBtn = document.getElementById('excel-add-col');
        var delRowBtn = document.getElementById('excel-del-row');
        var delColBtn = document.getElementById('excel-del-col');
        var resetBtn = document.getElementById('excel-reset');
        var downloadBtn = document.getElementById('excel-download');
        var rowUpBtn = document.getElementById('excel-row-up');
        var rowDownBtn = document.getElementById('excel-row-down');
        var colRightBtn = document.getElementById('excel-col-right');
        var colLeftBtn = document.getElementById('excel-col-left');
        if (addRowBtn) addRowBtn.addEventListener('click', addRow);
        if (addColBtn) addColBtn.addEventListener('click', openColumnPicker);
        if (delRowBtn) delRowBtn.addEventListener('click', deleteRow);
        if (delColBtn) delColBtn.addEventListener('click', deleteColumn);
        if (rowUpBtn) rowUpBtn.addEventListener('click', function () { moveSelectedRow(-1); });
        if (rowDownBtn) rowDownBtn.addEventListener('click', function () { moveSelectedRow(1); });
        // RTL sheet: visual right is the previous column index.
        if (colRightBtn) colRightBtn.addEventListener('click', function () { moveSelectedColumn(-1); });
        if (colLeftBtn) colLeftBtn.addEventListener('click', function () { moveSelectedColumn(1); });
        if (resetBtn) resetBtn.addEventListener('click', resetSheet);
        if (downloadBtn) downloadBtn.addEventListener('click', downloadSheet);

        var blankBtn = document.getElementById('excel-col-picker-blank');
        var cancelBtn = document.getElementById('excel-col-picker-cancel');
        if (blankBtn) blankBtn.addEventListener('click', addBlankColumn);
        if (cancelBtn) cancelBtn.addEventListener('click', closeColumnPicker);
        if (picker) {
            picker.addEventListener('click', function (event) {
                if (event.target === picker) closeColumnPicker();
            });
        }
        document.addEventListener('keydown', function (event) {
            if (event.key === 'Escape') closeColumnPicker();
        });
    }

    if (document.readyState === 'loading') {
        document.addEventListener('DOMContentLoaded', initExcelSheet);
    } else {
        initExcelSheet();
    }
})();
