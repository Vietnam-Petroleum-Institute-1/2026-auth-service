# AI Analytics Canvas

Ứng dụng phân tích dữ liệu gồm backend FastAPI và frontend Next.js. Hai ngữ cảnh mẫu
Operations/Sales sử dụng dữ liệu SQLite giả lập. Planner hiện chạy bằng luật (`mock`),
không cần API key AI. Có đăng nhập demo, tích hợp Microsoft Entra, phân quyền service/document
và quản lý phiên đăng nhập.

README này hướng dẫn chạy **phiên bản code hiện tại**. HRM và bộ tài liệu thiết kế nâng cấp
auth chưa nằm trong commit này; các tính năng dự kiến trong kế hoạch chưa được coi là đã có.

## Yêu cầu

- Python 3.12 trở lên.
- Node.js 22 hoặc 24 và pnpm. Nếu chưa có pnpm: `npm install -g pnpm`.
- Internet khi cài dependencies. Chế độ demo không cần tài khoản Azure, Docker hoặc dịch vụ AI.

Các lệnh dưới đây dùng **PowerShell trên Windows**, bắt đầu từ thư mục repo sau khi clone.
Backend và frontend chạy trong hai terminal riêng. Dùng thống nhất hostname `localhost`.

## 1. Cài backend

```powershell
cd Canvas/backend
python -m venv .venv
.venv/Scripts/python.exe -m pip install -r requirements.txt
if (!(Test-Path .env)) { Copy-Item .env.example .env }
```

Mở `Canvas/backend/.env`, chọn cấu hình local:

```dotenv
ENVIRONMENT=development
AUTH_MODE=demo
DATA_DIR=./data
LOG_DIR=./logs
DATABASE_URL=
FRONTEND_URL=http://localhost:3000
CORS_ORIGINS=http://localhost:3000
SESSION_HOURS=8
SESSION_IDLE_MINUTES=30
```

Tạo chuỗi ngẫu nhiên rồi điền vào `JWT_SECRET_KEY` trong `.env`:

```powershell
.venv/Scripts/python.exe -c "import secrets; print(secrets.token_urlsafe(48))"
```

Chỉ trên **bản clone mới**, tạo hai database dữ liệu mẫu rồi tạo schema ứng dụng:

```powershell
.venv/Scripts/python.exe scripts/seed_demo_data.py
.venv/Scripts/python.exe -m alembic upgrade head
```

Seed xây lại hai database mẫu Operations/Sales; không chạy lại để xử lý lỗi đăng nhập.
Với DB đã sử dụng, sao lưu trước khi nâng cấp schema, không xóa hoặc reset DB.

## 2. Cài frontend

Trong terminal thứ hai, bắt đầu từ thư mục repo:

```powershell
cd Canvas/frontend
if (!(Test-Path .env.local)) { Copy-Item .env.example .env.local }
pnpm install --frozen-lockfile
```

Kiểm tra `Canvas/frontend/.env.local`:

```dotenv
NEXT_PUBLIC_API_URL=http://localhost:8000
NEXT_PUBLIC_ALLOWED_HOST_ORIGINS=http://localhost:3000
```

Frontend chỉ chứa địa chỉ công khai. Client secret Microsoft và khóa ký nằm ở backend.

## 3. Chạy app

Terminal backend, tại `Canvas/backend`:

```powershell
.venv/Scripts/python.exe -m uvicorn src.main:app --host 127.0.0.1 --port 8000 --no-access-log
```

Terminal frontend, tại `Canvas/frontend`:

```powershell
pnpm dev
```

| Địa chỉ | Sử dụng |
|---|---|
| http://localhost:3000 | Trang chủ và trạng thái API |
| http://localhost:3000/access | Đăng nhập, quản lý quyền và Sessions |
| http://localhost:3000/canvas?app=operations | Canvas Operations |
| http://localhost:3000/canvas?app=sales | Canvas Sales |
| http://localhost:8000/health | Kiểm tra backend |
| http://localhost:8000/docs | Swagger API |

Đăng nhập demo tại `/access` trước khi mở Canvas. Chọn vai trò admin để thử quản trị hoặc
viewer để thử quyền chỉ đọc. Tham số `?user=` trên URL không tạo phiên đăng nhập.

Trong Canvas, nhấp chuột phải → **Ask AI here…**, thử:

```text
Show actual and plan production by month for Site A in 2026
Add a KPI showing total actual production
```

Bấm **Save canvas**, tải lại trang để kiểm tra lưu dữ liệu. Dừng app bằng `Ctrl+C` trong
từng terminal. Các lần chạy sau chỉ cần khởi động hai server, không seed lại.

## 4. Đăng nhập Microsoft thay cho demo

Backend hiện đọc các key sau từ `Canvas/backend/.env`:

```dotenv
AUTH_MODE=entra
ENTRA_TENANT_ID=<directory-tenant-id>
ENTRA_CLIENT_ID=<application-client-id>
ENTRA_CLIENT_SECRET=<secret-value>
ENTRA_REDIRECT_URI=http://localhost:8000/api/v1/auth/callback
FRONTEND_URL=http://localhost:3000
PLATFORM_ADMIN_OIDS=<user-object-id>
```

Cần app registration đúng tenant, Web redirect URI trùng `ENTRA_REDIRECT_URI` và client
secret còn hạn. `PLATFORM_ADMIN_OIDS` dùng Object ID của user, không dùng email; nhiều ID
ngăn cách bằng dấu phẩy. Giữ `JWT_SECRET_KEY` ngẫu nhiên ít nhất 32 ký tự. Khởi động lại
backend sau khi sửa cấu hình và kiểm tra bằng:

```powershell
.venv/Scripts/python.exe scripts/check_entra_config.py
```

Khi giao diện chạy dưới một đường dẫn con (ví dụ `https://dlcns.vn/auth`), đặt
`NEXT_PUBLIC_BASE_PATH=/auth` trong `Canvas/frontend/.env.local` rồi build lại frontend, và đặt
`FRONTEND_URL=https://dlcns.vn/auth`. `CORS_ORIGINS` chỉ ghi origin (`https://dlcns.vn`). Nếu proxy
phục vụ callback ở đường dẫn khác (ví dụ `/api/auth/callback`), đặt `ENTRA_REDIRECT_URI` đúng địa chỉ
đó; cookie trạng thái đăng nhập tự theo thư mục của callback.

Demo không kiểm chứng tenant, MFA hoặc consent thật. Cấu hình triển khai ngoài local cần
HTTPS, origin/callback đúng domain và `ENVIRONMENT` phù hợp; không dùng demo làm đăng nhập
production. Chỉ đăng ký một URL service không tự bảo vệ backend của app con.

### Người dùng lấy từ HRM

Đặt `REQUIRE_DIRECTORY_ACCOUNT=true` để chỉ tài khoản có trong HRM, đang bật và `access_status = ACTIVE`
mới đăng nhập được. Danh sách được nhập một chiều, chỉ đọc từ CSDL HRM; lệnh chạy tại `Canvas/backend`
trên máy có CSDL HRM:

```bash
sudo -u postgres psql -d vpi_hr -At -v tenant=<tenant-id> -f scripts/hrm_directory_accounts.sql \
  | .venv/bin/python scripts/import_directory_accounts.py
```

Lệnh in số tài khoản thêm, cập nhật và bị tắt, không in tên hay email. Tài khoản không còn trong HRM bị tắt
và mất quyền đăng nhập ở lần nhập sau. Quyền quản trị nền tảng vẫn đặt bằng `PLATFORM_ADMIN_OIDS`.

### App liên kết dùng chung đăng nhập

Mỗi app liên kết là một service. Service có `defaultRole` (ví dụ `viewer`) cho mọi tài khoản đang bật vào
được mà không cần gán từng người; vai trò gán riêng cho một người vẫn được ưu tiên. Để trống `defaultRole`
thì service chỉ dành cho người được gán. Phiên của app liên kết (`linked-sessions`) trả kèm `displayName`,
`email`, `role` và `platformAdmin`.

Tạo hoặc sửa service từ `Canvas/backend` trên máy chủ:

```bash
.venv/bin/python scripts/register_service.py vpinsights "VPInsights" https://<tên miền app> --default-role viewer
```

Sau khi đăng nhập, auth-service trả người dùng về `<origin của launchUrl>/api/auth/shared/callback`, nên
mỗi app cần một origin riêng. Bản chạy trên máy lập trình viên (`http://localhost:<cổng>`) chỉ được nhận
khi thêm `--allow-local`.

## 5. Database và phiên

| File trong `Canvas/backend/data/` | Nội dung |
|---|---|
| `canvas_app.sqlite` | Canvas đã lưu, agent runs, identity, service, quyền và phiên |
| `operations_demo.sqlite` | Dữ liệu phân tích Operations giả lập |
| `sales_demo.sqlite` | Dữ liệu phân tích Sales giả lập |

Schema ứng dụng do Alembic quản lý; các migration hiện có nằm trong
`Canvas/backend/alembic/versions/`. Kiểm tra từ `Canvas/backend`:

```powershell
.venv/Scripts/python.exe -m alembic current
.venv/Scripts/python.exe scripts/inspect_auth_db.py
```

Phiên mặc định tối đa 8 giờ và hết hạn sau 30 phút không hoạt động. Logout/thu hồi phiên
không xóa document hoặc dữ liệu đã lưu. SQLite, `.env`, log và dependencies local không
được đưa vào commit; máy clone mới tự tạo DB theo bước cài đặt.

## 6. Kiểm tra code và xử lý lỗi

Backend, tại `Canvas/backend` (tests dùng dữ liệu tạm):

```powershell
.venv/Scripts/python.exe -m ruff check src tests
.venv/Scripts/python.exe -m mypy src
.venv/Scripts/python.exe -m pytest --cov=src
```

Frontend, tại `Canvas/frontend`:

```powershell
pnpm exec tsc --noEmit
pnpm exec eslint "src/**/*.{ts,tsx}"
pnpm test
pnpm build
```

| Hiện tượng | Kiểm tra |
|---|---|
| API không kết nối được | Backend đang chạy, `/health` trả 200, API URL đúng cổng |
| Thiếu dữ liệu demo | Trên bản clone mới, chạy seed rồi khởi động lại backend |
| Thiếu bảng DB | Kiểm tra đúng thư mục backend và chạy `alembic upgrade head` sau backup |
| Không có quyền | Đăng nhập tại `/access`, kiểm tra membership/document grant và vai trò |
| Microsoft login lỗi | Chạy preflight; đối chiếu tenant/client/callback/secret và Object ID admin |
| Đổi cấu hình chưa có hiệu lực | Khởi động lại server tương ứng; build lại FE nếu dùng `pnpm start` |
| Cổng đã được dùng | Dừng đúng server cũ hoặc đổi cổng cùng API URL, CORS và callback liên quan |

`pnpm build` rồi `pnpm start` là cách chạy frontend đã build; không thay thế việc cấu hình
triển khai HTTPS, auth và database cho môi trường thật.
