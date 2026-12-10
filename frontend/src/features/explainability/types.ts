export interface ExplainabilityResponse {
  prediction_id: number;
  crop: string;
  region: string;
  contributions: Record<string, number> | null;
  top_factor: string;
  summary_text_bn: string;
  source_doc?: string | null;
  trigger_inputs?: Record<string, unknown> | null;
  verified?: boolean;
}
