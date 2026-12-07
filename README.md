# VPI Auth Service

Dịch vụ đăng nhập dùng chung cho các ứng dụng web của VPI: một lần đăng nhập Microsoft Entra, một phiên
chung cho mọi app liên kết (VPInsights, HRM…). Gồm backend FastAPI và một trang đăng nhập Next.js;
không còn giao diện nào khác.

- Trang đăng nhập: `/access` (trên máy chủ: https://dlcns.vn/auth/access). Người đã đăng nhập được chuyển
  thẳng về app đang chờ, hoặc về cổng ứng dụng ở gốc tên miền.
- Backend: đăng nhập Microsoft, phiên chung, cấp phiên cho app liên kết, đồng bộ danh bạ từ HRM.
- App liên kết và quyền vào app được đăng ký bằng script trên máy chủ (mục 5).

## Yêu cầu

- Python 3.12 trở lên.
- Node.js 22 hoặc 24 và pnpm. Nếu chưa có pnpm: `npm install -g pnpm`.
- Chế độ demo (`AUTH_MODE=demo`) chạy được trên máy lập trình viên mà không cần tài khoản Azure.

Các lệnh dưới đây chạy từ thư mục repo. Backend và frontend chạy trong hai terminal riêng.

## 1. Cài backend

```bash
cd Canvas/backend
python -m venv .venv
.venv/bin/python -m pip install -r requirements.txt
cp -n .env.example .env
```

Điền `JWT_SECRET_KEY` trong `.env` bằng một chuỗi ngẫu nhiên:

```bash
.venv/bin/python -c "import secrets; print(secrets.token_urlsafe(48))"
```

Tạo hoặc nâng cấp schema (sao lưu DB đang dùng trước khi nâng cấp):

```bash
.venv/bin/python -m alembic upgrade head
```

## 2. Cài frontend

```bash
cd Canvas/frontend
cp -n .env.example .env.local
pnpm install --frozen-lockfile
```

`NEXT_PUBLIC_API_URL` trỏ tới backend (mặc định `http://localhost:8000`). Frontend chỉ chứa địa chỉ công
khai; client secret Microsoft và khoá ký nằm ở backend.

## 3. Chạy trên máy lập trình viên

```bash
cd Canvas/backend && .venv/bin/python -m uvicorn src.main:app --host 127.0.0.1 --port 8000 --no-access-log
```

```bash
cd Canvas/frontend && pnpm dev
```

| Địa chỉ | Sử dụng |
|---|---|
| http://localhost:3000/access | Trang đăng nhập |
| http://localhost:8000/health | Kiểm tra backend |
| http://localhost:8000/docs | Swagger API |

Ở chế độ demo, nút "Đăng nhập tài khoản" đăng nhập bằng tài khoản thử `demo.admin`.

## 4. Đăng nhập Microsoft

Backend đọc các key sau từ `Canvas/backend/.env`:

```dotenv
AUTH_MODE=entra
ENTRA_TENANT_ID=<directory-tenant-id>
ENTRA_CLIENT_ID=<application-client-id>
ENTRA_CLIENT_SECRET=<secret-value>
ENTRA_REDIRECT_URI=http://localhost:8000/api/v1/auth/callback
FRONTEND_URL=http://localhost:3000
PLATFORM_ADMIN_OIDS=<user-object-id>
```

Cần app registration đúng tenant, Web redirect URI trùng `ENTRA_REDIRECT_URI` và client secret còn hạn.
`PLATFORM_ADMIN_OIDS` dùng Object ID của user, không dùng email; nhiều ID ngăn cách bằng dấu phẩy. Giữ
`JWT_SECRET_KEY` ngẫu nhiên ít nhất 32 ký tự. Kiểm tra cấu hình:

```bash
.venv/bin/python scripts/check_entra_config.py
```

Khi trang đăng nhập chạy dưới một đường dẫn con (ví dụ `https://dlcns.vn/auth`): đặt
`NEXT_PUBLIC_BASE_PATH=/auth` trong `Canvas/frontend/.env.local` rồi build lại frontend, đặt
`FRONTEND_URL=https://dlcns.vn/auth`, và `CORS_ORIGINS` chỉ ghi origin (`https://dlcns.vn`). Nếu proxy phục vụ
callback ở đường dẫn khác (ví dụ `/api/auth/callback`), đặt `ENTRA_REDIRECT_URI` đúng địa chỉ đó.

Ngoài máy lập trình viên phải dùng HTTPS, `AUTH_MODE=entra` và `ENVIRONMENT` khác `development`.

## 5. Người dùng và app liên kết

### Người dùng lấy từ HRM

Với `REQUIRE_DIRECTORY_ACCOUNT=true`, chỉ tài khoản có trong HRM, đang bật và `access_status = ACTIVE` mới
đăng nhập được. Danh bạ được chép một chiều, chỉ đọc từ CSDL HRM, chạy tại `Canvas/backend` trên máy có
CSDL HRM:

```bash
.venv/bin/python scripts/sync_directory_from_hrm.py
```

Script chỉ nhập khi danh bạ đổi và chỉ in số tài khoản thêm, cập nhật, bị tắt. Trên máy chủ nó chạy mỗi
giờ bằng cron, và ngay khi HRM báo có thay đổi nhờ `scripts/hrm_directory_listener.py` (cần
`HRM_DIRECTORY_LISTEN_URL`). Tài khoản không còn trong HRM bị tắt ở lần đồng bộ sau.

### App liên kết

Mỗi app liên kết là một service. `defaultRole` (ví dụ `viewer`) cho mọi tài khoản đang bật vào app mà không
cần gán từng người. Tạo hoặc sửa service từ `Canvas/backend` trên máy chủ:

```bash
.venv/bin/python scripts/register_service.py vpinsights "VPInsights" https://dlcns.vn --default-role viewer
```

Sau khi đăng nhập, auth-service trả người dùng về `<launchUrl>/api/auth/shared/callback`, giữ cả đường dẫn
của app: `https://dlcns.vn/hrm` nhận callback ở `https://dlcns.vn/hrm/api/auth/shared/callback`. Địa chỉ
`http://localhost:<cổng>` chỉ được nhận khi thêm `--allow-local`.

App liên kết gọi các API sau (JSON camelCase):

| API | Dùng để |
|---|---|
| `GET /api/v1/auth/launch/{service_id}?challenge=&state=` | Đưa trình duyệt đi đăng nhập (PKCE S256) |
| `POST /api/v1/auth/launch-code-exchanges` | Đổi `code` lấy `appSession` và thông tin người dùng |
| `GET /api/v1/auth/linked-sessions/{service_id}` | Kiểm tra phiên, header `Authorization: Bearer <appSession>` |
| `POST /api/v1/auth/linked-sessions/{service_id}/logout` | Đăng xuất phiên chung ở mọi app |

## 6. Database và phiên

`Canvas/backend/data/canvas_app.sqlite` chứa identity, service, quyền vào app và phiên; schema do Alembic
quản lý (`Canvas/backend/alembic/versions/`). Các bảng của giao diện canvas cũ (`canvas_document`,
`agent_run`, `access_document_grant`) vẫn được giữ nguyên để dựng lại sau. Kiểm tra:

```bash
.venv/bin/python -m alembic current
.venv/bin/python scripts/inspect_auth_db.py
```

Phiên tối đa 8 giờ và hết hạn sau 30 phút không hoạt động; app liên kết kiểm tra phiên được tính là hoạt
động. SQLite, `.env`, log và dependencies local không được đưa vào commit.

## 7. Kiểm tra code

Backend, tại `Canvas/backend` (tests dùng dữ liệu tạm):

```bash
.venv/bin/python -m ruff check src tests scripts
.venv/bin/python -m mypy src
.venv/bin/python -m pytest --cov=src
```

Frontend, tại `Canvas/frontend`:

```bash
pnpm run type-check
pnpm run lint
pnpm test
pnpm build
```

| Hiện tượng | Kiểm tra |
|---|---|
| Trang đăng nhập báo chưa kết nối được | Backend đang chạy, `/health` trả 200, `NEXT_PUBLIC_API_URL` đúng |
| "Tài khoản chưa được cấp quyền truy cập" | Tài khoản có trong HRM và đã được đồng bộ (mục 5) |
| App liên kết báo không có quyền | Service đang bật, có `defaultRole` hoặc người dùng đã được gán vai trò |
| Microsoft login lỗi | Chạy `check_entra_config.py`; đối chiếu tenant, client, callback, secret |
| Đổi cấu hình chưa có hiệu lực | Khởi động lại server; build lại frontend nếu dùng `pnpm start` |
