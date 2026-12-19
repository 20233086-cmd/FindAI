import { describe, it, expect, vi, beforeEach } from 'vitest';
import {
  CatalogApi, StandardsApi, ExtractApi, PipelineApi, ValidateApi, AnalysisApi, RiskApi,
  AlertsApi, ScenarioApi, SummaryApi, RagApi, BaseApi, ApiError,
} from '../api/index.js';

const B = 'http://x';
let calls;
beforeEach(() => {
  calls = [];
  globalThis.fetch = vi.fn(async (url, opt) => {
    calls.push({ url, opt });
    return { ok: true, status: 200, text: async () => '{"ok":true}' };
  });
});

const last = () => calls[calls.length - 1];
const p = { ma_dn: 'FPT', ky: 2024 };

describe('các lớp Api gọi đúng endpoint', () => {
  it('kế thừa BaseApi', () => {
    expect(new CatalogApi(B)).toBeInstanceOf(BaseApi);
  });
  it('catalog', async () => {
    const a = new CatalogApi(B);
    await a.health(); expect(last().url).toBe(`${B}/api/v1/health`);
    await a.danhMuc(); expect(last().url).toBe(`${B}/api/v1/danh-muc`);
    await a.items({ ...p, bao_cao: 'BS' }); expect(last().url).toBe(`${B}/api/v1/items?ma_dn=FPT&ky=2024&bao_cao=BS`);
    await a.ratios({ ma_dn: 'FPT', ky: '' }); expect(last().url).toBe(`${B}/api/v1/ratios?ma_dn=FPT`);
  });
  it('standards', async () => {
    const a = new StandardsApi(B);
    await a.list(); expect(last().url).toBe(`${B}/api/v1/standards`);
    await a.normalize({ nhan: 'x' }); expect(last().url).toBe(`${B}/api/v1/standards/normalize`);
    expect(last().opt.method).toBe('POST');
  });
  it('extract + pipeline + validate', async () => {
    const e = new ExtractApi(B);
    await e.uploadFile(new Blob(['x']), { ma_dn: 'FPT', ky: 2024 });
    expect(last().url).toBe(`${B}/api/v1/extract/upload`);
    expect(last().opt.body).toBeInstanceOf(FormData);
    await e.files(); expect(last().url).toBe(`${B}/api/v1/extract/files`);
    const pl = new PipelineApi(B);
    await pl.run(); expect(last().url).toBe(`${B}/api/v1/pipeline/run`);
    await pl.status(); expect(last().url).toBe(`${B}/api/v1/pipeline/status`);
    await new ValidateApi(B).canDoi({ ket_qua: 'lech' }); expect(last().url).toBe(`${B}/api/v1/validate/can-doi?ket_qua=lech`);
  });
  it('analysis, risk, alerts', async () => {
    const a = new AnalysisApi(B);
    await a.dupont(p); expect(last().url).toBe(`${B}/api/v1/analysis/dupont?ma_dn=FPT&ky=2024`);
    await a.trend(p); expect(last().url).toContain('/api/v1/analysis/trend?');
    await a.structure(p); expect(last().url).toContain('/api/v1/analysis/structure?');
    await a.benchmark({ ...p, peers: 'VNM' }); expect(last().url).toContain('/api/v1/analysis/benchmark?');
    await new RiskApi(B).scores(p); expect(last().url).toBe(`${B}/api/v1/risk/scores?ma_dn=FPT&ky=2024`);
    await new AlertsApi(B).list(p); expect(last().url).toBe(`${B}/api/v1/alerts?ma_dn=FPT&ky=2024`);
  });
  it('scenario, summary, rag', async () => {
    const s = new ScenarioApi(B);
    await s.base(p); expect(last().url).toBe(`${B}/api/v1/scenario/base?ma_dn=FPT&ky=2024`);
    await s.run({ ma_dn: 'FPT' }); expect(last().url).toBe(`${B}/api/v1/scenario`);
    await new SummaryApi(B).tomTat({ ...p, dung_llm: false }); expect(last().url).toBe(`${B}/api/v1/summary?ma_dn=FPT&ky=2024&dung_llm=false`);
    const r = new RagApi(B);
    await r.chat({ cau_hoi: 'a' }); expect(last().url).toBe(`${B}/api/v1/rag/chat`);
    await r.stats(); expect(last().url).toBe(`${B}/api/v1/rag/stats`);
  });
  it('lỗi FastAPI thành ApiError tiếng Việt', async () => {
    globalThis.fetch = vi.fn(async () => ({ ok: false, status: 404, text: async () => '{"detail":"Chưa có ratios.csv"}' }));
    await expect(new CatalogApi(B).ratios()).rejects.toBeInstanceOf(ApiError);
    await expect(new CatalogApi(B).ratios()).rejects.toThrow(/Chưa có dữ liệu/);
  });
});
