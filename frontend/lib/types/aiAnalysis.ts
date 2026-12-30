/**
 * Public TypeScript contracts for AI log analysis.
 *
 * Based on backend/app/schemas/ai_analysis.py
 * and existing frontend analysis history mappings.
 */

// =============================================================================
// SELECTED ERROR REQUEST
// =============================================================================

export interface AISelectedError {
  error_id: string;
  tier: string;
  log_type: string;

  server?: string;
  file_name?: string;
  file_path?: string;
  title?: string;
  severity?: string;
  timestamp?: string;

  start_line?: number | null;
  end_line?: number | null;
  total_lines?: number | null;

  error_content?: string;
  lines?: Record<string, unknown>[];
}

// =============================================================================
// AI ANALYSIS REQUEST
// =============================================================================

export interface AIAnalysisRequest {
  request_id?: string | null;

  selected_errors: AISelectedError[];

  custom_prompt?: string | null;

  metadata?: Record<string, unknown>;
}

// =============================================================================
// ANALYSIS SOURCE
// =============================================================================

export type AIAnalysisSource =
  | "rag"
  | "llm"
  | "llm_pending"
  | "unknown";

// =============================================================================
// ANALYSIS STATUS
// =============================================================================

export type AIAnalysisStatus =
  | "processing"
  | "completed"
  | "error";

// =============================================================================
// PROGRESS STATUS
// =============================================================================

export type AIProgressStatus =
  | "started"
  | "running"
  | "completed"
  | "skipped"
  | "failed";

// =============================================================================
// EVIDENCE
// =============================================================================

export interface AIEvidence {
  line_number: number | null;
  content: string;
  explanation: string;
}

// =============================================================================
// TEST RESULT
// =============================================================================

export interface AITestResult {
  test_steps: string[];
  expected_result: string;
  status: string;
}

// =============================================================================
// AI ANALYSIS RESULT
// =============================================================================

export interface AIAnalysisResult {
  error_id: string;
  tier: string;
  log_type: string;

  server: string;
  file_name: string;
  title: string;
  severity: string;
  timestamp: string;

  start_line: number | null;
  end_line: number | null;

  // Analysis source
  source: string;

  // RAG information
  rag_match: boolean;
  rag_knowledge_id: number | null;
  rag_similarity: number | null;
  confidence: string;

  // Analysis information
  analysis_status?: string;
  error_summary?: string;
  component?: string;
  error_category?: string;

  // Root cause
  root_cause: string;
  root_cause_evidence: AIEvidence[];

  // Solution and optimization
  solution: string;
  optimization: string;

  // Source code analysis
  source_code_analysis: string;
  source_file: string | null;
  source_line_number: number | null;

  // Testing
  test_result: AITestResult;

  // Jira
  jira_description: string;

  // Supporting evidence
  evidence: AIEvidence[];

  // Result status
  status: string;
  error: string | null;
}

// =============================================================================
// AI PROGRESS EVENT RESPONSE
// =============================================================================

export interface AIProgressEvent {
  task_id: string;
  status: string;
  progress: number;
  message: string;
  timestamp: string | null;
}

// =============================================================================
// AI ANALYSIS RESPONSE
// =============================================================================

export interface AIAnalysisResponse {
  request_id: string;

  analysis_run_id: string | null;

  status: AIAnalysisStatus;

  current_task: string;
  progress: number;

  total_errors: number;
  completed_errors: number;

  final_results: AIAnalysisResult[];

  progress_events: AIProgressEvent[];

  messages: string[];

  error: string | null;
}