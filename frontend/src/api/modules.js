import { BaseApi } from './BaseApi.js';

const V1 = '/api/v1';

export class CatalogApi extends BaseApi {
  health() { return this.get(`${V1}/health`); }
  danhMuc() { return this.get(`${V1}/danh-muc`); }
  items(p) { return this.get(`${V1}/items`, p); }
  ratios(p) { return this.get(`${V1}/ratios`, p); }
}

export class StandardsApi extends BaseApi {
  list() { return this.get(`${V1}/standards`); }
  normalize(body) { return this.post(`${V1}/standards/normalize`, body); }
}

export class ExtractApi extends BaseApi {
  uploadFile(file, { ma_dn, ky, pham_vi = 'hop_nhat' }) {
    const fd = new FormData();
    fd.append('file', file);
    fd.append('ma_dn', ma_dn);
    fd.append('ky', String(ky));
    fd.append('pham_vi', pham_vi);
    return this.upload(`${V1}/extract/upload`, fd);
  }
  files() { return this.get(`${V1}/extract/files`); }
}

export class PipelineApi extends BaseApi {
  run(dap_an = null) { return this.post(`${V1}/pipeline/run`, { dap_an }); }
  status() { return this.get(`${V1}/pipeline/status`); }
}

export class ValidateApi extends BaseApi {
  canDoi(p) { return this.get(`${V1}/validate/can-doi`, p); }
}

export class AnalysisApi extends BaseApi {
  dupont(p) { return this.get(`${V1}/analysis/dupont`, p); }
  trend(p) { return this.get(`${V1}/analysis/trend`, p); }
  structure(p) { return this.get(`${V1}/analysis/structure`, p); }
  benchmark(p) { return this.get(`${V1}/analysis/benchmark`, p); }
}

export class RiskApi extends BaseApi {
  scores(p) { return this.get(`${V1}/risk/scores`, p); }
}

export class AlertsApi extends BaseApi {
  list(p) { return this.get(`${V1}/alerts`, p); }
}

export class ScenarioApi extends BaseApi {
  base(p) { return this.get(`${V1}/scenario/base`, p); }
  run(body) { return this.post(`${V1}/scenario`, body); }
}

export class SummaryApi extends BaseApi {
  tomTat(p) { return this.get(`${V1}/summary`, p); }
}

export class RagApi extends BaseApi {
  chat(body) { return this.post(`${V1}/rag/chat`, body); }
  stats() { return this.get(`${V1}/rag/stats`); }
}
