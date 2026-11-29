# Báo Cáo Thực Nghiệm: Tối Ưu Hóa Hiệu Năng Truy Vấn SQL (WHERE / GROUP BY / HAVING)

## 1. Tổng Quan Thực Nghiệm

* **Hệ quản trị cơ sở dữ liệu:** MariaDB (Database `imdb_demo`)
* **Quy mô dữ liệu kiểm thử:**
  * Bảng `titles`: **12.987.966 bản ghi** (Khóa chính `PRIMARY KEY`: `tconst`)
  * Bảng `ratings`: **1.735.079 bản ghi** (Khóa chính `PRIMARY KEY`: `tconst`)
* **Phương pháp đo lường:** Sử dụng chỉ thị `SQL_NO_CACHE` trong từng truy vấn để vô hiệu hóa bộ nhớ đệm (Query Cache) của MariaDB, đảm bảo thời gian đo phản ánh đúng chi phí xử lý thực tế trên ổ đĩa và CPU. Đồng thời kiểm tra đối chiếu trực tiếp toàn bộ dữ liệu trả về (`rows_slow == rows_fast`) và in mẫu kết quả để chứng minh đầu ra trùng khớp 100%.

---

## 2. Bảng Tổng Hợp Kết Quả Hiệu Năng (Benchmark)

| Mệnh đề tối ưu | Thời gian (Chưa tối ưu) | Thời gian (Đã tối ưu) | Mức cải thiện |
| :--- | :--- | :--- | :--- |
| **1. `WHERE`** | `7.8865 giây` | `0.0005 giây` | **Nhanh hơn 14.349,5x** |
| **2. `GROUP BY`** | `8.2384 giây` | `0.7563 giây` | **Nhanh hơn 10,9x** |
| **3. `HAVING`** | `4.9795 giây` | `1.2483 giây` | **Nhanh hơn 4,0x** |

---

## 3. Chi Tiết 3 Cặp Câu Lệnh & Phân Tích Nguyên Lý

### Cặp 1: Tối ưu mệnh đề `WHERE` (Tận dụng Index, tránh Full Table Scan)

**Mục tiêu truy vấn:** Tìm kiếm thông tin chi tiết của bộ phim có mã định danh `tt0903747` (*Breaking Bad*) trong gần 13 triệu bản ghi của bảng `titles`.

* **Câu 1 — Chưa tối ưu (`7.8865 giây`):** Bọc hàm xử lý chuỗi `LOWER()` quanh cột khóa chính `tconst`.
  ```sql
  SELECT SQL_NO_CACHE tconst, title, year
  FROM titles
  WHERE LOWER(tconst) = 'tt0903747';
  ```

* **Câu 2 — Đã tối ưu (`0.0005 giây`):** So sánh trực tiếp giá trị trên cột khóa chính `tconst`.
  ```sql
  SELECT SQL_NO_CACHE tconst, title, year
  FROM titles
  WHERE tconst = 'tt0903747';
  ```

* **Kết quả trả về giống hệt nhau (1/1 dòng):**
  ```text
  ('tt0903747', 'Breaking Bad', 2008)
  ```

* **Giải thích nguyên lý:**
  * Cột `tconst` đã được đánh chỉ mục khóa chính (`PRIMARY KEY` B-Tree Index).
  * Ở **Câu 1**, việc áp dụng hàm `LOWER(tconst)` làm biến đổi giá trị cột trước khi so sánh (truy vấn không có tính chất *SARGable*), khiến bộ tối ưu của MariaDB không thể tra cứu trên cây Index mà buộc phải thực hiện **Full Table Scan** — đọc tuần tự và chuyển đổi chữ thường toàn bộ 12.987.966 dòng.
  * Ở **Câu 2**, so sánh trực tiếp giúp MariaDB nhảy thẳng đến vị trí bản ghi trên cây B-Tree chỉ trong vài phép tìm kiếm nhị phân ($O(\log N)$), rút ngắn thời gian xuống còn nửa mili-giây (**nhanh hơn 14.349,5 lần**).

---

### Cặp 2: Tối ưu mệnh đề `GROUP BY` (Tách cột số độc lập thay vì nối chuỗi)

**Mục tiêu truy vấn:** Thống kê số lượng tác phẩm cùng đạt một cặp giá trị `(rating, votes)` trên toàn bộ 1,73 triệu dòng của bảng `ratings` và lấy ra 20 tổ hợp phổ biến nhất.

* **Câu 1 — Chưa tối ưu (`8.2384 giây`):** Ép kiểu và nối chuỗi bằng hàm `CONCAT(rating, '-', votes)` ngay trong mệnh đề `GROUP BY`.
  ```sql
  SELECT SQL_NO_CACHE MAX(rating) AS score, MAX(votes) AS total_votes, COUNT(*) AS movie_count
  FROM ratings
  GROUP BY CONCAT(rating, '-', votes)
  ORDER BY movie_count DESC, score DESC, total_votes DESC
  LIMIT 20;
  ```

