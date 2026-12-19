import {
  CatalogApi, StandardsApi, ExtractApi, PipelineApi, ValidateApi, AnalysisApi,
  RiskApi, AlertsApi, ScenarioApi, SummaryApi, RagApi,
} from './modules.js';

export { ApiError, BaseApi } from './BaseApi.js';
export * from './modules.js';

/** Singleton gom tất cả lớp API theo module backend. */
export const api = {
  catalog: new CatalogApi(),
  standards: new StandardsApi(),
  extract: new ExtractApi(),
  pipeline: new PipelineApi(),
  validate: new ValidateApi(),
  analysis: new AnalysisApi(),
  risk: new RiskApi(),
  alerts: new AlertsApi(),
  scenario: new ScenarioApi(),
  summary: new SummaryApi(),
  rag: new RagApi(),
};
