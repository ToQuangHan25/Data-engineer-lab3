import time
import mysql.connector

conn = mysql.connector.connect(
    host="localhost",
    user="root",
    password="toquanghan25",
    database="imdb_demo"
)
cur = conn.cursor()

test_cases = [
    {
        "name": "1. Tối ưu mệnh đề WHERE (Tránh bọc hàm quanh cột khóa chính)",
        "slow": """
            SELECT SQL_NO_CACHE tconst, title, year
            FROM titles
            WHERE LOWER(tconst) = 'tt0903747'
        """,
        "fast": """
            SELECT SQL_NO_CACHE tconst, title, year
            FROM titles
            WHERE tconst = 'tt0903747'
        """
    },
    {
        "name": "2. Tối ưu mệnh đề GROUP BY (Gom nhóm trên cột số nguyên gốc thay vì biểu thức chuỗi)",
        "slow": """
            SELECT SQL_NO_CACHE MAX(rating) AS score, MAX(votes) AS total_votes, COUNT(*) AS movie_count
            FROM ratings
            GROUP BY CONCAT(rating, '-', votes)
            ORDER BY movie_count DESC, score DESC, total_votes DESC
            LIMIT 20
        """,
        "fast": """
            SELECT SQL_NO_CACHE MAX(rating) AS score, MAX(votes) AS total_votes, COUNT(*) AS movie_count
            FROM ratings
            GROUP BY rating, votes
            ORDER BY movie_count DESC, score DESC, total_votes DESC
            LIMIT 20
        """
    },
    {
        "name": "3. Tối ưu mệnh đề HAVING (Lọc điều kiện nhẹ trước để cắt giảm số lần chạy subquery)",
        "slow": """
            SELECT SQL_NO_CACHE r.tconst, MAX(r.rating) AS rating, MAX(r.votes) AS votes
            FROM ratings r
            GROUP BY r.tconst
            HAVING (SELECT COUNT(*) FROM titles t WHERE t.tconst = r.tconst AND t.year >= 2000) = 1
               AND MAX(r.votes) > 2500000
            ORDER BY votes DESC
        """,
        "fast": """
            SELECT SQL_NO_CACHE r.tconst, MAX(r.rating) AS rating, MAX(r.votes) AS votes
            FROM ratings r
            GROUP BY r.tconst
            HAVING MAX(r.votes) > 2500000
               AND (SELECT COUNT(*) FROM titles t WHERE t.tconst = r.tconst AND t.year >= 2000) = 1
            ORDER BY votes DESC
        """
    }
]

def run_query(sql):
    start = time.perf_counter()
    cur.execute(sql)
    rows = cur.fetchall()
    elapsed = time.perf_counter() - start
    return rows, elapsed

def print_rows(rows, max_display=5):
    for r in rows[:max_display]:
        print(f"      {r}", flush=True)
    if len(rows) > max_display:
        print(f"      ... (hiển thị {max_display}/{len(rows)} dòng đầu)", flush=True)

print("=== BẮT ĐẦU ĐO HIỆU NĂNG TỐI ƯU SQL (WHERE / GROUP BY / HAVING) ===\n", flush=True)

for case in test_cases:
    print(f"--- {case['name']} ---", flush=True)
    
    rows_slow, time_slow = run_query(case["slow"])
    print(f"  [Chưa tối ưu] Thời gian: {time_slow:.4f} giây | Số dòng: {len(rows_slow)}", flush=True)
    print_rows(rows_slow)
    
    rows_fast, time_fast = run_query(case["fast"])
    print(f"  [Đã tối ưu]   Thời gian: {time_fast:.4f} giây | Số dòng: {len(rows_fast)}", flush=True)
    print_rows(rows_fast)
    
    is_identical = (rows_slow == rows_fast)
    speedup = (time_slow / time_fast) if time_fast > 0 else 0
    print(f"  => Kiểm tra 100% toàn bộ output giống hệt nhau: {is_identical} | Nhanh hơn: {speedup:.1f}x\n", flush=True)

cur.close()
conn.close()