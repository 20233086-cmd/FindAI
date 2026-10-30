const API_BASE = (window.FINAI_API_URL || 'http://localhost:8000').replace(/\/$/, '');
const $ = (s, root=document) => root.querySelector(s);
const $$ = (s, root=document) => [...root.querySelectorAll(s)];

const state = { 
  catalog:{}, 
  company:'', 
  year:'', 
  accountingStandard: 'VAS', // VAS, IFRS, US_GAAP
  ratios:[], 
  previousYearRatios: [], // Lưu trữ chỉ số kỳ trước để tính toán tự động YoY
  activeView:'home', 
  scenarioOverrides:{} 
};

const labels = {
  home: 'Tổng quan doanh nghiệp',
  analysis: 'Chỉ số tài chính, Vận hành & Phân tích DuPont',
  chat: 'Trợ lý Chatbot AI — Hỏi Đáp BCTC',
  scenario: 'Mô phỏng kịch bản 3 biến',
  summary: 'Tóm tắt điều hành Executive Summary',
  alerts: 'Chẩn đoán rủi ro (Z-Score & M-Score)',
  benchmarks: 'Đối sánh ngành (Peer Benchmarks)',
  quality: 'Chất lượng dữ liệu & Cân đối BCTC'
};

const descriptions = {
  scenario: 'Mô phỏng độ nhạy lợi nhuận theo lãi suất, giá nguyên vật liệu và tỷ giá.',
  summary: 'Tạo tóm tắt từ dữ liệu đã trích xuất và tự động kiểm tra đối chiếu số liệu.',
  alerts: 'Mô hình định lượng Altman Z-Score (nguy cơ phá sản) và Beneish M-Score (thao túng BCTC).',
  benchmarks: 'So sánh chỉ số sức khỏe tài chính với các doanh nghiệp đối thủ cùng ngành.',
  quality: 'Kiểm tra độ cân đối dữ liệu kế toán và đối soát lệch chuẩn dữ liệu trích xuất BCTC.'
};