* **Câu 2 — Đã tối ưu (`0.7563 giây`):** Tách thành hai cột số độc lập `rating, votes` trong mệnh đề `GROUP BY`.
  ```sql
  SELECT SQL_NO_CACHE MAX(rating) AS score, MAX(votes) AS total_votes, COUNT(*) AS movie_count
  FROM ratings
  GROUP BY rating, votes
  ORDER BY movie_count DESC, score DESC, total_votes DESC
  LIMIT 20;
  ```

* **Kết quả trả về giống hệt nhau (hiển thị 5/20 dòng đầu):**
  ```text
  (7.2, 6, 3320)
  (7.0, 7, 3207)
  (7.0, 6, 3110)
  (7.0, 8, 3088)
  (8.0, 7, 2993)
  ```

* **Giải thích nguyên lý:**
  * Mỗi cặp giá trị số `(rating, votes)` có ánh xạ 1–1 với chuỗi `'rating-votes'`, đồng thời cột hiển thị ở `SELECT` lấy giá trị số gốc (`MAX(rating)`, `MAX(votes)`) nên kết quả hai câu trùng khớp hoàn toàn 20/20 dòng.
  * Ở **Câu 1**, với 1.735.079 dòng dữ liệu, MariaDB phải ép kiểu cả hai cột số sang dạng ký tự, nối thêm dấu gạch ngang ở giữa, khởi tạo bảng tạm kích thước lớn và thực hiện phép băm/so sánh theo bảng mã ký tự (*Collation*).
  * Ở **Câu 2**, tách thành hai cột số độc lập (`DECIMAL` và `INT`) giúp CPU gom nhóm và băm trực tiếp trên các thanh ghi nhị phân kích thước cố định, giảm đáng kể dung lượng bảng tạm và chi phí tính toán (**nhanh hơn 10,9 lần**).

---

### Cặp 3: Tối ưu mệnh đề `HAVING` (Lọc điều kiện nhẹ trước — Cơ chế ngắt sớm)

**Mục tiêu truy vấn:** Lọc ra các tác phẩm có trên 2.500.000 lượt bình chọn trong bảng `ratings` và xác nhận năm phát hành từ năm 2000 trở về sau.

* **Câu 1 — Chưa tối ưu (`4.9795 giây`):** Đặt truy vấn con phụ thuộc (*Correlated Subquery*) đứng trước điều kiện lọc giá trị đơn giản trong `HAVING`.
  ```sql
  SELECT SQL_NO_CACHE r.tconst, MAX(r.rating) AS rating, MAX(r.votes) AS votes
  FROM ratings r
  GROUP BY r.tconst
  HAVING (SELECT COUNT(*) FROM titles t WHERE t.tconst = r.tconst AND t.year >= 2000) = 1
     AND MAX(r.votes) > 2500000
  ORDER BY votes DESC;
  ```

* **Câu 2 — Đã tối ưu (`1.2483 giây`):** Đưa điều kiện lọc nhẹ `MAX(r.votes) > 2500000` lên trước biểu thức `AND`.
  ```sql
  SELECT SQL_NO_CACHE r.tconst, MAX(r.rating) AS rating, MAX(r.votes) AS votes
  FROM ratings r
  GROUP BY r.tconst
  HAVING MAX(r.votes) > 2500000
     AND (SELECT COUNT(*) FROM titles t WHERE t.tconst = r.tconst AND t.year >= 2000) = 1
  ORDER BY votes DESC;
  ```

* **Kết quả trả về giống hệt nhau (5/5 dòng):**
  ```text
  ('tt0468569', 9.1, 3252672)
  ('tt1375666', 8.8, 2891647)
  ('tt0903747', 9.5, 2707454)
  ('tt0944947', 9.2, 2686185)
  ('tt0816692', 8.7, 2637025)
  ```

* **Giải thích nguyên lý:**
  * Các hệ quản trị CSDL đánh giá các điều kiện nối bởi toán tử `AND` từ trái sang phải theo **cơ chế ngắt sớm** (*Short-circuit evaluation*): nếu vế bên trái trả về `FALSE`, hệ thống sẽ dừng ngay lập tức và bỏ qua không thực thi vế bên phải.
  * Ở **Câu 1**, MariaDB buộc phải kích hoạt truy vấn con tra cứu sang bảng `titles` (13 triệu dòng) cho toàn bộ **1.735.079 nhóm** trước khi kiểm tra số lượt vote.
  * Ở **Câu 2**, phép so sánh số nguyên `MAX(r.votes) > 2500000` loại bỏ ngay **1.735.074 nhóm** không đạt ngưỡng (>99,999%), khiến truy vấn con nặng nề chỉ phải thực thi vỏn vẹn **5 lần** cho 5 bản ghi thỏa mãn (**nhanh hơn 4,0 lần**).