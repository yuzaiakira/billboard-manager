(function() {
    'use strict';

    function initTabs() {
        var tabPdf = document.getElementById('tab-pdf');
        var tabExcel = document.getElementById('tab-excel');
        var panelPdf = document.getElementById('tab-panel-pdf');
        var panelExcel = document.getElementById('tab-panel-excel');

        if (!tabPdf || !panelPdf || !tabExcel || !panelExcel) return;

        function showTab(tabName) {
            if (tabName === 'pdf') {
                panelPdf.classList.remove('hidden');
                panelExcel.classList.add('hidden');
                panelPdf.setAttribute('aria-hidden', 'false');
                panelExcel.setAttribute('aria-hidden', 'true');
                tabPdf.setAttribute('aria-selected', 'true');
                tabExcel.setAttribute('aria-selected', 'false');
                tabPdf.className = 'tab-trigger btn-hover bg-primary text-white font-medium py-2 px-6 rounded-lg transition duration-300 ring-2 ring-offset-2 ring-primary';
                tabExcel.className = 'tab-trigger btn-hover bg-gray-200 text-gray-700 hover:bg-gray-300 font-medium py-2 px-6 rounded-lg transition duration-300';
            } else {
                panelExcel.classList.remove('hidden');
                panelPdf.classList.add('hidden');
                panelExcel.setAttribute('aria-hidden', 'false');
                panelPdf.setAttribute('aria-hidden', 'true');
                tabExcel.setAttribute('aria-selected', 'true');
                tabPdf.setAttribute('aria-selected', 'false');
                tabExcel.className = 'tab-trigger btn-hover bg-green-600 text-white font-medium py-2 px-6 rounded-lg transition duration-300 ring-2 ring-offset-2 ring-green-600';
                tabPdf.className = 'tab-trigger btn-hover bg-gray-200 text-gray-700 hover:bg-gray-300 font-medium py-2 px-6 rounded-lg transition duration-300';
            }
        }

        tabPdf.addEventListener('click', function() { showTab('pdf'); });
        tabExcel.addEventListener('click', function() {
            showTab('excel');
            if (window.WatchlistExcelPreview && window.WatchlistExcelPreview.render) {
                window.WatchlistExcelPreview.render();
            }
        });
    }

    function initExcelPreview() {
        var form = document.getElementById('excel-options-form');
        var dataEl = document.getElementById('excel-preview-data');
        var head = document.getElementById('excel-preview-head');
        var body = document.getElementById('excel-preview-body');
        var wrap = document.getElementById('excel-preview-wrap');
        var empty = document.getElementById('excel-preview-empty');
        if (!form || !dataEl || !head || !body || !wrap || !empty) return;

        var payload;
        try {
            payload = JSON.parse(dataEl.textContent || '{}');
        } catch (e) {
            return;
        }

        var rows = Array.isArray(payload.rows) ? payload.rows.slice() : [];
        var catalog = Array.isArray(payload.catalog) ? payload.catalog : [];
        var defaults = payload.defaults || {};

        function checkboxChecked(name) {
            var input = form.querySelector('[name="' + name + '"]');
            return !!(input && input.checked);
        }

        function selectedColumns() {
            var usePersian = checkboxChecked('style');
            var columns = [];
            catalog.forEach(function(group) {
                if (!checkboxChecked(group.field)) return;
                (group.columns || []).forEach(function(column) {
                    columns.push({
                        header: usePersian ? column.persian : column.english,
                        key: column.key
                    });
                });
            });
            if (!columns.length) {
                columns = usePersian ? (defaults.persian || []) : (defaults.english || []);
            }
            return columns;
        }

        function render() {
            var columns = selectedColumns();
            head.innerHTML = '';
            body.innerHTML = '';

            if (!rows.length) {
                wrap.classList.add('hidden');
                empty.classList.remove('hidden');
                return;
            }

            wrap.classList.remove('hidden');
            empty.classList.add('hidden');

            var headRow = document.createElement('tr');
            columns.forEach(function(column) {
                var th = document.createElement('th');
                th.textContent = column.header;
                headRow.appendChild(th);
            });
            head.appendChild(headRow);

            rows.forEach(function(row) {
                var tr = document.createElement('tr');
                var values = row.values || {};
                columns.forEach(function(column) {
                    var td = document.createElement('td');
                    var value = values[column.key];
                    td.textContent = value == null ? '' : String(value);
                    td.title = td.textContent;
                    tr.appendChild(td);
                });
                body.appendChild(tr);
            });
        }

        form.addEventListener('change', function(event) {
            if (event.target && event.target.matches('input[type="checkbox"]')) {
                render();
            }
        });

        document.addEventListener('billboardRemovedFromList', function(event) {
            var removedId = event.detail && event.detail.id;
            if (!removedId) return;
            rows = rows.filter(function(row) {
                return String(row.billboardId) !== String(removedId);
            });
            render();
        });

        window.WatchlistExcelPreview = { render: render };
        render();
    }

    function initRemoveFromList() {
        var items = document.getElementsByClassName('button-add-list');
        if (!items.length) return;

        function sendData(obj) {
            // Only prevent if it's an add button that's already added
            // Remove buttons should always work
            var isRemoveButton = obj.getAttribute('href') && obj.getAttribute('href').indexOf('remove-from-list') !== -1;
            if (!isRemoveButton && obj.classList.contains('button-added-list')) return;
            var xhttp = new XMLHttpRequest();
            xhttp.onreadystatechange = function() {
                if (this.readyState === 4 && this.status === 200) {
                    try {
                        var res = JSON.parse(this.responseText);
                        if (res.deleted && res.id) {
                            var pk = res.id;
                            // Remove from localStorage if BillboardListManager is available
                            if (window.BillboardListManager && window.BillboardListManager.removeIdFromStorage) {
                                window.BillboardListManager.removeIdFromStorage(pk);
                                // Update all buttons for this billboard
                                if (window.BillboardListManager.updateButtonsForBillboard) {
                                    window.BillboardListManager.updateButtonsForBillboard(pk);
                                }
                            }
                            // Dispatch custom event for other scripts
                            var event = new CustomEvent('billboardRemovedFromList', {
                                detail: { id: pk }
                            });
                            document.dispatchEvent(event);
                            // Remove the card from watch list page
                            var card = obj.closest('.card-hover');
                            if (card) card.remove();
                        }
                    } catch (e) {
                        console.error('خطا در پردازش پاسخ:', e);
                        // Fallback: just remove the card
                        var card = obj.closest('.card-hover');
                        if (card) card.remove();
                    }
                }
            };
            xhttp.open('GET', obj.getAttribute('href'));
            xhttp.send();
        }

        for (var i = 0; i < items.length; i++) {
            items[i].addEventListener('click', function(e) {
                e.preventDefault();
                sendData(this);
            });
        }
    }

    function init() {
        initTabs();
        initRemoveFromList();
        initExcelPreview();
    }

    if (document.readyState === 'loading') {
        document.addEventListener('DOMContentLoaded', init);
    } else {
        init();
    }
})();
