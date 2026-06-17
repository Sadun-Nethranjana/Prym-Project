// Mirrors backend/messages.py — keep in lock-step.

export type Role = "worker" | "admin";

export type ClientMsg =
  | { type: "login"; email: string; role: Role }
  | { type: "lookup"; sales_order: string; line_item: string }
  | { type: "start_job"; item: string; order: string }
  | { type: "stop" }
  | { type: "manual_defect_count"; defect_count: number }
  | { type: "admin_load"; start_date?: string; end_date?: string };   // "YYYY-MM-DD"

export interface RowFields {
  product: string;
  shade_number: string;
  shade_name: string;
  hook_code: string;
  eye_code: string;
  quantity: number;
  qty_with_tolerance: number;
  defect_count: number;
}

export type AdminRow = Record<string, string>;

export type ServerMsg =
  | { type: "session"; session_id: string; role: Role }
  | { type: "row"; fields: RowFields }
  | { type: "error"; message: string }
  | { type: "started" }
  | { type: "count"; value: number }
  | { type: "stopped"; final_count: number }
  | { type: "admin_data"; columns: string[]; rows: AdminRow[]; total: number }
  | { type: "admin_row_update"; sales_order: string; line_item: string; defect_count: number };
