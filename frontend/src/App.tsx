import { useCallback, useEffect, useReducer, useRef } from "react";
import { AnimatePresence, motion } from "framer-motion";
import { useUiSocket } from "@/hooks/useUiSocket";
import { friendlyError } from "@/lib/errorCopy";
import type { ServerMsg, RowFields, Role, AdminRow } from "@/types/messages";
import { LoginView } from "@/views/LoginView";
import { OrderEntryView } from "@/views/OrderEntryView";
import { OrderDetailsView } from "@/views/OrderDetailsView";
import { DetectionView } from "@/views/DetectionView";
import { AdminPanelView } from "@/views/AdminPanelView";
import { SectionSelect } from "@/views/SectionSelect";

type View = "login" | "order_entry" | "order_details" | "detection" | "admin" | "section_select";
type Section = "glue" | "cutting" | "finished";

const SALES_ORDER_COL = "Sales Order";
const LINE_ITEM_COL = "Line Item";
const DEFECT_COUNT_COL = "Defect count";

interface State {
  view: View;
  sessionId?: string;
  email?: string;
  role?: Role;
  salesOrder?: string;
  lineItem?: string;
  row?: RowFields;
  count: number;
  error?: string;
  stoppedBanner?: string;
  selectedSection?: Section;
  // Admin-specific
  adminColumns: string[];
  adminRows: AdminRow[];
  adminTotal: number;
}

type Action =
  | { t: "LOGIN_REQUESTED"; email: string }
  | { t: "LOGIN_OK"; sessionId: string; role: Role }
  | { t: "LOOKUP_REQUESTED"; salesOrder: string; lineItem: string }
  | { t: "ROW_OK"; fields: RowFields }
  | { t: "ERROR"; message: string }
  | { t: "STARTED" }
  | { t: "COUNT"; value: number }
  | { t: "STOPPED"; finalCount: number }
  | { t: "BACK_TO_ENTRY" }
  | { t: "LOGOUT" }
  | { t: "ADMIN_DATA"; columns: string[]; rows: AdminRow[]; total: number }
  | { t: "ADMIN_ROW_UPDATE"; salesOrder: string; lineItem: string; defectCount: number }
  | { t: "SECTION_CHOSEN"; section: Section }

const initial: State = {
  view: "login",
  count: 0,
  adminColumns: [],
  adminRows: [],
  adminTotal: 0,
};

function reducer(s: State, a: Action): State {
  switch (a.t) {
    case "LOGIN_REQUESTED":
      return { ...s, email: a.email };
    case "LOGIN_OK":
      return {
        ...s,
        sessionId: a.sessionId,
        role: a.role,
        view: a.role === "admin" ? "admin" : "section_select",
        error: undefined,
      };
    case "LOOKUP_REQUESTED":
      return {
        ...s,
        salesOrder: a.salesOrder,
        lineItem: a.lineItem,
        error: undefined,
        stoppedBanner: undefined,
      };
    case "ROW_OK":
      return { ...s, row: a.fields, view: "order_details", error: undefined };
    case "ERROR":
      return { ...s, error: a.message };
    case "STARTED":
      return { ...s, view: "detection", count: 0, error: undefined };
    case "COUNT":
      return { ...s, count: a.value };
    case "STOPPED":
      return {
        ...s,
        view: "order_entry",
        row: undefined,
        salesOrder: undefined,
        lineItem: undefined,
        count: 0,
        stoppedBanner: `Stopped — ${a.finalCount} defects saved to the sheet.`,
      };
    case "BACK_TO_ENTRY":
      return { ...s, view: "order_entry", row: undefined };
    case "LOGOUT":
      return { ...initial };
    case "ADMIN_DATA":
      return { ...s, adminColumns: a.columns, adminRows: a.rows, adminTotal: a.total };
    case "ADMIN_ROW_UPDATE": {
      let touched = false;
      const rows = s.adminRows.map((row) => {
        if (
          row[SALES_ORDER_COL] === a.salesOrder &&
          row[LINE_ITEM_COL] === a.lineItem
        ) {
          touched = true;
          return { ...row, [DEFECT_COUNT_COL]: String(a.defectCount) };
        }
        return row;
      });
      // If the updated row isn't in the currently-filtered view, ignore (the
      // admin will see the new value next time they widen the filter).
      return touched ? { ...s, adminRows: rows } : s;
    }
    case "SECTION_CHOSEN":
      if (a.section === "glue") {
        return { ...s, view: "order_entry", selectedSection: a.section };
      }
      return { ...s, error: `Feature '${a.section}' is a future extension.` };
  }
}