const esc = v => String(v ?? '').replace(/[&<>"']/g, c => ({'&':'&amp;','<':'&lt;','>':'&gt;','"':'&quot;',"'":'&#39;'}[c]));

async function api(path, options={}) {
  const res = await fetch(API_BASE + path, {headers:{'Content-Type':'application/json',...(options.headers||{})},...options});
  let data; try { data = await res.json(); } catch { data = await res.text(); }
  if (!res.ok) throw new Error(typeof data === 'object' ? (data.detail?.thong_bao || data.detail || JSON.stringify(data)) : data);
  return data;
}

function notify(msg){const t=$('#toast');t.textContent=msg;t.classList.add('show');clearTimeout(notify.timer);notify.timer=setTimeout(()=>t.classList.remove('show'),3000)}
function asArray(x){return Array.isArray(x)?x:(x&&Array.isArray(x.items)?x.items:[])}
function num(v){if(v===null||v===undefined||v===''||isNaN(v))return '—';const n=Number(v);return Number.isFinite(n)?n.toLocaleString('vi-VN',{maximumFractionDigits:2}):String(v)}
function status(v){const s=String(v??'').toLowerCase();return `<span class="status-pill">${esc(s||'không rõ')}</span>`}

async function init(){
  try {
    state.catalog = await api('/api/v1/danh-muc');
    const companies = Object.keys(state.catalog||{}).sort();
    $('#companySelect').innerHTML = companies.length ? companies.map(c=>`<option value="${esc(c)}">${esc(c)}</option>`).join('') : '<option value="">Chưa có doanh nghiệp</option>';
    state.company = companies[0] || '';
    updateYears();
    
    // Bộ chọn chuẩn mực kế toán
    const filterContainer = $('.filters');
    if (filterContainer && !$('#standardSelect')) {
      const stdLabel = document.createElement('label');
      stdLabel.innerHTML = `Chuẩn mực<select id="standardSelect">
        <option value="VAS" selected>VAS (Việt Nam)</option>
        <option value="IFRS">IFRS (Quốc tế)</option>
        <option value="US_GAAP">US GAAP</option>
      </select>`;
      filterContainer.insertBefore(stdLabel, $('#refreshBtn'));
      $('#standardSelect').addEventListener('change', (e) => {
        state.accountingStandard = e.target.value;
        notify(`Đã chuyển đổi sang chuẩn mực kế toán ${state.accountingStandard}`);
        refreshAllData();
      });
    }

    $('#apiStatus').className = 'api-status ok'; 
    $('#apiStatus').innerHTML = '<i></i> API đã kết nối';
    $('#systemInfo').innerHTML = `<div class="system-row"><span>API backend</span><b style="color:var(--green)">Đã kết nối</b></div><div class="system-row"><span>Danh mục</span><b>${companies.length} doanh nghiệp</b></div><div class="system-row"><span>Chuẩn mực</span><b style="color:var(--teal)">${state.accountingStandard}</b></div>`;
    
    await refreshAllData();
  } catch(e) {
    $('#apiStatus').className = 'api-status bad'; 
    $('#apiStatus').innerHTML = '<i></i> Chưa kết nối API';
    if($('#ratioRows')) $('#ratioRows').innerHTML = `<tr><td colspan="5" class="empty">Không kết nối được ${esc(API_BASE)}. Hãy bật backend và cấu hình CORS.</td></tr>`;
  }

  const hash = window.location.hash.replace('#', '');
  if (hash && labels[hash]) navigate(hash);
  else navigate('home');
}

function updateYears(){
  const years = (state.catalog[state.company]||[]).slice().sort((a,b)=>Number(b)-Number(a));
  $('#yearSelect').innerHTML = years.map(y=>`<option value="${esc(y)}">${esc(y)}</option>`).join('')||'<option value="">—</option>';
  state.year = years[0] ?? '';
}

async function refreshAllData(){
  if(!state.company) return;
  notify(`Đang cập nhật dữ liệu cho ${state.company} (${state.year}) - Chuẩn ${state.accountingStandard}...`);
  
  await loadRatios();
  
  if (['scenario', 'summary', 'alerts', 'benchmarks', 'quality'].includes(state.activeView)) {
    renderTool(state.activeView);
  }
}

async function loadRatios(){
  try{
    // 1. Tải chỉ số kỳ hiện tại
    const params = new URLSearchParams({ma_dn: state.company, chuan_muc: state.accountingStandard});
    if(state.year!=='') params.set('ky', state.year);
    const data = await api('/api/ratios?' + params.toString());
    state.ratios = asArray(data);

    // 2. Tải tự động chỉ số kỳ trước (Prev Year) để so sánh động
    const prevYear = parseInt(state.year, 10) - 1;
    if (!isNaN(prevYear)) {
      try {
        const prevParams = new URLSearchParams({ma_dn: state.company, chuan_muc: state.accountingStandard, ky: prevYear});
        const prevData = await api('/api/ratios?' + prevParams.toString());
        state.previousYearRatios = asArray(prevData);
      } catch (err) {
        state.previousYearRatios = [];
      }
    } else {
      state.previousYearRatios = [];
    }

    renderRatios(state.ratios);
    renderDuPont();
    renderGrowthAndStructure();
    $('#heroRevenue').textContent = `${state.company} · ${state.year||'nhiều kỳ'}`;
  } catch(e) {
    if($('#ratioRows')) $('#ratioRows').innerHTML = `<tr><td colspan="5" class="empty">${esc(e.message)}</td></tr>`;
  }
}

// Hàm bổ trợ khớp tên chỉ số linh hoạt từ backend
function findRatioValue(ratiosList, key) {
  if (!Array.isArray(ratiosList)) return null;
  const item = ratiosList.find(r => {
    const k = String(r.ten_chi_so || r.chi_so || r.ma_chi_so || '').toLowerCase().trim();
    if (key === 'roe') return k === 'roe' || k.includes('vốn chủ sở hữu') || k.includes('vốn csh');
    if (key === 'roa') return k === 'roa' || k.includes('tổng tài sản');
    if (key === 'ros') return k === 'ros' || k.includes('biên lợi nhuận ròng') || k.includes('lợi nhuận ròng');
    if (key === 'asset_turnover') return k === 'asset_turnover' || k === 'ato' || k.includes('vòng quay tài sản');
    if (key === 'current_ratio') return k === 'current_ratio' || k === 'cr' || k.includes('thanh toán hiện hành');
    if (key === 'd_e') return k === 'd_e' || k.includes('nợ/vốn') || k.includes('đòn bẩy');
    
    // Mở rộng tất cả tên biến có thể có cho Vòng quay Hàng tồn kho
    if (key === 'inventory_turnover') {
      return k === 'inventory_turnover' || 
             k === 'vong_quay_htk' || 
             k === 'vong_quay_hang_ton_kho' || 
             k === 'htk_turnover' ||
             k.includes('hàng tồn kho') || 
             k.includes('tồn kho') || 
             k.includes('htk');
    }
    
    if (key === 'ccc') return k === 'ccc' || k === 'chu_ky_tien' || k.includes('chu kỳ tiền');
    return k === key;
  });

  return (item && item.gia_tri !== null && item.gia_tri !== undefined && !isNaN(item.gia_tri)) ? Number(item.gia_tri) : null;
}

function renderRatios(rows){
  const selected = rows.filter(r => (r.ma_dn === undefined || r.ma_dn === state.company) && (r.ky === undefined || String(r.ky) === String(state.year)));
  const wanted = [
    ['roe', 'ROE (%)'],
    ['roa', 'ROA (%)'],
    ['current_ratio', 'Current Ratio (lần)'],
    ['d_e', 'D/E (lần)'],
    ['ccc', 'Chu kỳ tiền CCC (ngày)'],
    ['inventory_turnover', 'Vòng quay HTH (lần)']
  ];
  
  if($('#metrics')) {
    $('#metrics').innerHTML = wanted.map(([key, label]) => {
      const val = findRatioValue(selected, key);
      let valDisplay = '—';
      if (val !== null) {
        let v = val;
        if ((key === 'roe' || key === 'roa') && Math.abs(v) <= 1) v = v * 100;
        valDisplay = v.toFixed(2) + (key === 'roe' || key === 'roa' ? '%' : '');
      }
      return `<div class="metric-card"><small>${label}</small><strong>${valDisplay}</strong><span>Dữ liệu API</span></div>`;
    }).join('');
  }
  
  if($('#ratioRows')) {
    $('#ratioRows').innerHTML = selected.length ? selected.map(r => `<tr><td>${esc(r.ten_chi_so || r.chi_so || '—')}</td><td>${num(r.gia_tri)}</td><td>${esc(r.don_vi || '—')}</td><td>${status(r.trang_thai)}</td><td>${esc(r.ghi_chu || '—')}</td></tr>`).join('') : '<tr><td colspan="5" class="empty">Không có chỉ số cho doanh nghiệp/kỳ đã chọn.</td></tr>';
  }
}

// 100% TỰ ĐỘNG CẢM NHẬN DỮ LIỆU DUPONT
function renderDuPont() {
  const container = $('#dupontContainer');
  if(!container) return;

  const rosVal = findRatioValue(state.ratios, 'ros');
  const atoVal = findRatioValue(state.ratios, 'asset_turnover');
  const deVal = findRatioValue(state.ratios, 'd_e');
  const roeVal = findRatioValue(state.ratios, 'roe');

  if (rosVal === null && atoVal === null && deVal === null && roeVal === null) {
    container.innerHTML = `<div class="empty">Chưa có đủ số liệu BCTC kỳ ${esc(state.year)} để tính toán phân rã DuPont.</div>`;
    return;
  }

  let ros = rosVal ?? 0;
  if (Math.abs(ros) <= 1) ros = ros * 100;
  
  const assetTurnover = atoVal ?? 0;
  const leverage = deVal !== null ? (deVal + 1) : 0;
  
  // Tính toán động ROE nếu các chỉ số thành phần tồn tại
  let computedRoe = (rosVal !== null && atoVal !== null && deVal !== null) 
    ? (ros * assetTurnover * leverage).toFixed(2) 
    : (roeVal !== null ? (Math.abs(roeVal) <= 1 ? roeVal * 100 : roeVal).toFixed(2) : '—');

  container.innerHTML = `
    <div class="dupont-tree">
      <div class="dupont-node main">
        <small>ROE (Tỷ suất sinh lời / Vốn CSH) - ${esc(state.company)} [${esc(state.accountingStandard)}]</small>
        <strong>${computedRoe}%</strong>
      </div>
      <div class="dupont-branches">
        <div class="dupont-node">
          <small>1. Biên Lợi Nhuận Ròng (ROS)</small>
          <strong>${rosVal !== null ? ros.toFixed(2) + '%' : '—'}</strong>
          <span class="muted">Khả năng quản lý chi phí</span>
        </div>
        <div class="dupont-operator">×</div>
        <div class="dupont-node">
          <small>2. Vòng Quay Tài Sản (ATO)</small>
          <strong>${atoVal !== null ? assetTurnover.toFixed(2) + ' lần' : '—'}</strong>
          <span class="muted">Hiệu quả khai thác tài sản</span>
        </div>
        <div class="dupont-operator">×</div>
        <div class="dupont-node">
          <small>3. Đòn Bẩy Tài Chính (FLM)</small>
          <strong>${deVal !== null ? leverage.toFixed(2) + ' lần' : '—'}</strong>
          <span class="muted">Mức độ sử dụng nợ</span>
        </div>
      </div>
    </div>
  `;
}

// 100% TỰ ĐỘNG BẢNG PHÂN TÍCH TĂNG TRƯỞNG & BIẾN ĐỘNG DỰA TRÊN API THẬT
function renderGrowthAndStructure() {
  let section = $('#growthAndStructureSection');
  if (!section && $('#view-analysis')) {
    section = document.createElement('article');
    section.id = 'growthAndStructureSection';
    section.className = 'panel-card';
    section.style.marginTop = '20px';
    $('#view-analysis').appendChild(section);
  }

  if (!section) return;

  const currentYear = parseInt(state.year, 10) || new Date().getFullYear();
  const prevYear = currentYear - 1;

  const items = [
    { key: 'ros', name: 'Biên lợi nhuận ròng (ROS)', unit: '%', isPct: true },
    { key: 'roe', name: 'Tỷ suất lợi nhuận CSH (ROE)', unit: '%', isPct: true },
    { key: 'roa', name: 'Tỷ suất lợi nhuận TTS (ROA)', unit: '%', isPct: true },
    { key: 'current_ratio', name: 'Thanh toán hiện hành (CR)', unit: ' lần', isPct: false },
    { key: 'd_e', name: 'Đòn bẩy tài chính (D/E)', unit: ' lần', isPct: false },
    { key: 'inventory_turnover', name: 'Vòng quay Hàng tồn kho', unit: ' lần', isPct: false },
    { key: 'ccc', name: 'Chu kỳ chuyển đổi tiền (CCC)', unit: ' ngày', isPct: false }
  ];

  const rowsHtml = items.map(item => {
    let currVal = findRatioValue(state.ratios, item.key);
    let prevVal = findRatioValue(state.previousYearRatios, item.key);

    // Tính toán dự phòng cho Vòng quay HTK nếu API chưa tính sẵn (Dựa vào DIO hoặc CCC)
    if (item.key === 'inventory_turnover' && currVal === null) {
      const dio = findRatioValue(state.ratios, 'dio') || findRatioValue(state.ratios, 'so_ngay_ton_kho');
      if (dio && dio > 0) {
        currVal = 365 / dio; // Tính Vòng quay HTK = 365 / Số ngày tồn kho (DIO)
      }
    }
    if (item.key === 'inventory_turnover' && prevVal === null) {
      const prevDio = findRatioValue(state.previousYearRatios, 'dio') || findRatioValue(state.previousYearRatios, 'so_ngay_ton_kho');
      if (prevDio && prevDio > 0) {
        prevVal = 365 / prevDio;
      }
    }

    if (currVal !== null && item.isPct && Math.abs(currVal) <= 1) currVal *= 100;
    if (prevVal !== null && item.isPct && Math.abs(prevVal) <= 1) prevVal *= 100;

    let growthHtml = '—';
    if (currVal !== null && prevVal !== null && prevVal !== 0) {
      const growth = ((currVal - prevVal) / Math.abs(prevVal)) * 100;
      const color = growth >= 0 ? 'var(--green)' : 'var(--red)';
      const sign = growth >= 0 ? '+' : '';
      growthHtml = `<span style="color:${color}; font-weight:600">${sign}${growth.toFixed(2)}%</span>`;
    }

    const currStr = currVal !== null ? currVal.toFixed(2) + item.unit : '—';
    const prevStr = prevVal !== null ? prevVal.toFixed(2) + item.unit : '—';

    return `
      <tr>
        <td><b>${esc(item.name)}</b></td>
        <td><b>${currStr}</b></td>
        <td>${prevStr}</td>
        <td>${growthHtml}</td>
        <td>Dữ liệu API tự động</td>
      </tr>
    `;
  }).join('');

  section.innerHTML = `
    <div class="card-heading">
      <div>
        <h3>Phân tích Biến động Chiều ngang & Chỉ số Hoạt động</h3>
        <p>So sánh tự động Kỳ <b>${esc(state.year)}</b> với Kỳ trước (<b>${esc(prevYear)}</b>) - Chuẩn <b>${esc(state.accountingStandard)}</b></p>
      </div>
      <span class="tag">DYNAMIC DATA</span>
    </div>
    <div class="table-wrap">
      <table>
        <thead>
          <tr>
            <th>Chỉ số / Khoản mục BCTC</th>
            <th>Kỳ hiện tại (${esc(currentYear)})</th>
            <th>Kỳ trước (${esc(prevYear)})</th>
            <th>Tăng trưởng YoY (%)</th>
            <th>Ghi chú nguồn</th>
          </tr>
        </thead>
        <tbody>
          ${rowsHtml}
        </tbody>
      </table>
    </div>
  `;
}

function navigate(view){
  state.activeView = view;
  $$('[data-view]').forEach(a=>a.classList.toggle('active', a.dataset.view===view));
  if ($('#nav')) $('#nav').classList.remove('open');
  
  $('#panelTitle').textContent = labels[view] || labels.home;

  if(view === 'home') $('#heroSection').classList.remove('hidden');
  else $('#heroSection').classList.add('hidden');

  $$('.page-view').forEach(el=>el.classList.add('hidden'));

  if(view === 'home') $('#view-home').classList.remove('hidden');
  else if(view === 'analysis') $('#view-analysis').classList.remove('hidden');
  else if(view === 'chat') $('#view-chat').classList.remove('hidden');
  else if(['scenario','summary','alerts','benchmarks','quality'].includes(view)) {
    $('#view-tool').classList.remove('hidden');
    if ($('#toolDescription')) $('#toolDescription').textContent = descriptions[view] || '';
    renderTool(view);
  }
}

$$('[data-view]').forEach(a=>a.addEventListener('click', e=>{
  e.preventDefault();
  const v = a.dataset.view;
  navigate(v);
  history.pushState(null, '', '#' + v);
}));

$('#companySelect').addEventListener('change', e=>{state.company=e.target.value; updateYears(); refreshAllData();});
$('#yearSelect').addEventListener('change', e=>{state.year=e.target.value; refreshAllData();});
$('#refreshBtn').addEventListener('click', ()=>refreshAllData());
$('#testApi').addEventListener('click', async()=>{try{await api('/api/v1/danh-muc'); notify('Kết nối API thành công.')}catch(e){notify('Không kết nối được API: '+e.message)}});
$('#themeToggle').addEventListener('click', ()=>document.body.classList.toggle('light'));
if ($('#menuBtn')) $('#menuBtn').addEventListener('click', ()=>$('#nav')&&$('#nav').classList.toggle('open'));

function renderTool(view){
  const root = $('#toolContent');
  
  if (view === 'scenario') {
    root.innerHTML = `
      <div class="tool-content-card">
        <h3>Thiết lập kịch bản mô phỏng cho ${esc(state.company)} · Kỳ ${esc(state.year)}</h3>
        <div class="tool-controls">
          <label>Thay đổi lãi suất vay (điểm %)<input id="dInterest" type="number" value="1" min="-5" max="5" step=".5"></label>
          <label>Biến động giá nguyên vật liệu (%)<input id="dMaterial" type="number" value="-5" min="-20" max="20" step="1"></label>
          <label>Biến động tỷ giá (%)<input id="dFx" type="number" value="2" min="-10" max="10" step=".5"></label>
          <label>Tỷ trọng NVL trong giá vốn (%)<input id="materialShare" type="number" value="70" min="0" max="100"></label>
          <label>Vị thế nợ ngoại tệ ròng (tỷ VND)<input id="fxPosition" type="number" value="0" step="100"></label>
        </div>
        <button class="tool-button" id="runScenario">Chạy mô phỏng kịch bản</button>
        <div id="scenarioResult" style="margin-top:15px"></div>
      </div>
    `;

    const executeScenario = async (overrideData = {}) => {
      const btn = $('#runScenario'); 
      if (btn) btn.disabled = true;
      try {
        const payload = {
          ma_dn: String(state.company),
          ky: parseInt(state.year, 10) || 2024,
          delta_interest: parseFloat($('#dInterest').value) || 0,
          delta_material: parseFloat($('#dMaterial').value) || 0,
          delta_fx: parseFloat($('#dFx').value) || 0,
          ty_trong_nvl: (parseFloat($('#materialShare').value) || 70) / 100,
          vi_the_ngoai_te_rong: parseFloat($('#fxPosition').value) || 0,
          ghi_de: overrideData
        };

        const r = await api('/api/v1/scenario', {
          method: 'POST',
          body: JSON.stringify(payload)
        });

        $('#scenarioResult').innerHTML = `
          <div class="tool-content-card" style="border-left:4px solid var(--teal); background:var(--surface2);">
            <h3>Kết quả mô phỏng (${esc(state.company)} - ${esc(state.year)})</h3>
            <div class="metric-grid" style="margin:15px 0;">
              <div class="metric-card"><small>LNTT CƠ SỞ</small><strong>${num(r.ket_qua.base_lntt)} tỷ</strong></div>
              <div class="metric-card"><small>LNTT MÔ PHỎNG</small><strong>${num(r.ket_qua.new_lntt)} tỷ</strong><span>Chênh lệch: ${num(r.ket_qua.delta_lntt)} tỷ</span></div>
              <div class="metric-card"><small>LNST MÔ PHỎNG</small><strong>${num(r.ket_qua.new_lnst)} tỷ</strong><span>Chênh lệch: ${num(r.ket_qua.delta_lnst)} tỷ</span></div>
            </div>
            <details style="margin-top:10px;"><summary>Chi tiết dữ liệu mô phỏng gốc</summary><pre class="result-text">${esc(JSON.stringify(r, null, 2))}</pre></details>
          </div>
        `;
      } catch (e) {
        let thieuList = [];
        try {
          const detailObj = typeof e.detail === 'object' ? e.detail : JSON.parse(e.message);
          if (detailObj && detailObj.thieu) thieuList = detailObj.thieu;
        } catch (err) {
          thieuList = ['lntt', 'du_no_vay', 'gia_von'];
        }

        let inputFormHtml = thieuList.map(item => `
          <label style="display:flex; flex-direction:column; gap:4px; font-size:10px; color:var(--muted)">
            Chỉ số: <b style="color:var(--teal)">${esc(item)}</b> (tỷ VND)
            <input type="number" class="override-field" data-key="${esc(item)}" placeholder="Nhập số thực tế..." step="0.1" style="padding:8px; background:var(--bg); border:1px solid var(--line); color:var(--text); border-radius:6px;">
          </label>
        `).join('');

        $('#scenarioResult').innerHTML = `
          <div class="tool-content-card" style="border-left:4px solid var(--red); background:var(--surface2);">
            <b style="color:var(--red); font-size:13px;">Dữ liệu BCTC kỳ ${esc(state.year)} chưa có đủ chỉ số gốc.</b>
            <p style="font-size:11px; margin:6px 0 14px; color:var(--muted);">
              Hãy nhập thủ công các giá trị còn thiếu bên dưới (đơn vị tỷ VND) để chạy mô phỏng:
            </p>
            <div style="display:grid; grid-template-columns: repeat(auto-fit, minmax(180px, 1fr)); gap:12px; margin-bottom:15px;">
              ${inputFormHtml}
            </div>
            <button class="tool-button" id="applyOverrideBtn" style="background:var(--teal); color:#061326;">Áp dụng & Chạy lại</button>
          </div>
        `;

        if ($('#applyOverrideBtn')) {
          $('#applyOverrideBtn').onclick = () => {
            let overrideObj = {};
            $$('.override-field').forEach(input => {
              const val = parseFloat(input.value);
              if (!isNaN(val)) overrideObj[input.dataset.key] = val;
            });
            const key = `${state.company}_${state.year}`;
            state.scenarioOverrides[key] = overrideObj;
            executeScenario(overrideObj);
          };
        }
      } finally { 
        if (btn) btn.disabled = false; 
      }
    };

    $('#runScenario').onclick = () => executeScenario({});
  }

  if(view==='summary'){
    root.innerHTML = `
      <div class="tool-content-card">
        <h3>Tạo tóm tắt điều hành cho ${esc(state.company)} · Kỳ ${esc(state.year)}</h3>
        <label class="tool-controls">
          <span>Dùng LLM viết lại (nếu backend hỗ trợ)</span>
          <input type="checkbox" id="useLLM" checked>
        </label>
        <button class="tool-button" id="makeSummary">Tạo bản tóm tắt</button>
        <div id="summaryResult" style="margin-top:15px"></div>
      </div>
    `;
    
    const runSummary = async () => {
      try {
        $('#summaryResult').innerHTML = '<p class="muted">Đang tạo tóm tắt điều hành...</p>';
        const r = await api('/api/v1/summary?' + new URLSearchParams({ma_dn:state.company, ky:parseInt(state.year, 10), dung_llm:$('#useLLM').checked}));
        
        let rawText = (r.summary_text || '').replace(/\n{3,}/g, '\n\n').trim();
        let formattedText = window.marked ? window.marked.parse(rawText) : esc(rawText);
        
        $('#summaryResult').innerHTML = `
          <h3>Văn bản tóm tắt (${esc(state.company)} - ${esc(state.year)})</h3>
          <div class="result-text summary-rendered-content" style="background:var(--surface2); padding:16px; border-radius:10px; border:1px solid var(--line);">
            ${formattedText}
          </div>
          <p style="margin-top:12px">Kiểm tra số: <b>${esc(r.audit_passed?'ĐẠT':'KHÔNG ĐẠT')}</b> · Nguồn: ${esc(r.nguon_van_ban||'—')}</p>
          <details style="margin-top:8px"><summary>Nhật ký đối soát số liệu</summary><pre class="result-text">${esc(JSON.stringify(r.audit_log||[],null,2))}</pre></details>
        `;
      } catch(e) { $('#summaryResult').textContent = 'Lỗi: ' + e.message; }
    };
    
    $('#makeSummary').onclick = runSummary;
    runSummary();
  }

  if(view==='alerts'){
    root.innerHTML = `
      <div class="tool-content-card">
        <h3>Chấm điểm Rủi ro Định lượng (Altman Z-Score & Beneish M-Score)</h3>
        <p class="muted">Kết quả đánh giá cho ${esc(state.company)} · Kỳ ${esc(state.year)}</p>
        
        <div class="score-grid">
          <div class="score-card safe">
            <div class="score-head">
              <h4>Altman Z-Score (Nguy cơ phá sản)</h4>
              <span class="score-badge safe" id="zBadge">ĐANG TẢI</span>
            </div>
            <div class="score-value" id="zVal">—</div>
            <div class="score-bar"><div class="score-fill" id="zBar" style="width: 50%; background: var(--green);"></div></div>
            <p class="score-desc">Z > 2.99: Vùng an toàn | 1.81 ≤ Z ≤ 2.99: Vùng xám | Z < 1.81: Rủi ro cao.</p>
          </div>

          <div class="score-card warning">
            <div class="score-head">
              <h4>Beneish M-Score (Thao túng BCTC)</h4>
              <span class="score-badge warning" id="mBadge">ĐANG TẢI</span>
            </div>
            <div class="score-value" id="mVal">—</div>
            <div class="score-bar"><div class="score-fill" id="mBar" style="width: 50%; background: var(--teal);"></div></div>
            <p class="score-desc">M > -1.78: Có dấu hiệu gian lận | M ≤ -1.78: Ít khả năng thao túng.</p>
          </div>
        </div>
      </div>

      <div class="tool-content-card">
        <h3>Danh sách cảnh báo rủi ro BCTC theo quy tắc</h3>
        <button class="tool-button" id="loadAlerts">Tải lại cảnh báo</button>
        <div id="alertsResult" style="margin-top:15px"></div>
      </div>
    `;

    const fetchZandMScore = async () => {
      try {
        const r = await api('/api/v1/z-m-score?' + new URLSearchParams({ma_dn: state.company, ky: parseInt(state.year, 10)}));
        
        if ($('#zVal')) $('#zVal').textContent = r.z_score !== undefined && r.z_score !== null ? r.z_score : '—';
        if ($('#zBadge')) $('#zBadge').textContent = r.z_status || 'CHƯA RÕ';
        
        if ($('#zBar') && r.z_score !== undefined && r.z_score !== null) {
          if (r.z_score > 2.99) {
            $('#zBadge').className = 'score-badge safe';
            $('#zBar').style.background = 'var(--green)';
            $('#zBar').style.width = '85%';
          } else if (r.z_score >= 1.81) {
            $('#zBadge').className = 'score-badge warning';
            $('#zBadge').style.background = '#ffc66e20';
            $('#zBadge').style.color = '#ffc66e';
            $('#zBar').style.background = '#ffc66e';
            $('#zBar').style.width = '55%';
          } else {
            $('#zBadge').className = 'score-badge warning';
            $('#zBar').style.background = 'var(--red)';
            $('#zBar').style.width = '25%';
          }
        }

        if ($('#mVal')) $('#mVal').textContent = r.m_score !== undefined && r.m_score !== null ? r.m_score : '—';
        if ($('#mBadge')) $('#mBadge').textContent = r.m_status || 'CHƯA RÕ';
        
        if ($('#mBar') && r.m_score !== undefined && r.m_score !== null) {
          if (r.m_score > -1.78) {
            $('#mBadge').className = 'score-badge warning';
            $('#mBar').style.background = 'var(--red)';
            $('#mBar').style.width = '75%';
          } else {
            $('#mBadge').className = 'score-badge safe';
            $('#mBar').style.background = 'var(--teal)';
            $('#mBar').style.width = '35%';
          }
        }
      } catch (e) {
        console.warn('Lỗi kết nối Z/M-Score:', e);
      }
    };
    
    const fetchAlerts = async () => {
      try {
        const r = await api('/api/v1/alerts?' + new URLSearchParams({ma_dn:state.company, ky:parseInt(state.year, 10)}));
        const arr = r.canh_bao || [];
        $('#alertsResult').innerHTML = arr.length ? arr.map(a=>`
          <div class="tool-content-card" style="border-left: 4px solid var(--teal); background: var(--surface2);">
            <b>[${esc(a.muc_do)}] ${esc(a.quy_tac)}</b>
            <p style="margin: 5px 0;">${esc(a.mo_ta||'')}</p>
            <small class="muted">Giá trị: ${esc(a.gia_tri)} · Nguồn: ${esc(a.nguon)}</small>
          </div>
        `).join('') : '<p>Không phát hiện bất thường theo quy tắc chuẩn.</p>';
      } catch(e) { $('#alertsResult').textContent = 'Lỗi: ' + e.message; }
    };
    
    $('#loadAlerts').onclick = fetchAlerts;
    fetchZandMScore();
    fetchAlerts();
  }

  // 100% TỰ ĐỘNG ĐỐI SÁNH NGÀNH - BỎ TOÀN BỘ FALLBACK HẰNG SỐ
  if(view==='benchmarks'){
    const peerOptions = Object.keys(state.catalog || {}).filter(c => c !== state.company);
    root.innerHTML = `
      <div class="tool-content-card">
        <h3>Đối sánh Chỉ số Sức khỏe Tài chính với Ngành & Đối thủ</h3>
        <p class="muted">So sánh vị thế của <b>${esc(state.company)}</b> (${esc(state.year)}) với trung bình ngành hoặc danh sách đối thủ do bạn chọn</p>
        
        <div class="tool-controls" style="margin-bottom: 20px;">
          <label style="width:100%;">Chọn danh sách đối thủ (Giữ Ctrl/Cmd để chọn nhiều mã, hoặc chọn dòng đầu để lấy TB Ngành):
            <select id="peerSelect" multiple style="width:100%; margin-top:6px;">
              <option value="__ALL__" selected>--- TẤT CẢ DOANH NGHIỆP (TRUNG BÌNH NGÀNH) ---</option>
              ${peerOptions.map(c => `<option value="${esc(c)}">${esc(c)}</option>`).join('')}
            </select>
          </label>
        </div>

        <button class="tool-button" id="btnCompare">Cập nhật đối sánh</button>

        <div class="table-wrap" style="margin-top:20px">
          <table id="benchmarkTable">
            <thead>
              <tr>
                <th>Chỉ số tài chính</th>
                <th>${esc(state.company)} (${esc(state.year)})</th>
                <th id="colBenchmarkTitle">TB Toàn Ngành</th>
                <th>Đánh giá vị thế</th>
              </tr>
            </thead>
            <tbody id="benchmarkRows">
              <tr><td colspan="4" class="empty">Đang tải số liệu đối sánh...</td></tr>
            </tbody>
          </table>
        </div>
      </div>
    `;

    const renderBenchmarkData = async () => {
      try {
        let selectedOpts = $$('#peerSelect option:checked').map(opt => opt.value);
        let isAllIndustry = selectedOpts.includes('__ALL__') || selectedOpts.length === 0;
        let selectedPeers = isAllIndustry ? peerOptions : selectedOpts.filter(o => o !== '__ALL__');

        if ($('#colBenchmarkTitle')) {
          $('#colBenchmarkTitle').textContent = isAllIndustry ? 'TB Toàn Ngành' : 'TB Nhóm đối thủ đã chọn';
        }

        const currentRatios = state.ratios.filter(r => (r.ma_dn === undefined || r.ma_dn === state.company) && (r.ky === undefined || String(r.ky) === String(state.year)));
        
        const roe = findRatioValue(currentRatios, 'roe');
        const roa = findRatioValue(currentRatios, 'roa');
        const cr = findRatioValue(currentRatios, 'current_ratio');
        const de = findRatioValue(currentRatios, 'd_e');
        const ccc = findRatioValue(currentRatios, 'ccc');

        const roePct = roe !== null ? (Math.abs(roe) <= 1 ? roe * 100 : roe) : null;
        const roaPct = roa !== null ? (Math.abs(roa) <= 1 ? roa * 100 : roa) : null;

        let peerRoeSum = 0, peerRoeCount = 0;
        let peerRoaSum = 0, peerRoaCount = 0;
        let peerCrSum = 0, peerCrCount = 0;
        let peerDeSum = 0, peerDeCount = 0;
        let peerCccSum = 0, peerCccCount = 0;

        for (const peer of selectedPeers) {
          try {
            const peerData = await api('/api/ratios?' + new URLSearchParams({ma_dn: peer, ky: state.year, chuan_muc: state.accountingStandard}));
            const peerRatios = asArray(peerData);
            
            const pRoe = findRatioValue(peerRatios, 'roe');
            const pRoa = findRatioValue(peerRatios, 'roa');
            const pCr = findRatioValue(peerRatios, 'current_ratio');
            const pDe = findRatioValue(peerRatios, 'd_e');
            const pCcc = findRatioValue(peerRatios, 'ccc');

            if (pRoe !== null) { peerRoeSum += (Math.abs(pRoe) <= 1 ? pRoe * 100 : pRoe); peerRoeCount++; }
            if (pRoa !== null) { peerRoaSum += (Math.abs(pRoa) <= 1 ? pRoa * 100 : pRoa); peerRoaCount++; }
            if (pCr !== null) { peerCrSum += pCr; peerCrCount++; }
            if (pDe !== null) { peerDeSum += pDe; peerDeCount++; }
            if (pCcc !== null) { peerCccSum += pCcc; peerCccCount++; }
          } catch (err) {
            console.warn(`Thiếu dữ liệu ${peer}`);
          }
        }

        const avgPeerRoe = peerRoeCount > 0 ? (peerRoeSum / peerRoeCount) : null;
        const avgPeerRoa = peerRoaCount > 0 ? (peerRoaSum / peerRoaCount) : null;
        const avgPeerCr = peerCrCount > 0 ? (peerCrSum / peerCrCount) : null;
        const avgPeerDe = peerDeCount > 0 ? (peerDeSum / peerDeCount) : null;
        const avgPeerCcc = peerCccCount > 0 ? (peerCccSum / peerCccCount) : null;

        const getStatusTag = (curr, avg, higherIsBetter = true) => {
          if (curr === null || avg === null) return 'CHƯA ĐỦ DỮ LIỆU';
          if (higherIsBetter) return curr >= avg ? 'VƯỢT TRỘI' : 'THẤP HƠN NGÀNH';
          return curr <= avg ? 'TỐT (THẤP HƠN)' : 'CAO HƠN NGÀNH';
        };

        $('#benchmarkRows').innerHTML = `
          <tr>
            <td><b>ROE (%)</b></td>
            <td><b style="color:var(--teal)">${roePct !== null ? roePct.toFixed(2) + '%' : '—'}</b></td>
            <td><b>${avgPeerRoe !== null ? avgPeerRoe.toFixed(2) + '%' : '—'}</b></td>
            <td><span class="status-pill">${getStatusTag(roePct, avgPeerRoe, true)}</span></td>
          </tr>
          <tr>
            <td><b>ROA (%)</b></td>
            <td><b>${roaPct !== null ? roaPct.toFixed(2) + '%' : '—'}</b></td>
            <td><b>${avgPeerRoa !== null ? avgPeerRoa.toFixed(2) + '%' : '—'}</b></td>
            <td><span class="status-pill">${getStatusTag(roaPct, avgPeerRoa, true)}</span></td>
          </tr>
          <tr>
            <td><b>Current Ratio (lần)</b></td>
            <td><b>${cr !== null ? cr.toFixed(2) : '—'}</b></td>
            <td><b>${avgPeerCr !== null ? avgPeerCr.toFixed(2) : '—'}</b></td>
            <td><span class="status-pill">${getStatusTag(cr, avgPeerCr, true)}</span></td>
          </tr>
          <tr>
            <td><b>Đòn bẩy D/E (lần)</b></td>
            <td><b>${de !== null ? de.toFixed(2) : '—'}</b></td>
            <td><b>${avgPeerDe !== null ? avgPeerDe.toFixed(2) : '—'}</b></td>
            <td><span class="status-pill">${getStatusTag(de, avgPeerDe, false)}</span></td>
          </tr>
          <tr>
            <td><b>Chu kỳ chuyển đổi tiền (CCC)</b></td>
            <td><b>${ccc !== null ? ccc.toFixed(2) + ' ngày' : '—'}</b></td>
            <td><b>${avgPeerCcc !== null ? avgPeerCcc.toFixed(2) + ' ngày' : '—'}</b></td>
            <td><span class="status-pill">${getStatusTag(ccc, avgPeerCcc, false)}</span></td>
          </tr>
        `;
      } catch (e) {
        $('#benchmarkRows').innerHTML = `<tr><td colspan="4" class="empty">Lỗi tải dữ liệu đối sánh: ${esc(e.message)}</td></tr>`;
      }
    };

    $('#btnCompare').onclick = renderBenchmarkData;
    renderBenchmarkData();
  }

  if(view==='quality'){
    root.innerHTML = `
      <div class="tool-content-card">
        <h3>Kiểm tra Cân đối Kế toán & Chất lượng Dữ liệu BCTC</h3>
        <p class="muted">Kiểm tra tính hợp lệ số liệu của ${esc(state.company)} · Kỳ ${esc(state.year)}</p>
        <div class="tool-controls">
          <label>Trạng thái kiểm tra
            <select id="qualityFilter">
              <option value="lech">Lệch cân đối / Nghi vấn</option>
              <option value="thieu_du_lieu">Thiếu dữ liệu trích xuất</option>
              <option value="dat">Đạt cân đối chuẩn</option>
            </select>
          </label>
        </div>
        <button class="tool-button" id="loadQuality">Tải đối soát dữ liệu</button>
        <div class="table-wrap" style="margin-top:15px">
          <table>
            <thead><tr id="qualityHead"></tr></thead>
            <tbody id="qualityRows"></tbody>
          </table>
        </div>
      </div>
    `;
    
    const fetchQuality = async () => {
      try {
        const r = await api('/api/can-doi?' + new URLSearchParams({ma_dn: state.company, ket_qua: $('#qualityFilter').value}));
        const arr = asArray(r);
        const cols = [...new Set(arr.flatMap(x=>Object.keys(x)))];
        $('#qualityHead').innerHTML = cols.length ? cols.map(c=>`<th>${esc(c)}</th>`).join('') : '<th>Trạng thái</th>';
        $('#qualityRows').innerHTML = arr.length ? arr.map(row=>`<tr>${cols.map(c=>`<td>${esc(typeof row[c]==='object'?JSON.stringify(row[c]):row[c]??'—')}</td>`).join('')}</tr>`).join('') : `<tr><td colspan="${Math.max(cols.length,1)}" class="empty">Dữ liệu BCTC của ${esc(state.company)} không ghi nhận lệch cân đối ở bộ lọc này.</td></tr>`;
      } catch(e) { $('#qualityRows').innerHTML = `<tr><td class="empty">${esc(e.message)}</td></tr>`; }
    };

    $('#loadQuality').onclick = fetchQuality;
    fetchQuality();
  }
}

async function sendChat(question){
  if(!question.trim()) return;
  const stream = $('#chatMessages');
  const user = document.createElement('div');
  user.className = 'user-bubble';
  user.innerHTML = `<p>${esc(question)}</p>`;
  stream.appendChild(user);
  
  const wait = document.createElement('div');
  wait.className = 'assistant-bubble';
  wait.innerHTML = '<b>FindAI</b><p>Đang tra cứu dữ liệu BCTC…</p>';
  stream.appendChild(wait);
  stream.scrollTop = stream.scrollHeight;
  
  try {
    const r = await api('/api/rag/chat', {method:'POST', body:JSON.stringify({cau_hoi:question, ma_dn:state.company||null, ky:state.year?Number(state.year):null})});
    wait.innerHTML = `<b>FindAI</b><p>${esc(r.tra_loi||'API chưa trả về nội dung.')}</p>`;
  } catch(e) {
    wait.innerHTML = `<b>FindAI</b><p>Lỗi: ${esc(e.message)}</p>`;
  }
  stream.scrollTop = stream.scrollHeight;
}

if($('#chatForm')) {
  $('#chatForm').addEventListener('submit', e=>{ e.preventDefault(); const i=$('#chatInput'); const q=i.value.trim(); i.value=''; sendChat(q); });
}
$$('[data-prompt]').forEach(b=>b.addEventListener('click', ()=>sendChat(b.dataset.prompt)));

init();
