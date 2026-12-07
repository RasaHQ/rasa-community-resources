"""Rows in named tabs: an in-memory store for tests and a Google Sheets store."""

from __future__ import annotations

TABS: dict[str, tuple[str, ...]] = {
    "contacts": ("id", "name", "company", "email", "phone", "updated_at"),
    "deals": ("id", "contact_id", "title", "stage", "amount", "updated_at"),
    "notes": ("id", "contact_id", "text", "updated_at"),
    "followups": ("id", "contact_id", "due", "text", "chat_id", "status", "updated_at"),
}


class StoreError(RuntimeError):
    """A read or write that did not demonstrably happen."""


class MemoryStore:
    def __init__(self) -> None:
        self._tabs: dict[str, list[dict[str, str]]] = {tab: [] for tab in TABS}

    def rows(self, tab: str) -> list[dict[str, str]]:
        return [dict(row) for row in self._tabs[tab]]

    def append(self, tab: str, row: dict[str, str]) -> None:
        self._tabs[tab].append({column: row.get(column, "") for column in TABS[tab]})

    def update(self, tab: str, row: dict[str, str]) -> None:
        for index, current in enumerate(self._tabs[tab]):
            if current["id"] == row["id"]:
                self._tabs[tab][index] = {column: row.get(column, "") for column in TABS[tab]}
                return
        raise StoreError("row not found")


class SheetsStore:
    """One spreadsheet, one tab per record type, a header row on each tab.

    ``service`` is a zeo_integrations GoogleSheetsService. Every write is RAW,
    so text such as ``=HYPERLINK(...)`` is stored as text.
    """

    def __init__(self, service, spreadsheet_id: str) -> None:
        self._service = service
        self._id = spreadsheet_id

    def _values(self, tab: str) -> list[list[str]]:
        result = self._service.get_values(self._id, f"{tab}!A:Z")
        if not result.success:
            raise StoreError(f"could not read the {tab} tab")
        values = result.content.get("values", [])
        if not values or tuple(values[0]) != TABS[tab]:
            raise StoreError(f"the {tab} tab has no header row or changed columns; run make sheet-init")
        return values

    def rows(self, tab: str) -> list[dict[str, str]]:
        columns = TABS[tab]
        return [
            dict(zip(columns, [str(cell) for cell in row] + [""] * (len(columns) - len(row))))
            for row in self._values(tab)[1:]
            if row
        ]

    def append(self, tab: str, row: dict[str, str]) -> None:
        cells = [row.get(column, "") for column in TABS[tab]]
        result = self._service.append_values(self._id, f"{tab}!A1", [cells], value_input_option="RAW")
        # A lost response can hide a successful append, so look before failing.
        # Never append a second time from here.
        if not result.success and not any(r["id"] == row["id"] for r in self.rows(tab)):
            raise StoreError(f"could not add to the {tab} tab")

    def update(self, tab: str, row: dict[str, str]) -> None:
        columns = TABS[tab]
        # Read the row number now: someone may have sorted the sheet.
        for number, cells in enumerate(self._values(tab)[1:], start=2):
            if cells and cells[0] == row["id"]:
                last = chr(ord("A") + len(columns) - 1)
                result = self._service.update_values(
                    self._id,
                    f"{tab}!A{number}:{last}{number}",
                    [[row.get(column, "") for column in columns]],
                    value_input_option="RAW",
                )
                if not result.success and not any(r == row for r in self.rows(tab)):
                    raise StoreError(f"could not update the {tab} tab")
                return
        raise StoreError("row not found")
