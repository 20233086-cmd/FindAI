export class ApiError extends Error {
  constructor(message, status = 0, detail = null) {
    super(message);
    this.name = 'ApiError';
    this.status = status;
    this.detail = detail;
  }
}

const VI_STATUS = {
  400: 'Yêu cầu không hợp lệ',
  404: 'Chưa có dữ liệu. Hãy chạy pipeline trước',
  409: 'Tác vụ đang chạy',
  422: 'Dữ liệu gửi lên chưa hợp lệ',
  500: 'Lỗi máy chủ',
  503: 'Dịch vụ chưa sẵn sàng hoặc thiếu dữ liệu',
};

/** Lớp cơ sở: đóng gói base URL, fetch và xử lý lỗi. Lớp con chỉ khai báo endpoint của module mình. */
export class BaseApi {
  #base;

  constructor(base) {
    const env = typeof import.meta !== 'undefined' && import.meta.env ? import.meta.env.VITE_API_URL : undefined;
    this.#base = String(base || env || 'http://localhost:8000').replace(/\/$/, '');
  }

  get baseUrl() {
    return this.#base;
  }

  url(path, params) {
    const q = new URLSearchParams();
    Object.entries(params || {}).forEach(([k, v]) => {
      if (v !== undefined && v !== null && v !== '') q.set(k, String(v));
    });
    const s = q.toString();
    return `${this.#base}${path}${s ? `?${s}` : ''}`;
  }

  async #request(url, options) {
    let res;
    try {
      res = await fetch(url, options);
    } catch (e) {
      throw new ApiError(`Không kết nối được API tại ${this.#base}. Hãy bật backend.`, 0);
    }
    let body = null;
    const text = await res.text();
    if (text) {
      try { body = JSON.parse(text); } catch { body = text; }
    }
    if (!res.ok) throw new ApiError(BaseApi.describe(res.status, body), res.status, body && body.detail !== undefined ? body.detail : body);
    return body;
  }

  static describe(status, body) {
    const d = body && typeof body === 'object' ? body.detail : body;
    let msg = '';
    if (typeof d === 'string') msg = d;
    else if (Array.isArray(d)) msg = d.map((x) => x.msg || JSON.stringify(x)).join('; ');
    else if (d && typeof d === 'object') msg = d.thong_bao || JSON.stringify(d);
    const base = VI_STATUS[status] || `Lỗi ${status}`;
    return msg ? `${base}: ${msg}` : base;
  }

  get(path, params) {
    return this.#request(this.url(path, params));
  }

  post(path, body) {
    return this.#request(this.url(path), {
      method: 'POST',
      headers: { 'Content-Type': 'application/json' },
      body: JSON.stringify(body ?? {}),
    });
  }

  upload(path, formData) {
    return this.#request(this.url(path), { method: 'POST', body: formData });
  }
}
