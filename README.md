# NT542.R12 — CIS PostgreSQL 16 Benchmark Automation

> **Đồ án môn học:** Lập trình kịch bản tự động hóa cho Quản trị và Bảo mật mạng (NT542.R12)

> **Trường:** Đại học Công nghệ Thông tin — ĐHQG-HCM

> **Giảng viên hướng dẫn:** ThS. Văn Thiên Luân

> **Tài liệu tham chiếu:** CIS PostgreSQL 16 Benchmark v1.1.0 (06-30-2025)

Nhóm 7 triển khai cụm PostgreSQL 16 trên AWS, kiểm tra **26 tiêu chí CIS** bằng Bash và khắc phục cấu hình bằng Ansible. Mỗi lần quét tạo một báo cáo CSV cho một máy. Điểm 100% chỉ áp dụng cho 26 tiêu chí đã chọn.

> **Chỉ sử dụng trong môi trường lab cô lập.** Playbook 01 có thể xóa dữ liệu cũ khi khởi tạo Standby. Playbook 02 cố ý làm yếu cấu hình. Dùng dữ liệu mẫu và khóa riêng cho lab. EC2, NAT Gateway và địa chỉ IPv4 công cộng có thể phát sinh chi phí.

[Kiến trúc](#kiến-trúc-hệ-thống) · [Triển khai](#triển-khai) · [Thực nghiệm](#ba-kịch-bản-thực-nghiệm) · [Báo cáo](#đọc-và-tải-báo-cáo) · [Đối chứng](#đối-chứng-độc-lập) · [Thành viên](#thành-viên-thực-hiện)

## Kiến trúc hệ thống

[Terraform](1-infrastructure/) tạo bốn máy EC2 Ubuntu 24.04 trong VPC `10.0.0.0/16`, vùng `us-east-1`. Chỉ Bastion có Elastic IP để quản trị. Ba máy trong subnet riêng tải gói qua NAT Gateway.

```mermaid
flowchart LR
    A["Máy quản trị"] -->|SSH| B["Bastion"]
    B -->|SSH| S["Scanner"]
    S -->|SSH| P["Primary"]
    S -->|SSH| R["Standby"]
    R -->|"TLS · TCP 5432"| P
    P -.->|WAL| R
```

| Máy | IP nội bộ | Chức năng |
| --- | --- | --- |
| Bastion | `10.0.1.10` | Nhận SSH từ `admin_cidr` và chuyển tiếp đến Scanner |
| Scanner | `10.0.2.100` | Chạy Ansible, bộ quét Bash và công cụ đối chiếu Python |
| Primary | `10.0.10.50` | Ghi dữ liệu vào `nt542_db`, truyền WAL |
| Standby | `10.0.20.50` | Kết nối đến Primary bằng tài khoản `replicator`, nhận WAL qua TLS |

[Security Group](1-infrastructure/main.tf) cho phép Scanner kết nối đến hai máy PostgreSQL qua TCP 22 và 5432. Bộ quét chạy lệnh và truy vấn `psql` trên máy đích qua SSH.

### Phạm vi kiểm tra

[`master_cis_scan.sh`](3-cis-pg-scan/master_cis_scan.sh) kiểm tra kết nối, gọi bốn mô-đun và tổng hợp kết quả. Các mô-đun dùng chung [hàm SSH, SQL và ghi CSV](3-cis-pg-scan/utils/common_functions.sh).

| Mô-đun | Mã CIS | Số tiêu chí CIS |
| --- | --- | ---: |
| [Hệ điều hành và tệp](3-cis-pg-scan/scripts/check_os_file.sh) | 1.4, 2.1–2.4 | 5 |
| [Tài khoản và phân quyền](3-cis-pg-scan/scripts/check_account_privileges.sh) | 4.3–4.7, 4.9 | 6 |
| [Kết nối, xác thực và nhân bản](3-cis-pg-scan/scripts/check_network_auth.sh) | 5.2–5.5, 6.8, 6.9, 7.1, 7.5 | 8 |
| [Nhật ký và kiểm toán](3-cis-pg-scan/scripts/check_logging_audit.sh) | 3.1.2, 3.1.3, 3.1.6, 3.1.14, 3.1.20, 3.1.21, 3.2 | 7 |

## Triển khai

### 1. Tạo hạ tầng trên máy quản trị

Các lệnh dùng Bash, Git, OpenSSH và Terraform. Cấu hình thông tin xác thực AWS có quyền tạo tài nguyên EC2 và VPC. Các ví dụ dùng địa chỉ mặc định trong [inventory.ini](2-configuration/inventory.ini) và [all.yml](2-configuration/group_vars/all/all.yml).

```bash
git clone https://github.com/tuan-te/NT542-R12-Group07.git
cd NT542-R12-Group07/1-infrastructure
```

Terraform đọc `cis_pg_key.pub` tại thư mục này. Với lab mới, dùng khóa của chính bạn. Lệnh dưới tạo khóa nếu chưa có rồi ghi lại **bản cục bộ** của tệp khóa công khai. Không commit thay đổi khóa hoặc dùng khóa mới cho cụm đang chạy.

```bash
mkdir -p ~/.ssh
if [ ! -f ~/.ssh/cis_pg_key ]; then
  ssh-keygen -t ed25519 -f ~/.ssh/cis_pg_key
fi
chmod 600 ~/.ssh/cis_pg_key
ssh-keygen -y -f ~/.ssh/cis_pg_key > cis_pg_key.pub

read -rp "IPv4 công cộng của máy quản trị: " ADMIN_IP
export TF_VAR_admin_cidr="$ADMIN_IP/32"
terraform init
terraform validate
terraform plan
```

Xem kỹ kế hoạch trước khi xác nhận triển khai. Giữ biến `TF_VAR_admin_cidr` trong phiên Bash cho các lần chạy Terraform tiếp theo.

```bash
terraform apply
terraform output -raw bastion_public_ip
cd ..
```

### 2. Kết nối qua Bastion

Trên máy quản trị, thêm các mục sau vào `~/.ssh/config` và thay `BASTION_IP` bằng giá trị vừa nhận. Đặt trước các quy tắc `Host *` có thể ghi đè cấu hình.

```sshconfig
Host nt542-bastion nt542-scanner
    User ubuntu
    IdentityFile ~/.ssh/cis_pg_key
    IdentitiesOnly yes

Host nt542-bastion
    HostName BASTION_IP

Host nt542-scanner
    HostName 10.0.2.100
    ProxyJump nt542-bastion
```

Từ thư mục gốc của bản clone mới, chuyển hai thư mục cần thiết sang Scanner. Tạo khóa riêng trên Scanner để chạy Ansible và bộ quét. Chỉ chuyển khóa **công khai** của Scanner vào `authorized_keys` của hai máy DB. Kiểm tra dấu vân tay SSH khi kết nối lần đầu.

```bash
ssh nt542-scanner hostname
scp -r 2-configuration 3-cis-pg-scan nt542-scanner:~/
ssh nt542-scanner 'test -f ~/.ssh/cis_pg_key || ssh-keygen -t ed25519 -N "" -f ~/.ssh/cis_pg_key'
for node in 10.0.10.50 10.0.20.50; do
  ssh nt542-scanner 'cat ~/.ssh/cis_pg_key.pub' |
    ssh -J nt542-scanner -i ~/.ssh/cis_pg_key "ubuntu@$node" 'cat >> ~/.ssh/authorized_keys'
done
ssh nt542-scanner
```

### 3. Chuẩn bị Scanner

Chạy trên Scanner với tài khoản `ubuntu`. Ansible đọc [ansible.cfg](2-configuration/ansible.cfg) từ thư mục làm việc và dùng khóa `~/.ssh/cis_pg_key`.

```bash
sudo apt update
sudo apt install -y ansible python3
cd ~/2-configuration
chmod 600 ~/.ssh/cis_pg_key
test -f group_vars/all/secrets.yml || install -m 600 group_vars/all/secrets.yml.example group_vars/all/secrets.yml
nano group_vars/all/secrets.yml
```

Thay toàn bộ `CHANGE_ME` bằng mật khẩu riêng cho từng tài khoản. Dùng chuỗi ngẫu nhiên dài gồm chữ và số để tránh lỗi trích dẫn SQL và định dạng `.pgpass`. Giữ `replicator_user` nhất quán với cấu hình. Không đưa mật khẩu, khóa riêng, Terraform state hay báo cáo thực nghiệm lên Git.

```bash
ansible pg_cluster -m ping
```

Chỉ tiếp tục khi cả hai máy trả về `pong`. Cấu hình lab hiện tắt kiểm tra khóa máy chủ trong Ansible và bộ quét SSH.

## Ba kịch bản thực nghiệm

Thực hiện trên Scanner. Lưu riêng kết quả từng lần quét để đối chiếu đúng trạng thái. Nếu chỉ cần đánh giá cụm đã có, chạy bộ quét trực tiếp và bỏ qua các playbook thay đổi cấu hình.

### Case 1 — Dựng cụm và đo trạng thái ban đầu

Playbook 01 cài PostgreSQL 16 và pgAudit, tạo các vai trò và bảng `employees`, khởi tạo Standby bằng `pg_basebackup` và kiểm tra nhân bản qua TLS.

```bash
cd ~/2-configuration
ansible-playbook playbooks/01_setup_postgres_cluster.yml
cd ~/3-cis-pg-scan
bash master_cis_scan.sh 10.0.10.50
```

### Case 2 — Tạo sai lệch có kiểm soát

**Chỉ chạy trong lab.** Playbook 02 thay đổi tệp trên cả hai máy và tạo thêm sai lệch về quyền, xác thực, TLS và nhật ký trên Primary. Quét lại Primary trước khi khắc phục.

```bash
cd ~/2-configuration
ansible-playbook playbooks/02_inject_baseline_misconfig.yml
cd ~/3-cis-pg-scan
bash master_cis_scan.sh 10.0.10.50
```

### Case 3 — Khắc phục và kiểm tra hồi quy

Playbook 03 sao lưu cấu hình, điều chỉnh quyền và tham số, kiểm tra lỗi cấu hình và xác minh lại kết nối nhân bản. Quét cả hai máy để phát hiện sai lệch còn lại.

```bash
cd ~/2-configuration
ansible-playbook playbooks/03_remediate_cis_hardening.yml
cd ~/3-cis-pg-scan
bash master_cis_scan.sh 10.0.10.50
bash master_cis_scan.sh 10.0.20.50
```

Có thể xác minh kết nối trên Primary từ Scanner. Kỳ vọng địa chỉ Standby là `10.0.20.50`, trạng thái `streaming` và `ssl = t`.

```bash
ssh -i ~/.ssh/cis_pg_key ubuntu@10.0.10.50 \
  "sudo -u postgres psql -c 'SELECT r.client_addr, r.state, s.ssl, s.version FROM pg_stat_replication r JOIN pg_stat_ssl s USING (pid);'"
```

## Đọc và tải báo cáo

Trên Scanner, mỗi lượt quét ghi một tệp `~/3-cis-pg-scan/reports/CIS_PG16_REPORT_<IP>_<thời-gian>.csv` gồm bảy cột.

| Cột | Nội dung |
| --- | --- |
| `Target_IP` | Máy đích |
| `Control_ID`, `Control_Title`, `Profile_Level` | Mã, tên và cấp độ tiêu chí |
| `Status` | `PASS` đạt, `FAIL` chưa đạt, `WARN` cần rà soát, `ERROR` kiểm tra thất bại |
| `Actual_Value`, `Finding` | Giá trị thực tế và diễn giải |

Điểm tuân thủ bằng số dòng PASS chia cho tổng số dòng kết quả, nhân 100%. Kiểm tra đủ 26 mã trước khi so sánh điểm. Ví dụ, lệnh sau chạy riêng mô-đun mạng trên Scanner và tạo tệp `reports/network_auth_report_<thời-gian>.csv` khi chưa đặt biến `REPORT_CSV`.

```bash
cd ~/3-cis-pg-scan
TARGET_IP=10.0.20.50 bash scripts/check_network_auth.sh
```

Trên **máy quản trị**, chạy từ thư mục gốc repo. Bí danh SSH ở bước 2 cho phép `scp` đi qua Bastion.

```bash
mkdir -p 3-cis-pg-scan/reports
scp 'nt542-scanner:3-cis-pg-scan/reports/*.csv' 3-cis-pg-scan/reports/
```

Hai tiện ích [fetch_reports.sh](fetch_reports.sh) và [fetch_reports.bat](fetch_reports.bat) vẫn dùng cách kết nối trực tiếp. Nếu đã cấu hình SSH như trên, có thể truyền bí danh `nt542-scanner` làm đối số thay cho IP. Bản Bash vẫn tìm output cũ `scanner_public_ip` khi bỏ trống đối số. Cả hai tiện ích tắt kiểm tra khóa máy chủ và tự mở CSV mới nhất. Ưu tiên lệnh `scp` trên nếu cần chọn tệp để xem.

## Đối chứng độc lập

Bước tùy chọn này cần JSON từ `cis_benchmarks_tools` chạy trên **cùng máy, cùng trạng thái cấu hình** với lần quét của nhóm. Công cụ ngoài được cài riêng. Khi xuất JSON cho PostgreSQL 16, dùng các tùy chọn `--target postgresql16 --local --format json`. Chuyển JSON về Scanner trước khi đối chiếu.

```bash
cd ~/3-cis-pg-scan
read -rp "Đường dẫn CSV của nhóm: " CSV
read -rp "Đường dẫn JSON đối chứng: " JSON
python3 cross_validate.py "$CSV" "$JSON"
```

[`cross_validate.py`](3-cis-pg-scan/cross_validate.py) ghép mã CIS và ghi `cross_validation_*.csv` cùng `cross_validation_*.md` cạnh CSV đầu vào. Hàm phân loại so sánh **trạng thái** hai bên. Trường `type` trong JSON chưa được dùng để loại mọi mục Manual.

- **CIS 4.5** trong bộ quét nhóm trả `FAIL` khi phát hiện hàm thuộc phạm vi kiểm tra dùng `SECURITY DEFINER`, `PASS` khi không tìm thấy và `ERROR` nếu truy vấn thất bại. Hàm này không trả `WARN`. Cần kiểm tra riêng quyền `EXECUTE` của `PUBLIC` để đánh giá phạm vi truy cập.
- **CIS 4.5 và 5.5** trong phiên bản công cụ ngoài dùng ở lab được khai báo Manual nhưng có thể hiển thị PASS khi truy vấn chạy thành công. Khi tổng hợp, loại các mục thiếu điều kiện tự chấm khỏi cả số khớp và số lệch. Với 5.5, kiểm tra `rolconnlimit` của các vai trò đăng nhập.
- **CIS 2.3** có thể lệch sau khắc phục. Kiểm tra đích của `.psql_history` ở cả hai tài khoản `postgres` và `ubuntu`. Liên kết trỏ đến `/dev/null` vẫn có tên trong kết quả tìm tệp.

## Xử lý sự cố

| Hiện tượng | Cách kiểm tra |
| --- | --- |
| Không vào được Bastion | Đối chiếu Elastic IP, IP công cộng hiện tại của máy quản trị và `admin_cidr` |
| Vào được Bastion nhưng không vào được Scanner | Kiểm tra `ProxyJump`, bí danh SSH và output `scanner_private_ip` |
| Ansible báo `UNREACHABLE` | Từ Scanner, kiểm tra khóa, quyền 0600 và kết nối SSH đến từng địa chỉ trong inventory |
| Quét thiếu tiêu chí | Xem lỗi từng mô-đun, quyền sudo, kết nối SSH và sự tồn tại của `nt542_db` |
| Điểm ban đầu khác lần thử trước | Kiểm tra lịch sử chạy playbook và giá trị có hiệu lực, đặc biệt là `umask` của postgres |

Khi kết thúc lab, tải báo cáo cần giữ và rà soát tài nguyên AWS còn tính phí. Thực hiện việc thu hồi tài nguyên từ thư mục `1-infrastructure` với đúng Terraform state của lab.

## Thành viên thực hiện

| STT | Họ và Tên | MSSV | Vai trò | Phạm vi phụ trách |
| :---: | :--- | :---: | :--- | :--- |
| 1 | **Tạ Quốc Tuấn** | 23521728 | Trưởng nhóm | Core Orchestrator (`master_cis_scan.sh`) & Module 2 (`4.3–4.7, 4.9`) & Playbook 3 (Remediate)|
| 2 | **Bùi Nhật Khánh** | 23520714 | Thành viên | Playbook 1 (Setup Cluster & TLS Replication) & Module 3 (`5.2–5.5, 6.8–6.9, 7.1, 7.5`) |
| 3 | **Võ Lê Uyên Trang** | 24521823 | Thành viên | Playbook 2 (SQL/RLS) & Module 1 (OS/File: `1.4, 2.1–2.4`) |
| 4 | **Huỳnh Minh Tú** | 24521907 | Thành viên | Reporting Engine CSV & Module 4 (`3.1.2–3.1.3, 3.1.6, 3.1.14, 3.1.20–3.1.21, 3.2`) |
