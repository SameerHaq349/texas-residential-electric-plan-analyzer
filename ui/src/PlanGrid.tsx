// The Excel-style grid: one row per plan, every column sortable and filterable.
// Clicking a plan opens a row below it with each bill of the term; clicking it again closes it.

import { AllCommunityModule, ModuleRegistry, type RowClickedEvent, themeQuartz } from "ag-grid-community";
import { AgGridReact } from "ag-grid-react";
import { useMemo, useState } from "react";

import type { PlanResult } from "./api";
import { BillsDetail } from "./BillsDetail";
import { columns } from "./columns";
import { billsRowHeight, gridRows, keepBillsUnderTheirPlan, type Row, rowId } from "./rows";

ModuleRegistry.registerModules([AllCommunityModule]);

export function PlanGrid({ plans }: { plans: PlanResult[] }) {
  const [open, setOpen] = useState<ReadonlySet<string>>(new Set());
  const columnDefs = useMemo(() => columns(plans), [plans]);
  const rows = useMemo(() => gridRows(plans, open), [plans, open]);

  function toggleBills(event: RowClickedEvent<Row>) {
    const row = event.data;
    const clickedLink = (event.event?.target as Element | null)?.closest("a");
    if (!row || row.showsBills || clickedLink) return;
    const next = new Set(open);
    if (!next.delete(row.ptc_id)) next.add(row.ptc_id);
    setOpen(next);
  }

  return (
    <div className="plan-grid">
      <AgGridReact<Row>
        theme={themeQuartz}
        rowData={rows}
        columnDefs={columnDefs}
        defaultColDef={{ sortable: true, resizable: true, floatingFilter: true }}
        getRowId={(params) => rowId(params.data)}
        onRowClicked={toggleBills}
        isFullWidthRow={(params) => params.rowNode.data?.showsBills === true}
        fullWidthCellRenderer={BillsDetail}
        getRowHeight={(params) => (params.data?.showsBills ? billsRowHeight(params.data.bills.length) : undefined)}
        postSortRows={(params) => keepBillsUnderTheirPlan(params.nodes)}
        tooltipShowDelay={300}
      />
    </div>
  );
}
