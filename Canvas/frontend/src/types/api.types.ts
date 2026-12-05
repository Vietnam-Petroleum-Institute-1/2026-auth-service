// Mirrors the FastAPI contract (camelCase on the wire). Update here first when the API changes.

export type HealthResponse = { status: string; uptimeSeconds: number };

export type Role = 'analyst' | 'viewer';
export type TimeGrain = 'none' | 'day' | 'month' | 'quarter' | 'year';
export type FilterOperator = 'eq' | 'in' | 'neq' | 'not_in';
export type Intent =
  | 'create_visualization'
  | 'add_kpi'
  | 'add_table'
  | 'change_chart_type'
  | 'modify_query'
  | 'explain'
  | 'rename_widget'
  | 'help'
  | 'unsupported';

export const CHART_TYPES = [
  'line',
  'area',
  'bar',
  'stacked_bar',
  'horizontal_bar',
  'combo',
  'pie',
  'donut',
] as const;
export type ChartType = (typeof CHART_TYPES)[number];
export type ComponentType = ChartType | 'kpi' | 'table' | 'insight';

export interface AppContext {
  appId: string;
  userId: string;
  role: Role;
  displayName: string;
}

export interface ContextTokenResponse {
  accessToken: string;
  tokenType: string;
  expiresIn: number;
  context: AppContext;
  mockIdentity: boolean;
}

export interface MockUser {
  userId: string;
  displayName: string;
  role: Role;
  appIds: string[];
}

export interface AppSummary {
  appId: string;
  name: string;
  description: string;
  datasetIds: string[];
}

export interface PlanFilter {
  dimensionId: string;
  operator: FilterOperator;
  values: string[];
}

export interface QueryPlan {
  requestId: string;
  appId: string;
  datasetId: string;
  metricIds: string[];
  dimensionIds: string[];
  filters: PlanFilter[];
  timeRange: { start: string; end: string };
  timeGrain: TimeGrain;
  aggregation: string | null;
  sort: { field: string; direction: 'asc' | 'desc' }[];
  limit: number;
  intent: Intent;
  clarificationRequired: boolean;
  clarificationQuestion: string | null;
}

export interface ResultColumn {
  name: string;
  label: string;
  role: 'time' | 'dimension' | 'metric';
  dataType: 'string' | 'number';
  unit: string | null;
  format: 'text' | 'number' | 'integer' | 'percent' | 'currency';
}

export type CellValue = string | number | null;

export interface QueryResult {
  queryRunId: string;
  columns: ResultColumn[];
  rows: CellValue[][];
  rowCount: number;
  truncated: boolean;
  nullCounts: Record<string, number>;
  unit: string | null;
  warnings: string[];
}

export interface WidgetLayout {
  x: number;
  y: number;
  w: number;
  h: number;
}

export interface WidgetSpec {
  widgetId: string;
  componentType: ComponentType;
  title: string;
  subtitle: string | null;
  datasetRef: string | null;
  xField: string | null;
  yFields: string[];
  seriesField: string | null;
  secondaryYFields: string[];
  unit: string | null;
  filters: PlanFilter[];
  filterLabels: string[];
  layout: WidgetLayout;
  interactions: string[];
  sourceInfo: {
    appId: string;
    datasetId: string;
    queryRunId: string | null;
    sqlFingerprint: string | null;
    plannerMode: string;
    generatedAt: string;
  };
  queryPlan: QueryPlan | null;
  kpi: { valueField: string; comparisonField: string | null; comparisonLabel: string | null } | null;
  insight: { headline: string; bullets: string[]; tone: 'neutral' | 'positive' | 'negative' } | null;
}

export interface ConversationContext {
  selectedWidgetId: string | null;
  widgets: WidgetSpec[];
  rowCounts: Record<string, number>;
  lastQueryPlan: QueryPlan | null;
  anchor: { x: number; y: number } | null;
}

export interface StageTiming {
  stage: string;
  durationMs: number;
  status: 'ok' | 'skipped' | 'error';
  detail: string | null;
}

export interface QueryTrace {
  queryPlan: QueryPlan;
  sql: string | null;
  params: Record<string, unknown>;
  fingerprint: string | null;
  rowCount: number;
  durationMs: number;
  reusedResult: boolean;
  widgetIds: string[];
}

export interface AgentRunResponse {
  runId: string;
  requestId: string;
  status: 'completed' | 'needs_clarification' | 'failed';
  intent: Intent;
  providerMode: string;
  message: string;
  assumptions: string[];
  notes: string[];
  clarification: { code: string; question: string; choices: string[] } | null;
  widgetsCreated: WidgetSpec[];
  widgetsUpdated: WidgetSpec[];
  results: Record<string, QueryResult>;
  queries: QueryTrace[];
  mapping: Record<string, string[]>;
  trace: { rule: string; detail: string }[];
  stages: StageTiming[];
  durationMs: number;
}

export interface QueryExecution {
  queryPlan: QueryPlan;
  compiled: { sql: string; params: Record<string, unknown>; fingerprint: string };
  result: QueryResult;
  durationMs: number;
  assumptions: string[];
}

export interface CanvasDocument {
  schemaVersion: number;
  viewport: { x: number; y: number; zoom: number };
  widgets: WidgetSpec[];
}

export interface CanvasSummary {
  canvasId: string;
  appId: string;
  title: string;
  ownerId: string;
  version: number;
  widgetCount: number;
  updatedAt: string;
}

export interface CanvasResponse extends CanvasSummary {
  canEdit?: boolean;
  canShare?: boolean;
  schemaVersion: number;
  createdAt: string;
  document: CanvasDocument;
}

export interface Page<T> {
  items: T[];
  total: number;
  limit: number;
  offset: number;
}

export interface SemanticCatalog {
  appId: string;
  appName: string;
  datasets: {
    dataset: {
      id: string;
      label: string;
      description: string;
      metrics: { id: string; label: string; unit: string }[];
      dimensions: { id: string; label: string }[];
    };
    minDate: string;
    maxDate: string;
  }[];
}
