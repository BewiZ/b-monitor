import os
import datetime
import nest_asyncio
from flask import Flask, render_template, request, jsonify, send_from_directory
from bilibili_api import video, sync
import psycopg2
from psycopg2.extras import RealDictCursor

# 应用初始化
app = Flask(__name__)

# ---------------- 数据库配置 ----------------
# 本地开发时从 .env 读取，Vercel 自动从环境变量读取
DATABASE_URL = os.environ.get("POSTGRES_URL")

# 确保 SSL 模式 (Vercel Postgres 需要)
if DATABASE_URL and "sslmode" not in DATABASE_URL:
    DATABASE_URL += "?sslmode=require"

nest_asyncio.apply()


def get_db_connection():
    """获取 Postgres 数据库连接"""
    conn = psycopg2.connect(DATABASE_URL, cursor_factory=RealDictCursor)
    return conn


def init_db():
    """初始化数据库表"""
    conn = get_db_connection()
    cur = conn.cursor()
    # Postgres 语法创建表
    cur.execute(
        """
        CREATE TABLE IF NOT EXISTS records (
            bv_id TEXT,
            timestamp TEXT,
            reply_count INTEGER,
            PRIMARY KEY (bv_id, timestamp)
        )
    """
    )
    conn.commit()
    cur.close()
    conn.close()


def insert_record(bv_id, reply_count):
    """插入一条新记录"""
    timestamp = datetime.datetime.now().strftime("%Y-%m-%d %H:%M:%S")
    conn = get_db_connection()
    cur = conn.cursor()
    try:
        # Postgres 占位符是 %s
        cur.execute(
            """
            INSERT INTO records (bv_id, timestamp, reply_count)
            VALUES (%s, %s, %s)
        """,
            (bv_id, timestamp, reply_count),
        )
        conn.commit()
    except psycopg2.IntegrityError:
        # 主键重复则忽略
        conn.rollback()
    finally:
        cur.close()
        conn.close()


def get_all_records(bv_id):
    """获取指定 BV 号的所有记录"""
    conn = get_db_connection()
    cur = conn.cursor()
    cur.execute(
        """
        SELECT timestamp, reply_count FROM records
        WHERE bv_id = %s ORDER BY timestamp
    """,
        (bv_id,),
    )
    rows = cur.fetchall()
    cur.close()
    conn.close()
    # 转换为列表格式返回
    return [{"timestamp": r["timestamp"], "reply_count": r["reply_count"]} for r in rows]


def get_latest_record(bv_id):
    """获取指定 BV 号的最新一条记录"""
    conn = get_db_connection()
    cur = conn.cursor()
    cur.execute(
        """
        SELECT timestamp, reply_count FROM records
        WHERE bv_id = %s ORDER BY timestamp DESC LIMIT 1
    """,
        (bv_id,),
    )
    row = cur.fetchone()
    cur.close()
    conn.close()
    if row:
        return {"timestamp": row["timestamp"], "reply_count": row["reply_count"]}
    return None


def merge_db_records(other_db_path):
    """此函数在 Postgres 模式下暂不支持直接合并文件，
    建议通过 API 导入或编写脚本迁移。
    这里保留函数签名以防前端调用。"""
    return 0


# ---------------- 路由部分 ----------------


@app.route("/")
def index():
    return render_template("index.html")


@app.route("/api/update", methods=["POST"])
def update_data():
    data = request.json
    bv_id = data.get("bv_id")
    if not bv_id:
        return jsonify({"error": "缺少 BV 号"}), 400

    try:
        reply_count = get_bv_reply_count(bv_id)
        insert_record(bv_id, reply_count)
        return jsonify({"success": True, "reply_count": reply_count})
    except Exception as e:
        return jsonify({"error": str(e)}), 500


@app.route("/api/records", methods=["GET"])
def get_records():
    bv_id = request.args.get("bv_id")
    if not bv_id:
        return jsonify({"error": "缺少 BV 号"}), 400

    records = get_all_records(bv_id)
    return jsonify(records)


# ... (保留你原有的 get_bv_reply_count 等其他辅助函数) ...
def get_bv_reply_count(bv_id):
    v = video.Video(bvid=bv_id)
    info = sync(v.get_info())
    return info.get("stat", {}).get("reply", 0)


# ---------------- 运行入口 ----------------

# 本地运行初始化
if __name__ == "__main__":
    # 本地开发时尝试加载 .env
    try:
        from dotenv import load_dotenv

        load_dotenv()
    except ImportError:
        pass

    init_db()
    app.run(debug=True, host="0.0.0.0", port=5000)
