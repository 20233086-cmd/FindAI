# FinAI Frontend

Frontend giữ nguyên kiến trúc React 18 + Vite + React Router + Recharts, không chuyển sang Streamlit hoặc HTML thuần. Các trang nghiệp vụ, context, API client, hooks và test hiện có được giữ nguyên; phần giao diện shell, dashboard tổng quan và stylesheet được làm mới.

## Chạy frontend

```powershell
cd frontend
npm install
npm run dev
```

Vite mặc định hiển thị địa chỉ local trong terminal (thường là http://localhost:5173).

## Build kiểm tra

```powershell
npm run build
npm test
```

## Kết nối backend

Giữ cấu hình API hiện có trong `src/api` và `.env.example`. Nếu backend chạy ở địa chỉ khác, chỉnh biến môi trường theo cấu hình `vite.config.js`/API client hiện tại; không thay đổi endpoint nghiệp vụ trong các page.

## Ảnh giao diện

`public/img/finai-hero.svg` là minh họa vector robot trợ lý tài chính được dùng trong hero dashboard. Ảnh là tài sản trang trí; dữ liệu KPI và biểu đồ vẫn lấy từ API, không dùng số liệu minh họa giả.