export default function App() {
  const [state, dispatch] = useReducer(reducer, initial);

  // Transient highlight set for the admin table — cells flash briefly when their
  // defect count ticks. Lives outside reducer state so adding/removing doesn't
  // churn the whole table through a re-render cycle.
  const flashKeysRef = useRef<Set<string>>(new Set());
  const [, force] = useReducer((x) => x + 1, 0);

  const flashRow = useCallback((so: string, li: string) => {
    const key = `${so}::${li}`;
    flashKeysRef.current.add(key);
    force();
    setTimeout(() => {
      flashKeysRef.current.delete(key);
      force();
    }, 900);
  }, []);

  const onMessage = useCallback((msg: ServerMsg) => {
    switch (msg.type) {
      case "session":
        dispatch({ t: "LOGIN_OK", sessionId: msg.session_id, role: msg.role });
        break;
      case "row":
        dispatch({ t: "ROW_OK", fields: msg.fields });
        break;
      case "error":
        dispatch({ t: "ERROR", message: friendlyError(msg.message) });
        break;
      case "started":
        dispatch({ t: "STARTED" });
        break;
      case "count":
        dispatch({ t: "COUNT", value: msg.value });
        break;
      case "stopped":
        dispatch({ t: "STOPPED", finalCount: msg.final_count });
        break;
      case "admin_data":
        dispatch({
          t: "ADMIN_DATA",
          columns: msg.columns,
          rows: msg.rows,
          total: msg.total,
        });
        break;
      case "admin_row_update":
        dispatch({
          t: "ADMIN_ROW_UPDATE",
          salesOrder: msg.sales_order,
          lineItem: msg.line_item,
          defectCount: msg.defect_count,
        });
        flashRow(msg.sales_order, msg.line_item);
        break;
    }
  }, [flashRow]);

  const { status, send } = useUiSocket({ onMessage });
  const reconnecting = status === "reconnecting" || status === "connecting";

  const adminApply = useCallback(
    (start_date?: string, end_date?: string) => {
      send({ type: "admin_load", start_date, end_date });
    },
    [send],
  );

  // Release framer-motion `key` overlap — if we try a per-view fade on the
  // admin screen, the sticky header flashes on every re-render. Suppress
  // the wrapper animation when admin is active.
  const suspendFade = state.view === "admin";

  const renderView = () => {
    switch (state.view) {
      case "login":
        return (
          <LoginView
            key="login"
            disabled={reconnecting}
            error={state.error}
            onLogin={(email, role) => {
              dispatch({ t: "LOGIN_REQUESTED", email });
              send({ type: "login", email, role });
            }}
          />
        );
      case "order_entry":
        return (
          <OrderEntryView
            key="entry"
            email={state.email ?? ""}
            role={state.role ?? "worker"}
            error={state.error}
            stoppedBanner={state.stoppedBanner}
            reconnecting={reconnecting}
            disabled={reconnecting}
            onLookup={(salesOrder, lineItem) => {
              dispatch({ t: "LOOKUP_REQUESTED", salesOrder, lineItem });
              send({ type: "lookup", sales_order: salesOrder, line_item: lineItem });
            }}
            onLogout={() => dispatch({ t: "LOGOUT" })}
          />
        );
      case "order_details":
        if (!state.row || !state.salesOrder || !state.lineItem) {
          dispatch({ t: "BACK_TO_ENTRY" });
          return null;
        }
        return (
          <OrderDetailsView
            key="details"
            email={state.email ?? ""}
            role={state.role ?? "worker"}
            reconnecting={reconnecting}
            salesOrder={state.salesOrder}
            lineItem={state.lineItem}
            fields={state.row}
            disabled={reconnecting}
            onConfirm={() => send({ type: "start_job", item: state.row!.product, order: state.salesOrder! })}
            onManualSave={(count) => send({ type: "manual_defect_count", defect_count: count })}
            onBack={() => dispatch({ t: "BACK_TO_ENTRY" })}
            onLogout={() => dispatch({ t: "LOGOUT" })}
          />
        );
      case "detection":
        return (
          <DetectionView
            key="detection"
            email={state.email ?? ""}
            role={state.role ?? "worker"}
            salesOrder={state.salesOrder ?? ""}
            lineItem={state.lineItem ?? ""}
            row={state.row}
            count={state.count}
            reconnecting={reconnecting}
            onStop={() => send({ type: "stop" })}
            onLogout={() => dispatch({ t: "LOGOUT" })}
          />
        );
      case "admin":
        return (
          <AdminPanelView
            key="admin"
            email={state.email ?? ""}
            columns={state.adminColumns}
            rows={state.adminRows}
            total={state.adminTotal}
            reconnecting={reconnecting}
            flashKeys={flashKeysRef.current}
            onApply={adminApply}
            onLogout={() => dispatch({ t: "LOGOUT" })}
          />
        );
      case "section_select":
        return (
          <SectionSelect
            key="section"
            onChoose={(section) => dispatch({ t: "SECTION_CHOSEN", section })}
            message={state.error}
            onLogout={() => dispatch({ t: "LOGOUT" })}
          />
        );
    }
  };

  // Re-render when flash keys change (forced above). useEffect intentionally empty.
  useEffect(() => {}, []);

  if (suspendFade) return <>{renderView()}</>;

  return (
    <AnimatePresence mode="wait">
      <motion.div
        key={state.view}
        initial={{ opacity: 0, y: 12 }}
        animate={{ opacity: 1, y: 0 }}
        exit={{ opacity: 0, y: -12 }}
        transition={{ duration: 0.22, ease: "easeOut" }}
      >
        {renderView()}
      </motion.div>
    </AnimatePresence>
  );
}
