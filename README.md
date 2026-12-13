# NT542.R12 — CIS PostgreSQL 16 Benchmark Automation

> **Đồ án môn học:** Lập trình kịch bản tự động hóa cho Quản trị và Bảo mật mạng (NT542.R12)

> **Trường:** Đại học Công nghệ Thông tin — ĐHQG-HCM

> **Giảng viên hướng dẫn:** ThS. Văn Thiên Luân

> **Tài liệu tham chiếu:** CIS PostgreSQL 16 Benchmark v1.1.0 (06-30-2025)

Bộ công cụ tự động hóa audit và hardening PostgreSQL 16 trên nền AWS, triển khai bằng Terraform và Ansible, kèm công cụ quét 26 tiêu chí CIS tự viết và cơ chế đối chứng với công cụ chuẩn bên ngoài.

---

## Mục lục

- [Thành viên thực hiện](#thành-viên-thực-hiện)
- [Kiến trúc hệ thống](#kiến-trúc-hệ-thống)
- [Cấu trúc thư mục](#cấu-trúc-thư-mục)
- [Yêu cầu môi trường](#yêu-cầu-môi-trường)
- [Hướng dẫn triển khai](#hướng-dẫn-triển-khai)
- [Ba kịch bản thực nghiệm](#ba-kịch-bản-thực-nghiệm)
- [Đối chứng độc lập (Cross-Validation)](#đối-chứng-độc-lập-cross-validation)
- [Định dạng báo cáo](#định-dạng-báo-cáo)
- [Ghi chú bảo mật](#ghi-chú-bảo-mật)
- [Xử lý sự cố thường gặp](#xử-lý-sự-cố-thường-gặp)

---

## Thành viên thực hiện

| STT | Họ và Tên | MSSV | Vai trò | Phạm vi phụ trách |
| :---: | :--- | :---: | :--- | :--- |
| 1 | **Tạ Quốc Tuấn** | 23521728 | Trưởng nhóm | Core Orchestrator (`master_cis_scan.sh`) & Module 2 (`4.3–4.7, 4.9`) & Playbook 3 (Remediate)|
| 2 | **Bùi Nhật Khánh** | 23520714 | Thành viên | Playbook 1 (Setup Cluster & TLS Replication) & Module 3 (`5.2–5.5, 6.8–6.9, 7.1, 7.5`) |
| 3 | **Võ Lê Uyên Trang** | 24521823 | Thành viên | Playbook 2 (SQL/RLS) & Module 1 (OS/File: `1.4, 2.1–2.4`) |
| 4 | **Huỳnh Minh Tú** | 24521907 | Thành viên | Reporting Engine CSV & Module 4 (`3.1.2–3.1.3, 3.1.6, 3.1.14, 3.1.20–3.1.21, 3.2`) |

---

## Kiến trúc hệ thống

Hệ thống chạy trên **AWS Cloud**, VPC `10.0.0.0/16`, mô hình Multi-AZ với 3 máy chủ Ubuntu 24.04 LTS:


<img width="1536" height="1024" alt="Sơ đồ kiến trúc PostgreSQL" src="https://github.com/user-attachments/assets/2d9ab1fc-8cb3-4686-be4f-4d4688318dde" />

| Thành phần | Địa chỉ | Vai trò |
| :--- | :--- | :--- |
| Bastion / Audit Scanner | `10.0.1.100` (Public) | Điều phối kiểm định, chạy Ansible Playbook |
| PostgreSQL 16 Primary | `10.0.10.50` (Private) | Máy chủ CSDL chính, Read/Write, chứa `nt542_db` |
| PostgreSQL 16 Standby | `10.0.20.50` (Private) | Hot Standby Read-Only, đồng bộ qua Streaming Replication mã hóa TLS |

---

## Cấu trúc thư mục

```text
NT542-Group7-Project/
├── 1-infrastructure/              # [Terraform] VPC, Subnets, NAT GW, SG, 3 EC2
├── 2-configuration/               # [Ansible] Cài đặt cụm PG16 & kịch bản Case
│   ├── ansible.cfg
│   ├── inventory.ini
│   ├── group_vars/all/
│   │   ├── all.yml                # Biến hạ tầng & database dùng chung
│   │   └── secrets.yml.example    # Mẫu mật khẩu (copy thành secrets.yml, bị .gitignore)
│   └── playbooks/
│       ├── 01_setup_postgres_cluster.yml
│       ├── 02_inject_baseline_misconfig.yml
│       └── 03_remediate_cis_hardening.yml
├── 3-cis-pg-scan/                 # [Bash Scanner] Quét 26 tiêu chí CIS, xuất CSV 7 cột
│   ├── master_cis_scan.sh         # Script điều phối trung tâm (Orchestrator)
│   ├── cross_validate.py          # Đối chứng kết quả với công cụ chuẩn bên ngoài
│   ├── scripts/                   # 4 Module kiểm tra độc lập (PASS/FAIL/WARN/ERROR)
│   ├── utils/                     # Thư viện hàm dùng chung (common_functions.sh)
│   └── reports/                   # Báo cáo CSV kết xuất tự động
├── fetch_reports.sh               # [Local] Tải CSV từ Scanner về máy (Git Bash/Mac/Linux)
├── fetch_reports.bat              # [Local] Tải CSV từ Scanner về máy (Windows CMD)
├── .gitignore
└── README.md
```

---

## Yêu cầu môi trường

- **Máy quản trị:** Terraform >= 1.5, OpenSSH, AWS CLI đã cấu hình credentials (AWS Learner Lab).
- **Máy Scanner:** Ubuntu 24.04 LTS, Ansible, quyền SSH tới Primary/Standby bằng khóa `cis_pg_key`.
- **Cụm đích:** PostgreSQL 16 đã cài sẵn trên Primary và Standby.
- **Tùy chọn (đối chứng):** `python3` trên Scanner và bộ `cis_benchmarks_tools` trên node DB.

---

## Hướng dẫn triển khai

### Bước 1 — Khởi tạo hạ tầng AWS & đẩy mã nguồn lên Scanner

Tại máy quản trị:

```bash
cd NT542-Group7-Project/1-infrastructure

# Chỉ tạo khóa mới nếu chưa có cis_pg_key (tránh ghi đè khóa cũ)
[ -f cis_pg_key ] || ssh-keygen -t rsa -b 4096 -f cis_pg_key -N ""

terraform init
terraform apply -auto-approve

# Lấy Public IP máy Scanner và sao chép mã nguồn + khóa SSH lên Scanner
SCANNER_IP=$(terraform output -raw scanner_public_ip)
scp -i cis_pg_key cis_pg_key ubuntu@${SCANNER_IP}:~/.ssh/cis_pg_key
scp -i cis_pg_key -r ../2-configuration ../3-cis-pg-scan ubuntu@${SCANNER_IP}:~/
ssh -i cis_pg_key ubuntu@${SCANNER_IP}
```

> Nếu sau khi Start Lab mà Public IP của Scanner đổi, chạy `terraform apply -refresh-only` rồi lấy lại `scanner_public_ip`.

### Bước 2 — Chuẩn bị môi trường trên máy Scanner (`10.0.1.100`)

```bash
sudo apt update && sudo apt install -y ansible
chmod 600 ~/.ssh/cis_pg_key
chmod +x ~/3-cis-pg-scan/master_cis_scan.sh ~/3-cis-pg-scan/scripts/*.sh ~/3-cis-pg-scan/utils/*.sh

# Tạo file biến mật khẩu từ file mẫu (nếu chưa có)
cd ~/2-configuration
[ -f group_vars/all/secrets.yml ] || cp group_vars/all/secrets.yml.example group_vars/all/secrets.yml
```

### Bước 3 — Thiết lập cụm PostgreSQL 16 & TLS Replication

```bash
cd ~/2-configuration
ansible-playbook playbooks/01_setup_postgres_cluster.yml
```

Sau bước này, cụm đã sẵn sàng: Primary Read/Write, Standby Hot Standby đồng bộ qua Streaming Replication mã hóa TLS.

---

## Ba kịch bản thực nghiệm

Đồ án triển khai ba trạng thái để vừa chứng minh công cụ phát hiện đúng, vừa chứng minh quy trình hardening hiệu quả.

### Case 1 — Baseline mặc định (môi trường chưa đạt)

Ngay sau khi cài đặt, môi trường mặc định còn nhiều điểm chưa đạt CIS. Đây là mốc khởi đầu để đo mức độ cải thiện. Ở case này **chỉ chạy công cụ nhóm**, không đối chứng với công cụ ngoài, vì trạng thái mặc định chứa lỗi phát sinh ngẫu nhiên, không nằm trong kịch bản kiểm soát nên khó quy trách nhiệm khi hai công cụ lệch nhau.

```bash
cd ~/3-cis-pg-scan
bash master_cis_scan.sh 10.0.10.50
```

### Case 2 — Giả lập lỗi có chủ đích & đối chứng

Dùng playbook 2 cài các sai lệch bảo mật có chủ đích (quyền file, SUPERUSER, RLS, pg_hba, logging, pgAudit, TLS...), sau đó quét và **đối chứng** với công cụ chuẩn bên ngoài. Khi biết chắc lỗi nào được cài, mọi chỗ khớp/lệch đều giải thích được.

```bash
cd ~/2-configuration
ansible-playbook playbooks/02_inject_baseline_misconfig.yml

cd ../3-cis-pg-scan
bash master_cis_scan.sh 10.0.10.50
```

### Case 3 — Vá lỗi tự động & tái kiểm định trên cả hai node

Dùng playbook 3 khắc phục các lỗi vừa cài, rồi quét lại trên **cả Primary và Standby** để chứng minh ba điều: cấu hình đã áp cho toàn cụm, Standby cũng đạt chuẩn, và replication vẫn streaming sau khi restart.

```bash
cd ~/2-configuration

# Xem trước thay đổi tầng file/quyền/dịch vụ (dry-run)
ansible-playbook playbooks/03_remediate_cis_hardening.yml --check --diff

# Thực thi vá lỗi có kiểm soát (backup .bak, kiểm tra pg_hba_file_rules & pg_file_settings, giữ TLS)
ansible-playbook playbooks/03_remediate_cis_hardening.yml

# Tái kiểm định trên cả Primary và Standby
cd ../3-cis-pg-scan
bash master_cis_scan.sh 10.0.10.50
bash master_cis_scan.sh 10.0.20.50
```

> Ở Case 3, quét thêm Standby là cần thiết vì đây là node HA: cần xác nhận cấu hình vá đã phủ cả hai node và cụm vẫn đồng bộ. Ở Case 2 chỉ cần Primary vì mục tiêu là chứng minh khả năng phát hiện lỗi, mà lỗi được cài tập trung trên Primary.

Có thể chạy riêng từng module để kiểm tra sâu:

```bash
TARGET_IP=10.0.10.50 bash scripts/check_network_auth.sh
TARGET_IP=10.0.20.50 bash scripts/check_network_auth.sh
```

### Kiểm chứng replication (khuyến nghị sau Case 3)

```bash
ssh -i ~/.ssh/cis_pg_key ubuntu@10.0.10.50 \
  "sudo -u postgres psql -t -A -c 'SELECT client_addr, state, sync_state FROM pg_stat_replication;'"
# Kỳ vọng: 10.0.20.50 | streaming | ...
```

---

## Đối chứng độc lập (Cross-Validation)

Ngoài công cụ nhóm, đồ án dùng bộ mã nguồn mở **cis_benchmarks_tools** (71 control cho PostgreSQL 16) làm chuẩn đối chứng. File `cross_validate.py` ghép CSV của nhóm với JSON của công cụ ngoài và phân loại từng control thành **Khớp / Lệch / Không so sánh được**.

Quy trình thủ công (thay `case2` bằng `case3` khi cần):

```bash
cd ~/3-cis-pg-scan
export KEY=~/.ssh/cis_pg_key
export TOOL=/home/ubuntu/cis_tools/audit_cis.py

NODE=10.0.10.50; NAME=case2_primary
rm -f ~/external_audit/$NAME.json
read -s -p "Mat khau postgres: " PGPASS && echo ""
ssh -i $KEY ubuntu@$NODE "sudo env PGPASSWORD='$PGPASS' PGDATABASE=nt542_db python3 $TOOL --target postgresql16 --local --format json -o /tmp/$NAME.json"
unset PGPASS
scp -i $KEY ubuntu@$NODE:/tmp/$NAME.json ~/external_audit/

CSV=$(ls -t reports/CIS_PG16_REPORT_${NODE}_*.csv | head -n 1)
python3 cross_validate.py "$CSV" ~/external_audit/$NAME.json
```

Lưu ý khi diễn giải:

- Control **Manual** (ví dụ 4.5, 5.5): công cụ ngoài không tự chấm điểm vì điều kiện đạt phụ thuộc chính sách, nên không tính vào tỉ lệ khớp.
- Control **NOT APPLICABLE** (ví dụ 2.2, 6.8): công cụ ngoài không đánh giá trong môi trường lab, trong khi công cụ nhóm vẫn kiểm tra được.
- Chỉ các control mà công cụ ngoài thực sự có tiêu chí đánh giá mới được dùng để tính khớp/lệch.

---

## Định dạng báo cáo

Mỗi lần quét sinh ra một file CSV (7 cột) trong `3-cis-pg-scan/reports/`:

| Cột | Ý nghĩa |
| :--- | :--- |
| `Target_IP` | Địa chỉ node được quét |
| `Control_ID` | Mã tiêu chí CIS |
| `Control_Title` | Tên tiêu chí |
| `Profile_Level` | Mức profile (Level 1 / Level 2) |
| `Status` | PASS / FAIL / WARN / ERROR |
| `Actual_Value` | Giá trị thực tế đo được |
| `Finding` | Diễn giải kết quả |

Tải báo cáo về máy cá nhân:

```bash
# Git Bash / WSL / macOS / Linux
bash fetch_reports.sh <SCANNER_PUBLIC_IP>

# Windows CMD
fetch_reports.bat <SCANNER_PUBLIC_IP>
```

---

## Ghi chú bảo mật

- Kết nối Scanner → node DB qua SSH dùng khóa riêng tư `cis_pg_key` (mode `600`).
- Kết nối nội bộ Standby → Primary dùng `.pgpass` (`0600`) và chứng thực `scram-sha-256` trên kênh TLS.
- `secrets.yml` chứa mật khẩu thật và **bị `.gitignore` loại trừ**; chỉ commit file mẫu `secrets.yml.example`.
- Không commit `terraform.tfstate`, `.terraform/`, khóa `.pem`, `*.key`, hay `cis_pg_key` lên Git.

---

## Xử lý sự cố thường gặp

| Hiện tượng | Nguyên nhân | Cách xử lý |
| :--- | :--- | :--- |
| `InvalidKeyPair.Duplicate` | Key pair `cis-pg-key` đã tồn tại trên AWS | Kiểm tra key/instance trước khi xóa; không chạy `destroy` tùy tiện |
| Public IP Scanner đổi sau Start Lab | EC2 nhận IP mới | `terraform apply -refresh-only` rồi lấy lại `scanner_public_ip` |
| `Identity file ... not accessible` | Biến `$KEY`/`$TOOL` chưa khai báo | Khai báo lại hoặc thêm vào `~/.bashrc` |
| `Password authentication is not supported` | GitHub bỏ xác thực mật khẩu | Dùng Personal Access Token thay mật khẩu khi push |
| Standby còn vài control OS FAIL | Playbook 3 chưa chạy trên Standby | Chạy playbook 3 cho node Standby trước khi quét |

---

